from app.ai.privacy import REDACTED_TEXT, sanitize_model_context, sanitize_node_for_model


def test_sanitize_model_context_redacts_each_l3_node() -> None:
    context = {
        "center": {
            "node_id": "center",
            "privacy_level": "L1",
            "title": "公开标题",
            "content": "可以外发",
        },
        "related_nodes": [
            {
                "node_id": "related-l2",
                "privacy_level": "L2",
                "title": "受限标题",
                "content": "需要任务级授权",
            },
            {
                "node_id": "related-l3",
                "privacy_level": "L3",
                "title": "绝密标题",
                "content": "绝密正文",
                "entity_tags": ["绝密标签"],
                "source_ids": ["secret-source"],
            },
        ],
    }

    safe, redacted = sanitize_model_context(context)

    assert redacted == ["related-l3"]
    assert safe["center"]["content"] == "可以外发"
    assert safe["related_nodes"][1]["title"] == REDACTED_TEXT
    assert safe["related_nodes"][1]["content"] == ""
    assert safe["related_nodes"][1]["entity_tags"] == []
    assert "绝密" not in str(safe)


def test_sanitize_node_for_model_handles_center_l3() -> None:
    safe, redacted = sanitize_node_for_model(
        {
            "node_id": "center",
            "privacy_level": "L3",
            "title": "私密标题",
            "content": "私密正文",
        }
    )

    assert redacted is True
    assert safe["node_id"] == "center"
    assert safe["title"] == REDACTED_TEXT
    assert "私密正文" not in str(safe)
