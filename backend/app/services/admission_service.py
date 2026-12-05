from dataclasses import asdict, dataclass
from typing import Protocol

from app.services.relation_scorer import RelationScore, relation_passes


class AdmissionPolicy(Protocol):
    min_association_score: float
    min_value_score: float
    max_redundancy: float


@dataclass(frozen=True)
class AdmissionDecision:
    admitted: bool
    reason: str | None
    value_score: float
    association_score: float
    confidence: float
    contradiction_penalty: float
    score_version: str
    calibration_version: str

    def as_dict(self) -> dict[str, object]:
        return asdict(self)


class AdmissionService:
    def value_score(self, score: RelationScore) -> float:
        novelty = max(0.0, 1.0 - score.lexical_similarity)
        redundancy = max(score.semantic_similarity, score.lexical_similarity)
        return round(
            0.30 * score.association_score
            + 0.20 * novelty
            + 0.15 * score.evidence_support
            + 0.10 * score.model_confidence
            + 0.15 * score.topic_cohesion
            - 0.30 * redundancy
            - 0.20 * score.contradiction_penalty,
            4,
        )

    def admit_relation(
        self,
        score: RelationScore,
        *,
        relation_type: str,
    ) -> AdmissionDecision:
        value = self.value_score(score)
        reason: str | None = None
        if not relation_passes(score, relation_type):
            reason = "relation_below_threshold"
        elif score.contradiction_penalty > 0.5:
            reason = "contradiction_penalty_above_threshold"
        return self._decision(score, value, reason)

    def admit_growth(
        self,
        score: RelationScore,
        *,
        policy: AdmissionPolicy,
    ) -> AdmissionDecision:
        value = self.value_score(score)
        redundancy = max(score.semantic_similarity, score.lexical_similarity)
        reason: str | None = None
        if score.association_score < policy.min_association_score:
            reason = "association_below_threshold"
        elif redundancy > policy.max_redundancy:
            reason = "redundancy_above_threshold"
        elif value < policy.min_value_score:
            reason = "value_below_threshold"
        elif score.contradiction_penalty > 0.5:
            reason = "contradiction_penalty_above_threshold"
        return self._decision(score, value, reason)

    def admit_candidate(
        self,
        score: RelationScore,
        *,
        relation_type: str,
        policy: AdmissionPolicy,
    ) -> AdmissionDecision:
        growth = self.admit_growth(score, policy=policy)
        if not growth.admitted:
            return growth
        return self.admit_relation(score, relation_type=relation_type)

    @staticmethod
    def _decision(
        score: RelationScore,
        value: float,
        reason: str | None,
    ) -> AdmissionDecision:
        return AdmissionDecision(
            admitted=reason is None,
            reason=reason,
            value_score=value,
            association_score=score.association_score,
            confidence=score.confidence,
            contradiction_penalty=score.contradiction_penalty,
            score_version=score.score_version,
            calibration_version=score.calibration_version,
        )
