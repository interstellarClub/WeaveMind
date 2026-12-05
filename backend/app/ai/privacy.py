from copy import deepcopy
from typing import Any

from app.domain.privacy import PrivacyLevel

REDACTED_TEXT = "[内容已因隐私策略隔离]"


def sanitize_model_context(
    context: dict[str, Any],
) -> tuple[dict[str, Any], list[str]]:
    """Remove L3 content from model-facing context.

    Every node is evaluated independently. A low-privacy center node cannot
    cause a highly private related node to be disclosed to a model provider.
    """

    safe = deepcopy(context)
    redacted_ids: list[str] = []
    for key in ("center", "related_nodes"):
        value = safe.get(key)
        if isinstance(value, dict):
            candidates = [value]
        elif isinstance(value, list):
            candidates = value
        else:
            continue
        for node in candidates:
            if not isinstance(node, dict):
                continue
            if str(node.get("privacy_level", "")) != PrivacyLevel.L3.value:
                continue
            node_id = str(node.get("node_id", ""))
            redacted_ids.append(node_id)
            node.update(
                {
                    "title": REDACTED_TEXT,
                    "content": "",
                    "content_summary": REDACTED_TEXT,
                    "entity_tags": [],
                    "source_ids": [],
                    "material_refs": [],
                }
            )
    return safe, redacted_ids


def sanitize_node_for_model(node: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    safe = deepcopy(node)
    if str(safe.get("privacy_level", "")) != PrivacyLevel.L3.value:
        return safe, False
    safe.update(
        {
            "title": REDACTED_TEXT,
            "content": "",
            "content_summary": REDACTED_TEXT,
            "entity_tags": [],
            "source_ids": [],
            "material_refs": [],
        }
    )
    return safe, True
