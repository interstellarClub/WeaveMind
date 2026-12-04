from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.sql.models import AppSetting, Job
from app.services.relation_scorer import RelationScore


@dataclass(frozen=True)
class GrowthPolicy:
    max_nodes_per_run: int = 3
    max_relations_per_run: int = 5
    max_autonomous_depth: int = 1
    max_user_depth: int = 2
    min_association_score: float = 0.55
    min_value_score: float = 0.40
    max_redundancy: float = 0.82

    @classmethod
    def from_options(cls, options: dict[str, Any]) -> "GrowthPolicy":
        return cls(
            max_nodes_per_run=min(max(int(options.get("max_nodes", 3)), 1), 3),
            max_relations_per_run=min(max(int(options.get("max_relations", 5)), 0), 5),
            max_autonomous_depth=min(
                max(int(options.get("max_autonomous_depth", 1)), 0), 1
            ),
            max_user_depth=min(max(int(options.get("max_depth", 2)), 1), 2),
        )

    def validate_depth(self, depth: int, *, autonomous: bool) -> None:
        limit = self.max_autonomous_depth if autonomous else self.max_user_depth
        if depth > limit:
            raise ValueError(f"generation depth {depth} exceeds configured limit {limit}")

    def value_score(self, score: RelationScore) -> float:
        novelty = max(0.0, 1.0 - score.lexical_similarity)
        redundancy = max(score.semantic_similarity, score.lexical_similarity)
        return round(
            0.30 * score.association_score
            + 0.20 * novelty
            + 0.15 * score.evidence_support
            + 0.10 * score.model_confidence
            + 0.15 * score.topic_cohesion
            - 0.30 * redundancy,
            4,
        )

    def admit(self, score: RelationScore) -> tuple[bool, float, str | None]:
        value = self.value_score(score)
        redundancy = max(score.semantic_similarity, score.lexical_similarity)
        if score.association_score < self.min_association_score:
            return False, value, "association_below_threshold"
        if redundancy > self.max_redundancy:
            return False, value, "redundancy_above_threshold"
        if value < self.min_value_score:
            return False, value, "value_below_threshold"
        return True, value, None


class GrowthService:
    def __init__(self, db: AsyncSession, graph: Any) -> None:
        self.db = db
        self.graph = graph

    async def policy(self) -> GrowthPolicy:
        row = await self.db.scalar(
            select(AppSetting).where(AppSetting.key == "growth_policy")
        )
        values = row.value_json if row is not None and isinstance(row.value_json, dict) else {}
        return GrowthPolicy(**values)

    async def update_policy(self, changes: dict[str, Any]) -> GrowthPolicy:
        current = await self.policy()
        values = {
            **current.__dict__,
            **{key: value for key, value in changes.items() if value is not None},
        }
        updated = GrowthPolicy(**values)
        row = await self.db.scalar(
            select(AppSetting).where(AppSetting.key == "growth_policy")
        )
        if row is None:
            self.db.add(AppSetting(key="growth_policy", value_json=updated.__dict__))
        else:
            row.value_json = updated.__dict__
        await self.db.commit()
        return updated

    async def status(self) -> dict[str, Any]:
        policy = await self.policy()
        overview = await self.graph.overview()
        topic_count = sum(
            1
            for node in await self.graph.list_nodes(limit=300)
            if node.type.value == "TopicRoot"
        )
        queued = len(
            (
                await self.db.scalars(
                    select(Job.id).where(Job.status.in_(["queued", "retry_waiting"]))
                )
            ).all()
        )
        return {
            "policy": policy.__dict__,
            "node_count": overview.node_count,
            "topic_count": topic_count,
            "relation_count": overview.relation_count,
            "queued_tasks": queued,
        }
