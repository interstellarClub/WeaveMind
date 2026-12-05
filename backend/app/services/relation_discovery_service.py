from app.ai.privacy import sanitize_node_for_model
from app.ai.providers import build_chat_model
from app.core.config import get_settings
from app.domain.nodes import NodeType
from app.domain.privacy import PrivacyLevel
from app.domain.relations import RelationStatus, RelationType
from app.schemas.graph import NodeResponse, RelationCreate
from app.services.audit_service import write_audit
from app.services.graph_service import GraphService
from app.services.model_audit_service import record_model_invocations
from app.services.relation_scorer import relation_passes, score_relation
from app.services.retrieval_service import LocalRetrievalService


async def discover_relations(graph: GraphService, new_node: NodeResponse) -> None:
    existing = await graph.list_nodes(limit=300)
    retrieval = LocalRetrievalService()
    scored = retrieval.search(
        f"{new_node.title}\n{new_node.content}\n{' '.join(new_node.entity_tags)}",
        [
            node
            for node in existing
            if node.node_id != new_node.node_id and node.type != NodeType.TOPIC_ROOT
        ],
        limit=3,
    )
    existing_relations = await graph.relations_for_node(new_node.node_id)
    existing_keys = {
        (relation.source_node_id, relation.target_node_id, relation.relation_type.value)
        for relation in existing_relations
    }
    model = build_chat_model(get_settings())
    for item in scored:
        relation_type = (
            "tension"
            if item.score >= 0.42 and (item.has_conflict_marker or _has_tension(new_node))
            else "complementary"
            if item.shared_terms
            else "similar"
        )
        safe_source, source_redacted = sanitize_node_for_model(
            new_node.model_dump(mode="json", exclude={"material_refs"})
        )
        safe_target, target_redacted = sanitize_node_for_model(
            item.node.model_dump(mode="json", exclude={"material_refs"})
        )
        if source_redacted or target_redacted:
            await write_audit(
                graph.db,
                actor_id=graph.user.id,
                action="privacy.relation_context.redacted",
                entity_type="node",
                entity_id=new_node.node_id,
                after_ref={
                    "source_node_id": new_node.node_id,
                    "target_node_id": item.node.node_id,
                    "source_redacted": source_redacted,
                    "target_redacted": target_redacted,
                },
                request_id=graph.request_id,
            )
            await graph.db.commit()
        validation = await model.generate_json(
            purpose="RelationJudge",
            payload={
                "source": safe_source,
                "target": safe_target,
                "proposed_relation_type": relation_type,
            },
            privacy_level=PrivacyLevel(new_node.privacy_level),
        )
        await record_model_invocations(
            graph.db,
            user_id=graph.user.id,
            task_id=None,
            purpose="RelationJudge",
            privacy_level=new_node.privacy_level.value,
            output=validation,
            prompt_version="relation-prompt-v2",
        )
        validated_type = str(validation.get("relation_type", relation_type))
        if validated_type in {value.value for value in RelationType}:
            relation_type = validated_type
        model_confidence = float(validation.get("confidence", 0.55))
        ensemble = validation.get("_ensemble", {})
        if ensemble.get("cross_validated") and ensemble.get("agreement", 0) < 0.51:
            model_confidence *= 0.75
        score = score_relation(
            new_node,
            item.node,
            relation_type=relation_type,
            model_confidence=model_confidence,
        )
        if not relation_passes(score, relation_type):
            continue
        key = (new_node.node_id, item.node.node_id, relation_type)
        reverse_key = (item.node.node_id, new_node.node_id, relation_type)
        if key in existing_keys or reverse_key in existing_keys:
            continue
        await graph.create_relation(
            RelationCreate(
                source_node_id=new_node.node_id,
                target_node_id=item.node.node_id,
                relation_type=relation_type,
                status=RelationStatus.ACTIVE,
                confidence=score.confidence,
                association_score=score.association_score,
                semantic_similarity=score.semantic_similarity,
                lexical_similarity=score.lexical_similarity,
                topic_cohesion=score.topic_cohesion,
                evidence_support=score.evidence_support,
                graph_support=score.graph_support,
                model_confidence=score.model_confidence,
                contradiction_penalty=score.contradiction_penalty,
                score_version=score.score_version,
                calibration_version=score.calibration_version,
                origin="automatic",
                reason=(
                    "AI 自动建立：共享概念 " + "、".join(item.shared_terms[:6])
                    if item.shared_terms
                    else "AI 自动建立：语义向量发现潜在关联"
                ),
                evidence_refs=new_node.source_ids,
            )
        )


def _has_tension(node: NodeResponse) -> bool:
    text = f"{node.title}{node.content}"
    return any(marker in text for marker in ("冲突", "矛盾", "风险", "限制", "不能", "不应"))
