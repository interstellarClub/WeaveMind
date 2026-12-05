#!/usr/bin/env python3
import argparse
import hashlib
import json
import random
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from statistics import mean

from app.domain.nodes import NodeStatus, NodeType
from app.schemas.graph import NodeResponse
from app.services.relation_scorer import relation_passes, score_relation_text

RELATION_LABELS = {
    "similar",
    "complementary",
    "tension",
    "causal",
    "supports",
    "evolves_to",
    "no_relation",
}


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
        source_ids=payload.get("source_ids", []),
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


def _roc_auc(rows: list[tuple[float, int]]) -> float:
    positives = sum(label for _score, label in rows)
    negatives = len(rows) - positives
    if not positives or not negatives:
        return 0.0
    sorted_rows = sorted(rows, key=lambda item: item[0])
    rank_sum = 0.0
    index = 0
    while index < len(sorted_rows):
        end = index + 1
        while end < len(sorted_rows) and sorted_rows[end][0] == sorted_rows[index][0]:
            end += 1
        average_rank = (index + 1 + end) / 2
        rank_sum += average_rank * sum(
            label for _score, label in sorted_rows[index:end]
        )
        index = end
    return (rank_sum - positives * (positives + 1) / 2) / (positives * negatives)


def _brier(rows: list[tuple[float, int]]) -> float:
    return mean((score - label) ** 2 for score, label in rows)


def _ece(rows: list[tuple[float, int]], *, bins: int = 10) -> float:
    grouped: dict[int, list[tuple[float, int]]] = defaultdict(list)
    for score, label in rows:
        grouped[min(bins - 1, int(score * bins))].append((score, label))
    return sum(
        len(values)
        / len(rows)
        * abs(
            mean(value for value, _label in values)
            - mean(label for _value, label in values)
        )
        for values in grouped.values()
    )


def _reliability_curve(
    rows: list[tuple[float, int]],
    *,
    bins: int = 10,
) -> list[dict]:
    grouped: dict[int, list[tuple[float, int]]] = defaultdict(list)
    for score, label in rows:
        grouped[min(bins - 1, int(score * bins))].append((score, label))
    return [
        {
            "bin": index,
            "count": len(grouped[index]),
            "confidence": round(mean(score for score, _label in grouped[index]), 4),
            "accuracy": round(mean(label for _score, label in grouped[index]), 4),
        }
        for index in sorted(grouped)
    ]


def _classification_metrics(
    labels: list[str],
    cases: list[dict],
    predictions: list[str],
) -> tuple[dict, float]:
    counts: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for case, predicted in zip(cases, predictions, strict=True):
        expected = case["expected"]
        counts[expected]["support"] += 1
        if predicted == expected:
            counts[expected]["tp"] += 1
        else:
            counts[expected]["fn"] += 1
            counts[predicted]["fp"] += 1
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
    return metrics, mean(item["f1"] for item in metrics.values())


def _bootstrap_confidence_intervals(
    cases: list[dict],
    scored_rows: list[dict],
    *,
    labels: list[str],
    iterations: int,
    seed: int,
) -> dict[str, list[float]]:
    if iterations <= 0:
        return {}
    rng = random.Random(seed)
    samples: dict[str, list[float]] = defaultdict(list)
    for _ in range(iterations):
        indexes = [rng.randrange(len(cases)) for _ in cases]
        sampled_cases = [cases[index] for index in indexes]
        sampled_rows = [scored_rows[index] for index in indexes]
        predictions = [row["predicted"] for row in sampled_rows]
        _metrics, macro_f1 = _classification_metrics(
            labels,
            sampled_cases,
            predictions,
        )
        confidence_rows = [
            (row["confidence"], int(row["expected"] != "no_relation"))
            for row in sampled_rows
        ]
        samples["macro_f1"].append(macro_f1)
        samples["pr_auc"].append(_pr_auc(confidence_rows))
        samples["roc_auc"].append(_roc_auc(confidence_rows))
        samples["brier_score"].append(_brier(confidence_rows))
        samples["ece"].append(_ece(confidence_rows))
    intervals = {}
    for metric, values in samples.items():
        values.sort()
        intervals[metric] = [
            round(values[int(len(values) * 0.025)], 4),
            round(values[int(len(values) * 0.975) - 1], 4),
        ]
    return intervals


def _cohens_kappa(left: list[str], right: list[str]) -> float | None:
    if not left or len(left) != len(right):
        return None
    observed = _safe_div(
        sum(a == b for a, b in zip(left, right, strict=True)),
        len(left),
    )
    categories = set(left) | set(right)
    expected = sum(
        _safe_div(left.count(label), len(left))
        * _safe_div(right.count(label), len(right))
        for label in categories
    )
    return round((observed - expected) / (1 - expected), 4) if expected < 1 else 1.0


