from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.sql.models import AppSetting, GrowthSuppression, Job, User
from app.services.admission_service import AdmissionDecision, AdmissionService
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
    daily_node_limit: int = 30
    daily_topic_node_limit: int = 10
    node_cooldown_hours: int = 24
    topic_cooldown_hours: int = 6
    max_direct_children: int = 5
    quality_pause_threshold: float = 0.35
    inactive_archive_days: int = 30

    @classmethod
    def from_options(cls, options: dict[str, Any]) -> "GrowthPolicy":
        return cls(
            max_nodes_per_run=min(max(int(options.get("max_nodes", 3)), 1), 3),
            max_relations_per_run=min(max(int(options.get("max_relations", 5)), 0), 5),
            max_autonomous_depth=min(
                max(int(options.get("max_autonomous_depth", 1)), 0), 1
            ),
            max_user_depth=min(max(int(options.get("max_depth", 2)), 1), 2),
            daily_node_limit=min(
                max(int(options.get("daily_node_limit", 30)), 1),
                100,
            ),
            daily_topic_node_limit=min(
                max(int(options.get("daily_topic_node_limit", 10)), 1),
                30,
            ),
            node_cooldown_hours=min(
                max(int(options.get("node_cooldown_hours", 24)), 1),
                168,
            ),
            topic_cooldown_hours=min(
                max(int(options.get("topic_cooldown_hours", 6)), 1),
                72,
            ),
            max_direct_children=min(
                max(int(options.get("max_direct_children", 5)), 1),
                20,
            ),
            quality_pause_threshold=min(
                max(float(options.get("quality_pause_threshold", 0.35)), 0.0),
                1.0,
            ),
            inactive_archive_days=min(
                max(int(options.get("inactive_archive_days", 30)), 1),
                365,
            ),
        )

    def validate_depth(self, depth: int, *, autonomous: bool) -> None:
        limit = self.max_autonomous_depth if autonomous else self.max_user_depth
        if depth > limit:
            raise ValueError(f"generation depth {depth} exceeds configured limit {limit}")

    def value_score(self, score: RelationScore) -> float:
        return AdmissionService().value_score(score)

    def admit(self, score: RelationScore) -> tuple[bool, float, str | None]:
        decision = AdmissionService().admit_growth(score, policy=self)
        return decision.admitted, decision.value_score, decision.reason


