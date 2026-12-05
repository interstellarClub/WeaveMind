from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from app.domain.nodes import NodeStatus, NodeType
from app.domain.relations import RelationStatus, RelationType
from app.repositories.sql.models import (
    Base,
    EvidenceSnapshot,
    Job,
    Report,
    TaskEvent,
    TaskStep,
    User,
)
from app.schemas.graph import NodeResponse, RelationResponse, SubgraphResponse
from app.services.report_service import ReportService, _render_report_pdf
from app.worker.main import claim_job, recover_expired_jobs
from app.worker.processor import _collect_candidates, process_job
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine


def center_node(user_id: str) -> NodeResponse:
    now = datetime.now(UTC)
    return NodeResponse(
        node_id="node_center",
        owner_id=user_id,
        type=NodeType.INSPIRATION,
        title="知识图谱关系发现",
        content="识别知识之间的冲突与互补关系。",
        content_summary="识别冲突与互补关系",
        entity_tags=["知识图谱", "关系"],
        status=NodeStatus.PROMOTED,
        privacy_level="L1",
        source_ids=["source-1"],
        embedding_model="",
        created_at=now,
        updated_at=now,
        version=1,
        created_by=user_id,
        layout_x=None,
        layout_y=None,
    )


def test_collect_candidates_normalizes_model_specific_shapes() -> None:
    candidates = _collect_candidates(
        {
            "planner": {
                "direction": {
                    "title": "可验证方向",
                    "one_sentence": "用一个可观测指标验证核心主张。",
                }
            },
            "divergent": {
                "new_direction": {
                    "title": "算法分歧",
                    "description": "补充模型之间的分歧与反例。",
                }
            },
            "synthesizer": {
                "candidates": [
                    {
                        "name": "候选结论",
                        "description": "形成可追踪的新节点。",
                        "confidence": 0.74,
                    }
                ]
            },
        }
    )
    assert {candidate["title"] for candidate in candidates} == {
        "可验证方向",
        "算法分歧",
        "候选结论",
    }
    assert all(candidate["content"] for candidate in candidates)


class FakeGraphClient:
    def __init__(self, user_id: str) -> None:
        self.user_id = user_id
        self.nodes: list[dict] = []
        self.relations: list[dict] = []
        self.ingested_sources: list[str] = []

    async def context(self, user_id: str, node_id: str) -> SubgraphResponse:
        return SubgraphResponse(
            nodes=[center_node(user_id)],
            relations=[],
            depth=1,
        )

    async def create_node(self, user_id: str, payload: dict) -> NodeResponse:
        self.nodes.append(payload)
        now = datetime.now(UTC)
        return NodeResponse(
            node_id=f"node_candidate_{len(self.nodes)}",
            owner_id=user_id,
            type=payload["type"],
            title=payload["title"],
            content=payload["content"],
            content_summary=payload["content_summary"],
            entity_tags=payload["entity_tags"],
            status=payload["status"],
            privacy_level=payload["privacy_level"],
            source_ids=payload["source_ids"],
            embedding_model="",
            created_at=now,
            updated_at=now,
            version=1,
            created_by=user_id,
            layout_x=None,
            layout_y=None,
        )

    async def create_relation(self, user_id: str, payload: dict) -> RelationResponse:
        self.relations.append(payload)
        now = datetime.now(UTC)
        return RelationResponse(
            relation_id=f"rel_candidate_{len(self.relations)}",
            source_node_id=payload["source_node_id"],
            target_node_id=payload["target_node_id"],
            relation_type=RelationType(payload["relation_type"]),
            status=RelationStatus(payload["status"]),
            confidence=payload["confidence"],
            activity_weight=0.0,
            evidence_refs=payload["evidence_refs"],
            reason=payload["reason"],
            created_by=user_id,
            created_at=now,
            updated_at=now,
            version=1,
        )

    async def ingest_source(self, user_id: str, source_id: str) -> None:
        self.ingested_sources.append(source_id)


