#!/usr/bin/env python3
import argparse
import json
import statistics
import time
from datetime import UTC, datetime

from app.domain.nodes import NodeStatus, NodeType
from app.schemas.graph import NodeResponse
from app.services.fingerprint_service import build_node_fingerprint
from app.services.relation_scorer import score_relation


def _node(index: int) -> NodeResponse:
    now = datetime.now(UTC)
    return NodeResponse(
        node_id=f"bench-{index}",
        owner_id="benchmark",
        type=NodeType.THOUGHT,
        title=f"知识图谱性能样本 {index}",
        content=f"第 {index} 个样本用于测试指纹、关系评分和过滤性能。",
        content_summary="性能测试样本",
        entity_tags=["性能", "知识图谱"],
        status=NodeStatus.ACTIVE,
        privacy_level="L1",
        source_ids=[f"source-{index % 20}"],
        embedding_model="local-hash-64-v1",
        created_at=now,
        updated_at=now,
        version=1,
        created_by="benchmark",
    )


def _p95(values: list[float]) -> float:
    ordered = sorted(values)
    return ordered[max(0, int(len(ordered) * 0.95) - 1)]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--samples", type=int, default=500)
    args = parser.parse_args()
    fingerprint_times = []
    relation_times = []
    for index in range(args.samples):
        started = time.perf_counter()
        build_node_fingerprint(
            title=f"知识图谱性能样本 {index}",
            content=f"第 {index} 个样本用于测试指纹、关系评分和过滤性能。",
            tags=["性能", "知识图谱"],
        )
        fingerprint_times.append((time.perf_counter() - started) * 1000)
    nodes = [_node(index) for index in range(min(args.samples, 300))]
    for index in range(1, len(nodes)):
        started = time.perf_counter()
        score_relation(
            nodes[index - 1],
            nodes[index],
            relation_type="similar",
            model_confidence=0.75,
        )
        relation_times.append((time.perf_counter() - started) * 1000)
    result = {
        "samples": args.samples,
        "fingerprint_ms": {
            "p50": round(statistics.median(fingerprint_times), 4),
            "p95": round(_p95(fingerprint_times), 4),
            "max": round(max(fingerprint_times), 4),
        },
        "relation_score_ms": {
            "p50": round(statistics.median(relation_times), 4),
            "p95": round(_p95(relation_times), 4),
            "max": round(max(relation_times), 4),
        },
        "targets": {
            "fingerprint_p95_lt_100ms": _p95(fingerprint_times) < 100,
        },
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
