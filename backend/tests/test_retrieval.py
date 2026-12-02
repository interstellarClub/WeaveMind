import pytest
from app.services.embedding_service import cosine_similarity, embed_text


def test_local_embedding_is_normalized_and_similar_to_shared_topics() -> None:
    left = embed_text("知识图谱需要发现想法之间的冲突")
    right = embed_text("知识管理通过图谱发现观点矛盾")
    unrelated = embed_text("可穿戴设备的电池续航")

    assert cosine_similarity(left, left) == pytest.approx(1.0)
    assert cosine_similarity(left, right) > cosine_similarity(left, unrelated)
