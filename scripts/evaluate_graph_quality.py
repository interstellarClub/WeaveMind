#!/usr/bin/env python3
import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

import ladybug
from app.services.embedding_service import cosine_similarity
from app.services.fingerprint_service import simhash_distance


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--graph",
        type=Path,
        default=Path("data/ladybug/weavemind.lbug"),
    )
    parser.add_argument("--duplicates", type=Path)
    parser.add_argument("--junk-quality-threshold", type=float, default=0.35)
    args = parser.parse_args()
    database = ladybug.Database(str(args.graph))
    connection = ladybug.Connection(database)
    try:
        nodes = _node_rows(connection)
        memberships = _membership_rows(connection)
        fingerprints = _fingerprint_rows(connection)
    finally:
        connection.close()
        database.close()
    metrics = graph_metrics(
        nodes,
        memberships,
        fingerprints,
        junk_quality_threshold=args.junk_quality_threshold,
    )
    if args.duplicates and args.duplicates.is_file():
        metrics["duplicate_annotation"] = duplicate_metrics(
            json.loads(args.duplicates.read_text(encoding="utf-8")),
            fingerprints,
        )
    print(json.dumps(metrics, ensure_ascii=False, indent=2))


def graph_metrics(
    nodes: list[dict],
    memberships: list[dict],
    fingerprints: list[dict],
    *,
    junk_quality_threshold: float,
) -> dict:
    topics = [node for node in nodes if node["type"] == "TopicRoot"]
    knowledge = [node for node in nodes if node["type"] != "TopicRoot"]
    archived = [
        node for node in nodes if node["status"] in {"archived", "rejected"}
    ]
    members_by_node: dict[str, set[str]] = defaultdict(set)
    members_by_topic: dict[str, set[str]] = defaultdict(set)
    for membership in memberships:
        members_by_node[membership["source_node_id"]].add(
            membership["target_node_id"]
        )
        members_by_topic[membership["target_node_id"]].add(
            membership["source_node_id"]
        )
    topic_sizes = [len(values) for values in members_by_topic.values()]
    multi_topic_nodes = sum(len(values) > 1 for values in members_by_node.values())
    noisy_nodes = sum(
        int(node.get("quality_score") or 0.5) < junk_quality_threshold
        for node in knowledge
        if node["status"] not in {"archived", "rejected"}
    )
    hash_counts = Counter(row["content_hash"] for row in fingerprints)
    duplicate_residuals = sum(count - 1 for count in hash_counts.values() if count > 1)
    total = max(len(nodes), 1)
    return {
        "nodes": len(nodes),
        "knowledge_nodes": len(knowledge),
        "topics": len(topics),
        "archived_nodes": len(archived),
        "archive_rate": round(len(archived) / total, 4),
        "junk_node_rate": round(noisy_nodes / max(len(knowledge), 1), 4),
        "unit_topic_growth": round(len(knowledge) / max(len(topics), 1), 4),
        "topic_size": {
            "min": min(topic_sizes) if topic_sizes else 0,
            "max": max(topic_sizes) if topic_sizes else 0,
            "mean": round(sum(topic_sizes) / max(len(topic_sizes), 1), 4),
        },
        "multi_topic_node_rate": round(
            multi_topic_nodes / max(len(knowledge), 1),
            4,
        ),
        "exact_duplicate_residuals": duplicate_residuals,
        "exact_duplicate_residual_rate": round(
            duplicate_residuals / max(len(fingerprints), 1),
            4,
        ),
        "topic_noise_rate": round(1 - (multi_topic_nodes / max(len(knowledge), 1)), 4),
    }


def duplicate_metrics(annotation: dict, fingerprints: list[dict]) -> dict:
    by_node = {row["node_id"]: row for row in fingerprints}
    tp = fp = fn = tn = 0
    errors = []
    for pair in annotation.get("pairs", []):
        left = by_node.get(pair["left_node_id"])
        right = by_node.get(pair["right_node_id"])
        if left is None or right is None:
            errors.append({"pair": pair, "error": "missing_fingerprint"})
            continue
        prediction = duplicate_prediction(left, right)
        expected = bool(pair["duplicate"])
        if prediction and expected:
            tp += 1
        elif prediction and not expected:
            fp += 1
        elif not prediction and expected:
            fn += 1
        else:
            tn += 1
    precision = tp / max(tp + fp, 1)
    recall = tp / max(tp + fn, 1)
    false_merge_rate = fp / max(tp + fp, 1)
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "false_merge_rate": round(false_merge_rate, 4),
        "errors": errors,
    }


def duplicate_prediction(left: dict, right: dict) -> bool:
    if left["content_hash"] == right["content_hash"]:
        return True
    if (
        simhash_distance(left["simhash64"], right["simhash64"]) <= 3
        and left["embedding_model"] == right["embedding_model"]
    ):
        return cosine_similarity(left["embedding"], right["embedding"]) >= 0.85
    if left["embedding_model"] == right["embedding_model"] and left["embedding"]:
        return cosine_similarity(left["embedding"], right["embedding"]) >= 0.85
    return False


def _node_rows(connection) -> list[dict]:
    rows = connection.execute(
        """MATCH (n:KnowledgeNode)
        RETURN n.node_id, n.type, n.status, n.quality_score"""
    ).get_all()
    return [
        {
            "node_id": str(row[0]),
            "type": str(row[1]),
            "status": str(row[2]),
            "quality_score": float(row[3] or 0.0),
        }
        for row in rows
    ]


def _membership_rows(connection) -> list[dict]:
    rows = connection.execute(
        """MATCH (n:KnowledgeNode)-[:TopicMembership]->(t:KnowledgeNode)
        RETURN n.node_id, t.node_id"""
    ).get_all()
    return [
        {"source_node_id": str(row[0]), "target_node_id": str(row[1])}
        for row in rows
    ]


def _fingerprint_rows(connection) -> list[dict]:
    rows = connection.execute(
        """MATCH (f:NodeFingerprint)
        RETURN f.node_id, f.content_hash, f.simhash64, f.embedding,
               f.embedding_model"""
    ).get_all()
    return [
        {
            "node_id": str(row[0]),
            "content_hash": str(row[1]),
            "simhash64": int(row[2]),
            "embedding": [float(value) for value in row[3]],
            "embedding_model": str(row[4]),
        }
        for row in rows
    ]


if __name__ == "__main__":
    main()
