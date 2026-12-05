from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.nodes import NodeType
from app.repositories.sql.models import User
from app.schemas.graph import NodeResponse
from app.schemas.task import AITaskCreate
from app.services.event_service import EventService
from app.services.growth_service import GrowthService
from app.services.relation_discovery_service import discover_relations
from app.services.task_service import TaskService


class AutonomyService:
    def __init__(self, db: AsyncSession, user: User) -> None:
        self.db = db
        self.user = user

    async def activate_node(
        self,
        graph: Any,
        node: NodeResponse,
        *,
        queue_growth: bool,
    ) -> None:
        if node.type == NodeType.TOPIC_ROOT:
            return
        try:
            await discover_relations(graph, node)
        except Exception as error:
            await self._record_failure("autonomy.relation_failed", node, error)
        if queue_growth:
            try:
                await self.queue_growth(graph, node)
            except Exception as error:
                await self._record_failure("autonomy.growth_queue_failed", node, error)

    async def queue_growth(self, graph: Any, node: NodeResponse) -> None:
        growth = GrowthService(self.db, graph, self.user)
        policy = await growth.policy()
        if policy.max_autonomous_depth < 1:
            return
        blocked_reason = await growth.reserve(node)
        if blocked_reason is not None:
            topic_ids = await graph.repository.topic_ids_for_node(
                node.node_id,
                self.user.id,
            )
            await growth.record_growth_block(
                node_id=node.node_id,
                topic_ids=topic_ids,
                title=f"{node.title} 的自动扩展",
                reason=blocked_reason,
            )
            event_service = EventService(self.db, user_id=self.user.id)
            event = await event_service.stage(
                "growth.blocked",
                {
                    "node_id": node.node_id,
                    "reason": blocked_reason,
                    "topic_ids": topic_ids,
                },
            )
            await self.db.commit()
            event_service.broadcast(event)
            return
        await TaskService(
            self.db,
            self.user,
        ).create(
            AITaskCreate(
                input_text="以当前节点为中心，自动寻找一个高价值、非重复且可验证的新方向。",
                entrypoint="web",
                task_type="expand",
                context={"center_node_ids": [node.node_id]},
                options={
                    "auto_grow": True,
                    "generation_depth": 0,
                    "max_nodes": policy.max_nodes_per_run,
                    "max_relations": policy.max_relations_per_run,
                    "max_autonomous_depth": policy.max_autonomous_depth,
                },
            ),
            idempotency_key=f"auto-grow-{node.node_id}-{node.content_hash or node.version}",
        )

    async def _record_failure(
        self,
        event_type: str,
        node: NodeResponse,
        error: Exception,
    ) -> None:
        await self.db.rollback()
        service = EventService(self.db, user_id=self.user.id)
        event = await service.stage(
            event_type,
            {
                "node_id": node.node_id,
                "error": str(error)[:500],
            },
        )
        await self.db.commit()
        service.broadcast(event)