def _score_cases(cases: list[dict]) -> list[dict]:
    scored_rows = []
    for case in cases:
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
        predicted = (
            candidate_type
            if relation_passes(score, candidate_type)
            else "no_relation"
        )
        scored_rows.append(
            {
                "id": case["id"],
                "expected": expected,
                "predicted": predicted,
                "candidate_type": candidate_type,
                "association_score": score.association_score,
                "confidence": score.confidence,
                "semantic_similarity": score.semantic_similarity,
                "lexical_similarity": score.lexical_similarity,
                "topic_cohesion": score.topic_cohesion,
                "evidence_support": score.evidence_support,
                "graph_support": score.graph_support,
                "model_confidence": score.model_confidence,
                "contradiction_penalty": score.contradiction_penalty,
            }
        )
    return scored_rows


def _baseline_results(
    cases: list[dict],
    rows: list[dict],
    labels: list[str],
) -> dict[str, dict]:
    strategies = {
        "A_vector_only": lambda row: row["semantic_similarity"] >= 0.50,
        "B_vector_single_model": lambda row: (
            0.65 * row["semantic_similarity"] + 0.35 * row["model_confidence"] >= 0.50
        ),
        "C_graph_evidence_model": lambda row: (
            row["semantic_similarity"] >= 0.50
            and row["association_score"] >= 0.50
            and row["graph_support"] >= 0.50
        ),
        "D_full_v1_2": lambda row: relation_passes(
            type(
                "Score",
                (),
                {
                    "semantic_similarity": row["semantic_similarity"],
                    "association_score": row["association_score"],
                    "confidence": row["confidence"],
                },
            )(),
            row["candidate_type"],
        ),
    }
    result = {}
    for name, strategy in strategies.items():
        predictions = [
            row["candidate_type"] if strategy(row) else "no_relation"
            for row in rows
        ]
        metrics, macro_f1 = _classification_metrics(labels, cases, predictions)
        result[name] = {
            "macro_f1": round(macro_f1, 4),
            "metrics": metrics,
        }
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--cases",
        type=Path,
        default=Path("docs/evaluation/relation-cases-v2.json"),
    )
    parser.add_argument(
        "--split",
        choices=["all", "train", "validation", "test"],
        default="test",
    )
    parser.add_argument("--bootstrap-iterations", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=20261205)
    args = parser.parse_args()
    raw = args.cases.read_bytes()
    dataset = json.loads(raw)
    all_cases = dataset["cases"]
    cases = (
        all_cases
        if args.split == "all"
        else [case for case in all_cases if case.get("split", "test") == args.split]
    )
    if not cases:
        raise SystemExit(f"split {args.split!r} has no evaluation cases")
    labels = sorted({case["expected"] for case in all_cases} | RELATION_LABELS)
    scored_rows = _score_cases(cases)
    predictions = [row["predicted"] for row in scored_rows]
    metrics, macro_f1 = _classification_metrics(labels, cases, predictions)
    confidence_rows = [
        (row["confidence"], int(row["expected"] != "no_relation"))
        for row in scored_rows
    ]
    negative_support = sum(row["expected"] == "no_relation" for row in scored_rows)
    false_positives = sum(
        row["expected"] == "no_relation" and row["predicted"] != "no_relation"
        for row in scored_rows
    )
    annotation_pairs = [
        (case["annotator_a"], case["annotator_b"])
        for case in cases
        if case.get("annotator_a") and case.get("annotator_b")
    ]
    kappa = _cohens_kappa(
        [left for left, _right in annotation_pairs],
        [right for _left, right in annotation_pairs],
    )
    groups = sorted({case.get("topic_group", "ungrouped") for case in cases})
    predicted_positive = sum(row["predicted"] != "no_relation" for row in scored_rows)
    correct_positive = sum(
        row["expected"] != "no_relation"
        and row["predicted"] == row["expected"]
        for row in scored_rows
    )
    result = {
        "dataset": str(args.cases),
        "dataset_version": dataset["version"],
        "dataset_sha256": hashlib.sha256(raw).hexdigest(),
        "split": args.split,
        "cases": len(cases),
        "topic_groups": groups,
        "macro_f1": round(macro_f1, 4),
        "pr_auc": round(_pr_auc(confidence_rows), 4),
        "roc_auc": round(_roc_auc(confidence_rows), 4),
        "false_positive_rate": round(
            _safe_div(false_positives, negative_support),
            4,
        ),
        "brier_score": round(_brier(confidence_rows), 4),
        "ece": round(_ece(confidence_rows), 4),
        "cohens_kappa": kappa,
        "confidence_intervals_95": _bootstrap_confidence_intervals(
            cases,
            scored_rows,
            labels=labels,
            iterations=args.bootstrap_iterations,
            seed=args.seed,
        ),
        "reliability_curve": _reliability_curve(confidence_rows),
        "metrics": metrics,
        "baselines": _baseline_results(cases, scored_rows, labels),
        "release_gate": {
            "sample_sufficient": len(cases) >= 200 and len(annotation_pairs) >= 40,
            "precision_target_0_85": _safe_div(
                correct_positive,
                predicted_positive,
            )
            >= 0.85,
            "ece_target_0_10": _ece(confidence_rows) <= 0.10,
            "annotation_kappa_target_0_60": (kappa or 0.0) >= 0.60,
        },
        "reproducibility": {
            "random_seed": args.seed,
            "score_version": "relation-score-v2",
            "calibration_version": "heuristic-v1",
            "prompt_version": "relation-prompt-v2",
        },
        "predictions": scored_rows,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
