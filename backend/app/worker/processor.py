import asyncio
import time
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.ai.privacy import sanitize_model_context
from app.ai.providers import ChatModel, build_chat_model
from app.core.config import get_settings
from app.domain.nodes import NodeType
from app.domain.privacy import PrivacyLevel
from app.domain.relations import RelationType
from app.repositories.sql.models import EvidenceSnapshot, Job, OutboxMessage, TaskStep, User
from app.repositories.sql.session import SessionLocal
from app.services.admission_service import AdmissionService
from app.services.audit_service import write_audit
from app.services.event_service import EventService
from app.services.growth_service import GrowthService
from app.services.model_audit_service import record_model_invocations
from app.services.relation_scorer import score_relation_text
from app.services.report_service import create_workflow_report, report_download_token
from app.worker.client import GraphCommandClient
from app.workflows.dag import DAGExecutor
from app.workflows.plans import plan_for


def _collect_candidates(outputs: dict[str, Any]) -> list[dict[str, Any]]:
    raw_candidates: list[Any] = []
    for source_key in ("synthesizer", "divergent", "fusion"):
        source = outputs.get(source_key, {})
        candidates = source.get("candidates", []) if isinstance(source, dict) else []
        if isinstance(candidates, list):
            raw_candidates.extend(candidates)

    planner = outputs.get("planner", {})
    if isinstance(planner, dict) and isinstance(planner.get("direction"), dict):
        raw_candidates.append(planner["direction"])

    divergent = outputs.get("divergent", {})
    if isinstance(divergent, dict):
        confidence = float(divergent.get("confidence", 0.62))
        if isinstance(divergent.get("new_direction"), dict):
            raw_candidates.append(divergent["new_direction"])
        for angle in divergent.get("divergent_angles", []):
            if isinstance(angle, dict):
                raw_candidates.append(
                    {
                        "title": f"{angle.get('angle', '新方向')}：待验证的新方向",
                        "content": angle.get("question", ""),
                        "type": "Thought",
                        "relation_type": "complementary",
                        "confidence": confidence,
                    }
                )
            elif isinstance(angle, str) and angle.strip():
                raw_candidates.append(
                    {
                        "title": angle.strip()[:80],
                        "content": angle.strip(),
                        "type": "Idea",
                        "relation_type": "complementary",
                        "confidence": confidence,
                    }
                )

    critic = outputs.get("critic", {})
    if isinstance(critic, dict):
        direction = critic.get("suggested_criticizable_direction")
        if isinstance(direction, dict):
            raw_candidates.append(direction)

    valid_types = {item.value for item in NodeType}
    collected: list[dict[str, Any]] = []
    for item in raw_candidates:
        if not isinstance(item, dict):
            continue
        title = (
            item.get("title")
            or item.get("name")
            or item.get("candidate_id")
            or ""
        )
        content = (
            item.get("content")
            or item.get("description")
            or item.get("one_sentence")
            or item.get("hypothesis")
            or ""
        )
        if not str(title).strip() or not str(content).strip():
            continue
        node_type = str(item.get("type") or "Idea")
        collected.append(
            {
                **item,
                "title": str(title).strip()[:300],
                "content": str(content).strip(),
                "type": node_type if node_type in valid_types else "Idea",
                "relation_type": str(item.get("relation_type") or "complementary"),
                "confidence": float(item.get("confidence", 0.62)),
            }
        )

    normalized: dict[str, dict[str, Any]] = {}
    for candidate in collected:
        title = candidate["title"]
        content = candidate["content"]
        normalized.setdefault(
            title.casefold(),
            {
                **candidate,
                "title": title[:300],
                "content": content,
            },
        )
    return list(normalized.values())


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
    session_lock: asyncio.Lock,
) -> dict[str, Any]:
    async with session_lock:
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
    output = (
        context
        if role == "Retriever"
        else await model.generate_json(
            purpose=role,
            payload=payload,
            privacy_level=privacy,
        )
    )
    async with session_lock:
        if role != "Retriever":
            await record_model_invocations(
                session,
                user_id=job.user_id,
                task_id=job.id,
                purpose=role,
                privacy_level=privacy.value,
                output=output,
                prompt_version="workflow-prompt-v2",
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
            if job.type == "source_ingest":
                source_id = str(job.payload_json.get("source_id", ""))
                if not source_id:
                    raise ValueError("source ingestion task requires source_id")
                await client.ingest_source(job.user_id, source_id)
                job.status = "succeeded"
                job.completed_at = datetime.now(UTC)
                job.result_json = {"source_id": source_id}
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
                return
            center_ids = job.payload_json.get("context", {}).get("center_node_ids", [])
            if not center_ids:
                raise ValueError("task requires a center node")
            graph_context = await client.context(job.user_id, center_ids[0])
            center = graph_context.nodes[0]
            context = {
                "center": center.model_dump(mode="json"),
                "related_nodes": [node.model_dump(mode="json") for node in graph_context.nodes[1:]],
            }
            safe_context, redacted_node_ids = sanitize_model_context(context)
            if redacted_node_ids:
                await write_audit(
                    session,
                    actor_id=job.user_id,
                    action="privacy.model_context.redacted",
                    entity_type="task",
                    entity_id=job.id,
                    after_ref={
                        "center_node_id": center.node_id,
                        "redacted_node_ids": redacted_node_ids,
                    },
                )
                await session.commit()
            snapshot = EvidenceSnapshot(
                task_id=job.id,
                snapshot_json={
                    **safe_context,
                    "captured_at": datetime.now(UTC).isoformat(),
                },
            )
            session.add(snapshot)
            await session.flush()
            await session.commit()
            privacy = PrivacyLevel(center.privacy_level)
            model = build_chat_model(settings)
            steps = plan_for(job.type)
            existing_steps = (
                await session.scalars(
                    select(TaskStep).where(TaskStep.task_id == job.id)
                )
            ).all()
            existing_by_key = {step.step_key: step for step in existing_steps}
            step_models = {}
            for definition in steps:
                step = existing_by_key.get(definition.key)
                if step is None:
                    step = TaskStep(
                        task_id=job.id,
                        step_key=definition.key,
                        agent_role=definition.role,
                        status="pending",
                    )
                    session.add(step)
                step_models[definition.key] = step
            await session.commit()

            runners = {}
            session_lock = asyncio.Lock()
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
                        context=safe_context,
                        model=model,
                        privacy=privacy,
                        session_lock=session_lock,
                    )

                runners[definition.key] = runner

            restored_outputs = {
                step.step_key: step.output_ref
                for step in existing_steps
                if step.status == "completed" and step.output_ref
            }
            outputs = await DAGExecutor(steps, runners).run(restored_outputs)
            await session.refresh(job)
            if job.status == "cancelled":
                return
            synthesis = outputs["synthesizer"]
            candidates = _collect_candidates(outputs)
            user = await session.scalar(select(User).where(User.id == job.user_id))
            growth = GrowthService(session, None, user)
            policy = await growth.policy()
            options = job.payload_json.get("options", {})
            generation_depth = int(options.get("generation_depth", 0))
            policy.validate_depth(
                generation_depth,
                autonomous=bool(options.get("auto_grow")),
            )
            created_ids: list[str] = []
            created_nodes = []
            candidate_limit = min(
                policy.max_nodes_per_run,
                policy.max_relations_per_run,
            )
            for candidate in candidates[:candidate_limit]:
                relation_type = candidate.get("relation_type", "complementary")
                if relation_type not in {item.value for item in RelationType}:
                    relation_type = "complementary"
                model_confidence = float(candidate.get("confidence", 0.65))
                score = score_relation_text(
                    center,
                    target_title=candidate["title"],
                    target_content=candidate["content"],
                    target_tags=center.entity_tags,
                    target_source_ids=center.source_ids,
                    relation_type=relation_type,
                    model_confidence=model_confidence,
                )
                admission = AdmissionService().admit_candidate(
                    score,
                    relation_type=relation_type,
                    policy=policy,
                )
                if not admission.admitted:
                    await growth.record_suppression(
                        task_id=job.id,
                        center_node_id=center.node_id,
                        topic_ids=[],
                        candidate=candidate,
                        decision=admission,
                        model_versions={
                            "ensemble": candidate.get("_ensemble", {}),
                            "model": model.name,
                        },
                        prompt_version="workflow-prompt-v2",
                    )
                    await _emit(
                        session,
                        user_id=job.user_id,
                        task_id=job.id,
                        event_type="growth.suppressed",
                        payload={
                            "task_id": job.id,
                            "title": candidate.get("title", ""),
                            "reason": admission.reason,
                            "admission": admission.as_dict(),
                        },
                    )
                    continue
                node_payload = {
                    "type": candidate.get("type", "Idea"),
                    "title": candidate["title"],
                    "content": candidate["content"],
                    "content_summary": candidate["content"][:280],
                    "entity_tags": center.entity_tags,
                    "status": "active",
                    "privacy_level": privacy.value,
                    "source_ids": center.source_ids,
                }
                created = await client.create_node(job.user_id, node_payload)
                created_ids.append(created.node_id)
                created_nodes.append(created)
                await client.create_relation(
                    job.user_id,
                    {
                        "source_node_id": created.node_id,
                        "target_node_id": center.node_id,
                        "relation_type": relation_type,
                        "reason": f"由 {job.type} 工作流自动生成并通过质量门控",
                        "evidence_refs": center.source_ids,
                        "confidence": score.confidence,
                        "association_score": score.association_score,
                        "semantic_similarity": score.semantic_similarity,
                        "lexical_similarity": score.lexical_similarity,
                        "topic_cohesion": score.topic_cohesion,
                        "evidence_support": score.evidence_support,
                        "graph_support": score.graph_support,
                        "model_confidence": score.model_confidence,
                        "contradiction_penalty": score.contradiction_penalty,
                        "score_version": score.score_version,
                        "calibration_version": score.calibration_version,
                        "origin": "automatic",
                        "status": "active",
                    },
                )

            if generation_depth < policy.max_autonomous_depth:
                for created in created_nodes:
                    session.add(
                        Job(
                            user_id=job.user_id,
                            type="expand",
                            status="queued",
                            payload_json={
                                "task_type": "expand",
                                "input_text": "围绕自动生长节点寻找一个高价值、非重复的新方向。",
                                "context": {"center_node_ids": [created.node_id]},
                                "options": {
                                    "auto_grow": True,
                                    "generation_depth": generation_depth + 1,
                                    "max_nodes": policy.max_nodes_per_run,
                                    "max_relations": policy.max_relations_per_run,
                                    "max_autonomous_depth": policy.max_autonomous_depth,
                                },
                            },
                            idempotency_key=f"growth-{job.id}-{created.node_id}",
                        )
                    )
                await session.commit()
                await _emit(
                    session,
                    user_id=job.user_id,
                    task_id=job.id,
                    event_type="growth.queued",
                    payload={
                        "task_id": job.id,
                        "child_count": len(created_nodes),
                        "generation_depth": generation_depth + 1,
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
            expires_at = int(time.time()) + 7 * 24 * 3600
            download_token = report_download_token(report.id, expires_at)
            download_url = (
                f"http://127.0.0.1:8000/api/v1/reports/{report.id}/download-public"
                f"?expires_at={expires_at}&token={download_token}"
            )
            pdf_download_url = f"{download_url}&format=pdf"
            qq_recipient = job.payload_json.get("context", {}).get("qq_recipient")
            if job.payload_json.get("entrypoint") == "qq" and qq_recipient:
                session.add(
                    OutboxMessage(
                        channel="qq",
                        recipient=str(qq_recipient),
                        payload_json={
                            "type": "report.ready",
                            "text": f"{report.title} 已生成",
                            "report_id": report.id,
                            "download_url": download_url,
                            "pdf_download_url": pdf_download_url,
                        },
                        idempotency_key=f"qq-report-{report.id}",
                    )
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
                "download_url": download_url,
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
                delay_seconds = min(3600, 5 * (2 ** max(job.retry_count - 1, 0)))
                job.status = "retry_waiting"
                job.next_attempt_at = datetime.now(UTC) + timedelta(
                    seconds=delay_seconds
                )
                event_type = "task.retry_waiting"
            else:
                job.status = "dead_letter"
                job.next_attempt_at = None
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
