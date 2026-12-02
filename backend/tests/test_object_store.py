from pathlib import Path

import pytest
from app.services.object_store import ObjectStore


def test_object_store_is_content_addressed(tmp_path: Path) -> None:
    store = ObjectStore(tmp_path)

    first = store.put_bytes(b"weave-mind")
    second = store.put_bytes(b"weave-mind")

    assert first == second
    assert store.read_bytes(first) == b"weave-mind"


def test_object_store_rejects_unsafe_digest(tmp_path: Path) -> None:
    store = ObjectStore(tmp_path)

    with pytest.raises(ValueError):
        store.path_for("../../secret")

