from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.ai.providers import ChatModel, build_chat_model
from app.core.config import get_settings
from app.domain.privacy import PrivacyLevel
from app.domain.relations import RelationType
from app.repositories.sql.models import EvidenceSnapshot, Job, TaskStep
from app.repositories.sql.session import SessionLocal
from app.services.event_service import EventService
from app.services.report_service import create_workflow_report
from app.worker.client import GraphCommandClient
from app.workflows.dag import DAGExecutor
from app.workflows.plans import plan_for


async def _emit(
    session: AsyncSession,
    *,
    user_id: str,
    task_id: str,
    event_type: str,
    payload: dict[str, Any],
) -> None:
    service = EventService(session, user_id=user_id)
    await service.stage(event_type, payload, task_id=task_id)
    await session.commit()


async def _run_agent(
    *,
    session: AsyncSession,
    job: Job,
    step: TaskStep,
    role: str,
    outputs: dict[str, Any],
    context: dict[str, Any],
    model: ChatModel,
    privacy: PrivacyLevel,
) -> dict[str, Any]:
    step.status = "running"
    step.started_at = datetime.now(UTC)
    job.heartbeat_at = datetime.now(UTC)
    job.lease_until = datetime.now(UTC) + timedelta(seconds=60)
    await session.commit()
    await _emit(
        session,
        user_id=job.user_id,
        task_id=job.id,
        event_type="task.step.started",
        payload={"task_id": job.id, "step_key": step.step_key, "role": role},
    )
    payload = {
        **context,
        "task_type": job.type,
        "input_text": job.payload_json.get("input_text", ""),
        "candidates": outputs.get("divergent", {}).get("candidates", []),
        "critic": outputs.get("critic", {}),
        "fusion": outputs.get("fusion", {}),
    }
    if role == "Retriever":
        output = context
    else:
        output = await model.generate_json(
            purpose=role,
            payload=payload,
            privacy_level=privacy,
        )
    step.status = "completed"
    step.output_ref = output
    step.finished_at = datetime.now(UTC)
    await session.commit()
    await _emit(
        session,
        user_id=job.user_id,
        task_id=job.id,
        event_type="task.step.completed",
        payload={
            "task_id": job.id,
            "step_key": step.step_key,
            "role": role,
        },
    )
    return output


async def process_job(
    job_id: str,
    *,
    worker_id: str,
    client: GraphCommandClient,
    session_factory: async_sessionmaker[AsyncSession] = SessionLocal,
) -> None:
    settings = get_settings()
    async with session_factory() as session:
        job = await session.scalar(select(Job).where(Job.id == job_id))
        if job is None or job.lease_owner != worker_id:
            return
        job.status = "running"
        job.started_at = datetime.now(UTC)
        await session.commit()
        await _emit(
            session,
            user_id=job.user_id,
            task_id=job.id,
            event_type="task.started",
            payload={"task_id": job.id, "worker_id": worker_id},
        )
        try:
            center_ids = job.payload_json.get("context", {}).get("center_node_ids", [])
            if not center_ids:
                raise ValueError("task requires a center node")
            graph_context = await client.context(job.user_id, center_ids[0])
            center = graph_context.nodes[0]
            context = {
                "center": center.model_dump(mode="json"),
                "related_nodes": [node.model_dump(mode="json") for node in graph_context.nodes[1:]],
            }
            snapshot = EvidenceSnapshot(
                task_id=job.id,
                snapshot_json={
                    **context,
                    "captured_at": datetime.now(UTC).isoformat(),
                },
            )
            session.add(snapshot)
            await session.flush()
            await session.commit()
            privacy = PrivacyLevel(center.privacy_level)
            model = build_chat_model(settings)
            steps = plan_for(job.type)
            step_models = {
                definition.key: TaskStep(
                    task_id=job.id,
                    step_key=definition.key,
                    agent_role=definition.role,
                    status="pending",
                )
                for definition in steps
            }
            session.add_all(step_models.values())
            await session.commit()

            runners = {}
            for definition in steps:

                async def runner(
                    outputs: dict[str, Any],
                    definition=definition,
                ) -> dict[str, Any]:
                    return await _run_agent(
                        session=session,
                        job=job,
                        step=step_models[definition.key],
                        role=definition.role,
                        outputs=outputs,
                        context=context,
                        model=model,
                        privacy=privacy,
                    )

                runners[definition.key] = runner

            outputs = await DAGExecutor(steps, runners).run({})
            await session.refresh(job)
            if job.status == "cancelled":
                return
            synthesis = outputs["synthesizer"]
            candidates = synthesis.get("candidates", [])
            created_ids: list[str] = []
            created_nodes = []
            for candidate in candidates[:3]:
                node_payload = {
                    "type": candidate.get("type", "Idea"),
                    "title": candidate["title"],
                    "content": candidate["content"],
                    "content_summary": candidate["content"][:280],
                    "entity_tags": center.entity_tags,
                    "status": "staged",
                    "privacy_level": privacy.value,
                    "source_ids": center.source_ids,
                }
                created = await client.create_node(job.user_id, node_payload)
                created_ids.append(created.node_id)
                created_nodes.append(created)
                relation_type = candidate.get("relation_type", "complementary")
                if relation_type not in {item.value for item in RelationType}:
                    relation_type = "complementary"
                await client.create_relation(
                    job.user_id,
                    {
                        "source_node_id": created.node_id,
                        "target_node_id": center.node_id,
                        "relation_type": relation_type,
                        "reason": f"由 {job.type} 工作流生成，等待人工审核",
                        "evidence_refs": center.source_ids,
                        "confidence": float(candidate.get("confidence", 0.65)),
                        "status": "quarantined",
                    },
                )

            report = await create_workflow_report(
                session,
                job=job,
                center=center,
                outputs=outputs,
                candidate_nodes=created_nodes,
                evidence_snapshot_id=snapshot.id,
            )
            await _emit(
                session,
                user_id=job.user_id,
                task_id=job.id,
                event_type="report.ready",
                payload={"task_id": job.id, "report_id": report.id},
            )

            job.status = "succeeded"
            job.completed_at = datetime.now(UTC)
            job.result_json = {
                "summary": synthesis.get("summary", ""),
                "candidate_node_ids": created_ids,
                "next_action": synthesis.get("next_action", ""),
                "model": model.name,
                "report_id": report.id,
                "evidence_snapshot_id": snapshot.id,
            }
            job.last_error_code = None
            job.last_error_summary = None
            await session.commit()
            await _emit(
                session,
                user_id=job.user_id,
                task_id=job.id,
                event_type="task.completed",
                payload={"task_id": job.id, "result": job.result_json},
            )
        except Exception as error:
            await session.rollback()
            job = await session.scalar(select(Job).where(Job.id == job_id))
            if job is None:
                return
            job.retry_count += 1
            job.last_error_code = "workflow_failed"
            job.last_error_summary = str(error)[:1000]
            job.lease_owner = None
            job.lease_until = None
            if job.retry_count <= job.max_retries:
                job.status = "retry_waiting"
                event_type = "task.retry_waiting"
            else:
                job.status = "dead_letter"
                job.completed_at = datetime.now(UTC)
                event_type = "task.failed"
            await session.commit()
            await _emit(
                session,
                user_id=job.user_id,
                task_id=job.id,
                event_type=event_type,
                payload={
                    "task_id": job.id,
                    "error_code": job.last_error_code,
                    "error": job.last_error_summary,
                },
            )