@pytest.fixture
async def worker_db(
    tmp_path: Path,
) -> AsyncIterator[tuple[async_sessionmaker[AsyncSession], str, str]]:
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'worker.db'}")
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    async with factory() as db:
        user = User(
            username="worker.owner",
            password_hash="not-used",
            display_name="Worker User",
        )
        db.add(user)
        await db.flush()
        job = Job(
            user_id=user.id,
            type="fusion",
            status="claimed",
            lease_owner="worker-test",
            payload_json={
                "task_type": "fusion",
                "input_text": "融合关系发现与证据治理",
                "context": {"center_node_ids": ["node_center"]},
            },
        )
        db.add(job)
        await db.commit()
        ids = (user.id, job.id)
    yield factory, ids[0], ids[1]
    await engine.dispose()


async def test_worker_runs_dag_and_creates_candidates(
    worker_db: tuple[async_sessionmaker[AsyncSession], str, str],
) -> None:
    factory, user_id, job_id = worker_db
    client = FakeGraphClient(user_id)

    await process_job(
        job_id,
        worker_id="worker-test",
        client=client,
        session_factory=factory,
    )

    async with factory() as db:
        job = await db.scalar(select(Job).where(Job.id == job_id))
        step_count = await db.scalar(
            select(func.count(TaskStep.id)).where(TaskStep.task_id == job_id)
        )
        event_types = set(
            (
                await db.scalars(select(TaskEvent.event_type).where(TaskEvent.task_id == job_id))
            ).all()
        )
        report = await db.scalar(select(Report).where(Report.task_id == job_id))
        snapshot = await db.scalar(
            select(EvidenceSnapshot).where(EvidenceSnapshot.task_id == job_id)
        )
        child_jobs = (
            await db.scalars(
                select(Job).where(Job.idempotency_key.like(f"growth-{job_id}-%"))
            )
        ).all()
    assert job is not None
    assert job.status == "succeeded"
    assert job.result_json["candidate_node_ids"]
    assert job.result_json["report_id"] == report.id
    assert job.result_json["evidence_snapshot_id"] == snapshot.id
    assert step_count == 11
    assert {"task.started", "task.step.completed", "task.completed"} <= event_types
    assert client.nodes
    assert client.relations
    assert child_jobs
    assert all(job.payload_json["options"]["generation_depth"] == 1 for job in child_jobs)
    async with factory() as db:
        user = await db.scalar(select(User).where(User.id == user_id))
        assert user is not None
        detail = await ReportService(db, user).get(report.id)
    assert "# " in detail.content
    assert "最小可验证下一步" in detail.content
    assert "## 10. 引用列表与证据快照" in detail.content
    assert _render_report_pdf(detail.content).startswith(b"%PDF")


async def test_expired_lease_is_recovered_and_reclaimed(
    worker_db: tuple[async_sessionmaker[AsyncSession], str, str],
) -> None:
    factory, user_id, job_id = worker_db
    async with factory() as db:
        job = await db.scalar(select(Job).where(Job.id == job_id))
        job.status = "running"
        job.lease_until = datetime(2000, 1, 1, tzinfo=UTC)
        await db.commit()

    await recover_expired_jobs(factory)
    claimed = await claim_job("worker-recovered", factory)

    assert claimed is not None
    assert claimed.id == job_id
    assert claimed.status == "claimed"
    assert claimed.lease_owner == "worker-recovered"


async def test_source_ingestion_runs_through_durable_worker(
    worker_db: tuple[async_sessionmaker[AsyncSession], str, str],
) -> None:
    factory, user_id, _ = worker_db
    async with factory() as db:
        job = Job(
            user_id=user_id,
            type="source_ingest",
            status="claimed",
            lease_owner="source-worker",
            payload_json={"source_id": "source-durable", "run_id": "run-durable"},
        )
        db.add(job)
        await db.commit()
        job_id = job.id
    client = FakeGraphClient(user_id)

    await process_job(
        job_id,
        worker_id="source-worker",
        client=client,
        session_factory=factory,
    )

    async with factory() as db:
        completed = await db.scalar(select(Job).where(Job.id == job_id))
    assert completed.status == "succeeded"
    assert completed.result_json["source_id"] == "source-durable"
    assert client.ingested_sources == ["source-durable"]
