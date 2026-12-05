#!/usr/bin/env python3
"""Idempotently import the offline demo dataset through the public WeaveMind API.

Only API-safe entities are imported: topic roots, knowledge nodes, admitted
relations, topic memberships and commitments. Tasks, reports, events and QQ
messages are historical demo records and stay in docs/demo/demo_dataset.json
for the offline viewer; creating them would trigger real workers or require
internal-service credentials.

Run with:
    DEMO_USERNAME=owner DEMO_PASSWORD='...' \
      PYTHONPATH=backend uv run python scripts/seed_demo_dataset.py
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "docs" / "demo" / "demo_dataset.json"
BASE_URL = os.getenv("DEMO_API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
API = f"{BASE_URL}/api/v1"

NODE_FIELDS = {
    "type",
    "title",
    "content",
    "content_summary",
    "entity_tags",
    "language",
    "status",
    "origin",
    "generation_depth",
    "privacy_level",
    "quality_score",
    "value_score",
    "novelty_score",
    "topic_fit_score",
    "manual_override",
    "status_reason",
    "evidence_count",
    "attributes",
    "topic_key",
    "topic_aliases",
    "topic_stability",
    "induction_source",
    "display_color",
    "display_pinned",
    "source_ids",
    "material_ids",
    "layout_x",
    "layout_y",
}

RELATION_FIELDS = {
    "source_node_id",
    "target_node_id",
    "relation_type",
    "reason",
    "evidence_refs",
    "confidence",
    "association_score",
    "semantic_similarity",
    "lexical_similarity",
    "topic_cohesion",
    "evidence_support",
    "graph_support",
    "model_confidence",
    "contradiction_penalty",
    "score_version",
    "calibration_version",
    "origin",
    "manual_override",
    "status",
}


def request(client: httpx.Client, method: str, path: str, **kwargs: Any) -> Any:
    response = client.request(method, f"{API}{path}", **kwargs)
    if response.status_code >= 400:
        raise RuntimeError(
            f"{method} {path} failed: {response.status_code} {response.text[:500]}"
        )
    if response.status_code == 204:
        return None
    return response.json()


def main() -> None:
    username = os.getenv("DEMO_USERNAME")
    password = os.getenv("DEMO_PASSWORD")
    if not username or not password:
        raise SystemExit("set DEMO_USERNAME and DEMO_PASSWORD before seeding")

    dataset = json.loads(DATASET.read_text(encoding="utf-8"))
    stats = {
        "topics_reused": 0,
        "nodes_reused": 0,
        "nodes_created": 0,
        "relations_created": 0,
        "commitments_created": 0,
    }

    with httpx.Client(base_url=BASE_URL, timeout=30.0, follow_redirects=True) as client:
        request(client, "POST", "/auth/login", json={"username": username, "password": password})

        existing_nodes = request(client, "GET", "/nodes?limit=300")
        title_to_id = {node["title"]: node["node_id"] for node in existing_nodes}

        # 1. Topic roots are resolved through the topic API so they register as
        #    real TopicRoot vertices with topic_key aliases and stability.
        topic_map: dict[str, str] = {}
        for node in dataset["nodes"]:
            if node["type"] != "TopicRoot":
                continue
            result = request(
                client,
                "POST",
                "/topics/resolve",
                json={
                    "topic": node["title"],
                    "description": node["content_summary"],
                    "link_existing": True,
                    "induction_source": node.get("induction_source") or "user",
                },
            )
            topic_map[node["node_id"]] = result["topic"]["node_id"]
            stats["topics_reused"] += 1

        # 2. Knowledge nodes.
        node_map: dict[str, str] = {}
        node_versions: dict[str, int] = {}
        for node in dataset["nodes"]:
            if node["type"] == "TopicRoot":
                node_map[node["node_id"]] = topic_map[node["node_id"]]
                node_versions[node["node_id"]] = 1
                continue
            existing_id = title_to_id.get(node["title"])
            if existing_id:
                created = request(client, "GET", f"/nodes/{existing_id}")
                stats["nodes_reused"] += 1
            else:
                payload = {key: node[key] for key in NODE_FIELDS if key in node}
                created = request(client, "POST", "/nodes", json=payload)
                stats["nodes_created"] += 1
            node_map[node["node_id"]] = created["node_id"]
            node_versions[node["node_id"]] = created["version"]

        # 3. Topic memberships use the public node-topic assignment endpoint.
        grouped: dict[str, list[str]] = {}
        for membership in dataset["topic_memberships"]:
            node_id = membership["node_id"]
            topic_id = topic_map.get(membership["topic_id"])
            if not topic_id:
                continue
            current = grouped.setdefault(node_id, [])
            if topic_id not in current:
                current.append(topic_id)
        for node_id, topic_ids in grouped.items():
            real_node_id = node_map[node_id]
            version = request(client, "GET", f"/nodes/{real_node_id}")["version"]
            request(
                client,
                "PATCH",
                f"/nodes/{real_node_id}/topics",
                json={
                    "topic_ids": topic_ids[:3],
                    "expected_version": version,
                    "reason": "导入演示数据集：主题归属",
                },
            )

        # 4. Admitted relations. Archived relations are historical records in
        #    the JSON file only; RelationCreate does not accept archived state.
        for relation in dataset["relations"]:
            if relation["status"] != "active":
                continue
            source_id = node_map.get(relation["source_node_id"])
            target_id = node_map.get(relation["target_node_id"])
            if not source_id or not target_id:
                continue
            existing = request(client, "GET", f"/nodes/{source_id}/relations")
            duplicate = any(
                item["target_node_id"] == target_id
                and item["source_node_id"] == source_id
                and item["relation_type"] == relation["relation_type"]
                for item in existing
            )
            if duplicate:
                continue
            payload = {key: relation[key] for key in RELATION_FIELDS if key in relation}
            payload["source_node_id"] = source_id
            payload["target_node_id"] = target_id
            request(client, "POST", "/relations", json=payload)
            stats["relations_created"] += 1

        # 5. Commitments.
        existing_commitments = {
            item["description"] for item in request(client, "GET", "/commitments")
        }
        for commitment in dataset["commitments"]:
            if commitment["description"] in existing_commitments:
                continue
            request(
                client,
                "POST",
                "/commitments",
                json={
                    "description": commitment["description"],
                    "due_at": commitment["due_at"],
                },
            )
            stats["commitments_created"] += 1

    print("Demo dataset imported through the public API:")
    for key, value in stats.items():
        print(f"  {key}: {value}")
    print("Historical tasks, reports, events and QQ messages stay in the offline viewer.")


if __name__ == "__main__":
    main()
