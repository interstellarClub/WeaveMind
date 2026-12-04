#!/usr/bin/env python3
import asyncio

from app.core.config import get_settings
from app.domain.nodes import NodeStatus
from app.repositories.ladybug.database import GraphStore
from app.repositories.sql.models import User
from app.repositories.sql.session import SessionLocal
from app.schemas.graph import NodeCreate, RelationCreate
from app.services.graph_service import GraphService
from app.services.relation_scorer import relation_passes, score_relation
from app.services.topic_service import TopicService
from sqlalchemy import select


async def main() -> None:
    settings = get_settings()
    store = GraphStore(settings.ladybug_database_path)
    await store.initialize()
    try:
        async with SessionLocal() as db:
            user = await db.scalar(select(User).where(User.status == "active"))
            if user is None:
                raise SystemExit("create a local user before seeding demo data")
            graph = GraphService(store, db, user)
            ideas = [
                NodeCreate(
                    type="Inspiration",
                    title="知识图谱主动发现矛盾",
                    content="知识图谱应发现观点矛盾、互补关系并保留证据。",
                    entity_tags=["知识管理", "关系发现"],
                    status=NodeStatus.ACTIVE,
                ),
                NodeCreate(
                    type="Viewpoint",
                    title="分类不等于理解",
                    content="单纯分类知识无法解释观点之间的因果和张力。",
                    entity_tags=["知识管理", "分类"],
                    status=NodeStatus.ACTIVE,
                ),
                NodeCreate(
                    type="Thought",
                    title="关系需要可解释评分",
                    content="自动关系需要关联度、置信度和证据支持指标。",
                    entity_tags=["关系发现", "证据"],
                    status=NodeStatus.ACTIVE,
                ),
            ]
            nodes = [await graph.create_node(item) for item in ideas]
            first_score = score_relation(
                nodes[0], nodes[1], relation_type="complementary", model_confidence=0.84
            )
            second_score = score_relation(
                nodes[0], nodes[2], relation_type="similar", model_confidence=0.82
            )
            for source, target, relation_type, score in (
                (nodes[0], nodes[1], "complementary", first_score),
                (nodes[0], nodes[2], "similar", second_score),
            ):
                if relation_passes(score, relation_type):
                    await graph.create_relation(
                        RelationCreate(
                            source_node_id=source.node_id,
                            target_node_id=target.node_id,
                            relation_type=relation_type,
                            status="active",
                            reason="v1.2 演示数据：自动质量门控通过",
                            confidence=score.confidence,
                            association_score=score.association_score,
                            semantic_similarity=score.semantic_similarity,
                            lexical_similarity=score.lexical_similarity,
                            topic_cohesion=score.topic_cohesion,
                            evidence_support=score.evidence_support,
                            graph_support=score.graph_support,
                            model_confidence=score.model_confidence,
                        )
                    )
            topics = TopicService(graph)
            await topics.resolve(topic="知识管理", description="知识组织和关系发现")
            await topics.resolve(topic="关系质量", description="关系评分、证据与置信度")
            print("seeded v1.2 demo data")
    finally:
        store.close()


if __name__ == "__main__":
    asyncio.run(main())