class GrowthService:
    def __init__(
        self,
        db: AsyncSession,
        graph: Any,
        user: User | None = None,
    ) -> None:
        self.db = db
        self.graph = graph
        self.user = user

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
            "paused": bool((await self._state()).get("paused", False)),
        }

    async def pause(self) -> GrowthPolicy:
        state = await self._state()
        state["paused"] = True
        state["paused_at"] = datetime.now(UTC).isoformat()
        await self._save_state(state)
        return await self.policy()

    async def resume(self) -> GrowthPolicy:
        state = await self._state()
        state["paused"] = False
        state.pop("paused_at", None)
        await self._save_state(state)
        return await self.policy()

    async def reserve(self, node: Any) -> str | None:
        if self.user is None or self.graph is None:
            return "growth_user_context_missing"
        policy = await self.policy()
        state = await self._state()
        now = datetime.now(UTC)
        today = now.date().isoformat()
        if state.get("day") != today:
            state.update(
                {
                    "day": today,
                    "daily_nodes": 0,
                    "topic_daily_nodes": {},
                    "node_last_growth": {},
                    "topic_last_growth": {},
                }
            )
        if state.get("paused"):
            return "growth_paused"
        node_last = _parse_timestamp(state.get("node_last_growth", {}).get(node.node_id))
        if node_last and now - node_last < timedelta(hours=policy.node_cooldown_hours):
            return "node_cooldown"
        if int(state.get("daily_nodes", 0)) >= policy.daily_node_limit:
            return "daily_user_budget_exhausted"
        topic_ids = await self.graph.repository.topic_ids_for_node(
            node.node_id,
            self.user.id,
        )
        for topic_id in topic_ids:
            topic_last = _parse_timestamp(
                state.get("topic_last_growth", {}).get(topic_id)
            )
            if topic_last and now - topic_last < timedelta(
                hours=policy.topic_cooldown_hours
            ):
                return "topic_cooldown"
            topic_count = int(state.get("topic_daily_nodes", {}).get(topic_id, 0))
            if topic_count >= policy.daily_topic_node_limit:
                return "daily_topic_budget_exhausted"
            try:
                topic = await self.graph.get_node(topic_id)
            except Exception:
                continue
            if topic.quality_score < policy.quality_pause_threshold:
                return "topic_quality_paused"
        children = await self.graph.repository.count_direct_children(
            node.node_id,
            self.user.id,
        )
        if children >= policy.max_direct_children:
            return "direct_children_limit"
        state["daily_nodes"] = int(state.get("daily_nodes", 0)) + 1
        state.setdefault("node_last_growth", {})[node.node_id] = now.isoformat()
        topic_counts = state.setdefault("topic_daily_nodes", {})
        topic_last_growth = state.setdefault("topic_last_growth", {})
        for topic_id in topic_ids:
            topic_counts[topic_id] = int(topic_counts.get(topic_id, 0)) + 1
            topic_last_growth[topic_id] = now.isoformat()
        await self._save_state(state)
        return None

    async def suppressed(
        self,
        *,
        limit: int = 100,
        status: str = "suppressed",
    ) -> list[GrowthSuppression]:
        if self.user is None:
            return []
        return list(
            (
                await self.db.scalars(
                    select(GrowthSuppression)
                    .where(
                        GrowthSuppression.user_id == self.user.id,
                        GrowthSuppression.status == status,
                    )
                    .order_by(GrowthSuppression.created_at.desc())
                    .limit(min(max(limit, 1), 500))
                )
            ).all()
        )

    async def record_suppression(
        self,
        *,
        task_id: str | None,
        center_node_id: str,
        topic_ids: list[str],
        candidate: dict[str, Any],
        decision: Any,
        model_versions: dict[str, Any] | None = None,
        prompt_version: str | None = None,
    ) -> GrowthSuppression | None:
        if self.user is None:
            return None
        record = GrowthSuppression(
            user_id=self.user.id,
            task_id=task_id,
            center_node_id=center_node_id,
            topic_id=topic_ids[0] if topic_ids else None,
            title=str(candidate.get("title", ""))[:300],
            content=str(candidate.get("content", "")),
            content_hash=candidate.get("content_hash"),
            reason=str(decision.reason or "admission_rejected"),
            association_score=decision.association_score,
            confidence=decision.confidence,
            value_score=decision.value_score,
            contradiction_penalty=decision.contradiction_penalty,
            score_version=decision.score_version,
            calibration_version=decision.calibration_version,
            model_versions=model_versions or {},
            prompt_version=prompt_version,
        )
        self.db.add(record)
        await self.db.flush()
        return record

    async def record_growth_block(
        self,
        *,
        node_id: str,
        topic_ids: list[str],
        title: str,
        reason: str,
    ) -> GrowthSuppression | None:
        decision = AdmissionDecision(
            admitted=False,
            reason=reason,
            value_score=0.0,
            association_score=0.0,
            confidence=0.0,
            contradiction_penalty=0.0,
            score_version="relation-score-v2",
            calibration_version="heuristic-v1",
        )
        return await self.record_suppression(
            task_id=None,
            center_node_id=node_id,
            topic_ids=topic_ids,
            candidate={"title": title, "content": ""},
            decision=decision,
        )

    async def archive_expired_suppressions(self) -> int:
        if self.user is None:
            return 0
        policy = await self.policy()
        cutoff = datetime.now(UTC) - timedelta(days=policy.inactive_archive_days)
        rows = (
            await self.db.scalars(
                select(GrowthSuppression).where(
                    GrowthSuppression.user_id == self.user.id,
                    GrowthSuppression.status == "suppressed",
                    GrowthSuppression.created_at < cutoff,
                )
            )
        ).all()
        for row in rows:
            row.status = "expired"
        await self.db.commit()
        return len(rows)

    async def _state(self) -> dict[str, Any]:
        if self.user is None:
            return {}
        row = await self.db.scalar(
            select(AppSetting).where(
                AppSetting.key == f"growth_state:{self.user.id}"
            )
        )
        return (
            dict(row.value_json)
            if row is not None and isinstance(row.value_json, dict)
            else {}
        )

    async def _save_state(self, state: dict[str, Any]) -> None:
        if self.user is None:
            return
        key = f"growth_state:{self.user.id}"
        row = await self.db.scalar(select(AppSetting).where(AppSetting.key == key))
        if row is None:
            self.db.add(AppSetting(key=key, value_json=state))
        else:
            row.value_json = state
        await self.db.commit()


def _parse_timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=UTC)
