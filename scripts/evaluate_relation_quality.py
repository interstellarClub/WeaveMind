#!/usr/bin/env python3
import argparse
import json
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

from app.domain.nodes import NodeStatus, NodeType
from app.schemas.graph import NodeResponse
from app.services.relation_scorer import relation_passes, score_relation_text


def _node(case_id: str, side: str, payload: dict) -> NodeResponse:
    now = datetime.now(UTC)
    return NodeResponse(
        node_id=f"{case_id}-{side}",
        owner_id="evaluation",
        type=NodeType.THOUGHT,
        title=payload["title"],
        content=payload["content"],
        content_summary=payload["content"][:280],
        entity_tags=payload.get("tags", []),
        status=NodeStatus.ACTIVE,
        privacy_level="L1",
        source_ids=[],
        embedding_model="",
        created_at=now,
        updated_at=now,
        version=1,
        created_by="evaluation",
    )


def _safe_div(left: float, right: float) -> float:
    return left / right if right else 0.0


def _pr_auc(rows: list[tuple[float, int]]) -> float:
    if not rows or not any(label for _score, label in rows):
        return 0.0
    rows = sorted(rows, reverse=True)
    positives = sum(label for _score, label in rows)
    tp = fp = 0
    previous_recall = 0.0
    area = 0.0
    for _score, label in rows:
        tp += label
        fp += 1 - label
        recall = _safe_div(tp, positives)
        precision = _safe_div(tp, tp + fp)
        area += (recall - previous_recall) * precision
        previous_recall = recall
    return area


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--cases",
        type=Path,
        default=Path("docs/evaluation/relation-cases-v2.json"),
    )
    args = parser.parse_args()
    dataset = json.loads(args.cases.read_text(encoding="utf-8"))

    labels = sorted(
        {case["expected"] for case in dataset["cases"]}
        | {"similar", "complementary", "tension"}
    )
    counts: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    confidence_rows: list[tuple[float, int]] = []
    predictions: list[dict] = []

    for case in dataset["cases"]:
        source = _node(case["id"], "source", case["source"])
        target = _node(case["id"], "target", case["target"])
        expected = case["expected"]
        candidate_type = expected if expected != "no_relation" else "similar"
        score = score_relation_text(
            source,
            target_title=target.title,
            target_content=target.content,
            target_tags=target.entity_tags,
            target_source_ids=target.source_ids,
            relation_type=candidate_type,
            model_confidence=case.get("model_confidence", 0.0),
        )
        predicted = candidate_type if relation_passes(score, candidate_type) else "no_relation"
        counts[expected]["support"] += 1
        if predicted == expected:
            counts[expected]["tp"] += 1
        else:
            counts[expected]["fn"] += 1
            counts[predicted]["fp"] += 1
        confidence_rows.append((score.confidence, int(expected != "no_relation")))
        predictions.append(
            {
                "id": case["id"],
                "expected": expected,
                "predicted": predicted,
                "association_score": score.association_score,
                "confidence": score.confidence,
            }
        )

    metrics = {}
    for label in labels:
        tp = counts[label]["tp"]
        fp = counts[label]["fp"]
        fn = counts[label]["fn"]
        precision = _safe_div(tp, tp + fp)
        recall = _safe_div(tp, tp + fn)
        f1 = _safe_div(2 * precision * recall, precision + recall)
        metrics[label] = {
            "support": counts[label]["support"],
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
        }

    macro_f1 = sum(item["f1"] for item in metrics.values()) / len(metrics)
    negative_support = counts["no_relation"]["support"]
    fpr = _safe_div(counts["no_relation"]["fn"], negative_support)
    brier = sum((confidence - label) ** 2 for confidence, label in confidence_rows) / len(
        confidence_rows
    )
    bins: dict[int, list[tuple[float, int]]] = defaultdict(list)
    for confidence, label in confidence_rows:
        bins[min(9, int(confidence * 10))].append((confidence, label))
    ece = sum(
        len(values)
        / len(confidence_rows)
        * abs(
            sum(value for value, _label in values) / len(values)
            - sum(label for _value, label in values) / len(values)
        )
        for values in bins.values()
    )

    result = {
        "dataset": str(args.cases),
        "dataset_version": dataset["version"],
        "cases": len(dataset["cases"]),
        "macro_f1": round(macro_f1, 4),
        "pr_auc": round(_pr_auc(confidence_rows), 4),
        "false_positive_rate": round(fpr, 4),
        "brier_score": round(brier, 4),
        "ece": round(ece, 4),
        "metrics": metrics,
        "predictions": predictions,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
