import pytest
from app.services.fingerprint_service import (
    FINGERPRINT_VERSION,
    build_node_fingerprint,
    simhash_distance,
)


def test_fingerprint_has_exact_and_near_duplicate_signals() -> None:
    first = build_node_fingerprint(
        title="知识图谱关系发现",
        content="知识图谱需要主动发现观点矛盾并保留证据。",
        tags=["知识图谱", "关系发现"],
    )
    duplicate = build_node_fingerprint(
        title="知识图谱关系发现",
        content="知识图谱需要主动发现观点矛盾并保留证据。",
        tags=["关系发现", "知识图谱"],
    )
    related = build_node_fingerprint(
        title="知识图谱的矛盾发现",
        content="知识图谱通过证据识别观点矛盾和关系。",
        tags=["知识图谱"],
    )
    unrelated = build_node_fingerprint(
        title="电池续航",
        content="可穿戴设备需要降低重量并改善充电体验。",
        tags=["硬件"],
    )

    assert first.content_hash == duplicate.content_hash
    assert first.simhash64 == duplicate.simhash64
    assert first.fingerprint_version == FINGERPRINT_VERSION
    assert simhash_distance(first.simhash64, related.simhash64) < simhash_distance(
        first.simhash64, unrelated.simhash64
    )


def test_fingerprint_embedding_is_normalized() -> None:
    fingerprint = build_node_fingerprint(
        title="统一数据模型",
        content="节点指纹用于匹配和关联。",
    )
    assert fingerprint.embedding_dimension == 64
    assert pytest.approx(1.0, abs=1e-6) == sum(
        value * value for value in fingerprint.embedding
    )
