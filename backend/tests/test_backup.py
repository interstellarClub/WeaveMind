import importlib.util
import json
import sqlite3
import sys
from pathlib import Path

import pytest

_SPEC = importlib.util.spec_from_file_location(
    "weavemind_backup",
    Path(__file__).parents[2] / "scripts" / "backup.py",
)
assert _SPEC and _SPEC.loader
backup_module = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(backup_module)
_RESTORE_SPEC = importlib.util.spec_from_file_location(
    "weavemind_restore",
    Path(__file__).parents[2] / "scripts" / "restore.py",
)
assert _RESTORE_SPEC and _RESTORE_SPEC.loader
sys.path.insert(0, str(Path(__file__).parents[2] / "scripts"))
restore_module = importlib.util.module_from_spec(_RESTORE_SPEC)
_RESTORE_SPEC.loader.exec_module(restore_module)


def test_backup_manifest_and_checksum_verification(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    (data_dir / "sqlite").mkdir(parents=True)
    (data_dir / "ladybug").mkdir()
    (data_dir / "objects").mkdir()
    (data_dir / "reports").mkdir()
    connection = sqlite3.connect(data_dir / "sqlite" / "weavemind.db")
    connection.execute("CREATE TABLE probe (value TEXT)")
    connection.execute("INSERT INTO probe VALUES ('ok')")
    connection.commit()
    connection.close()
    (data_dir / "ladybug" / "graph.lbug").write_bytes(b"graph")
    (data_dir / "objects" / "object.bin").write_bytes(b"object")
    (data_dir / "reports" / "report.md").write_text("# report", encoding="utf-8")

    output = tmp_path / "backup"
    manifest = backup_module.create_backup(data_dir=data_dir, output_dir=output)
    backup_module.verify_backup(output)

    assert manifest.is_file()
    assert (output / "weavemind.db").is_file()
    (output / "objects" / "object.bin").write_bytes(b"tampered")
    with pytest.raises(RuntimeError, match="checksum mismatch"):
        backup_module.verify_backup(output)


def test_restore_uses_staging_and_preserves_previous_data(tmp_path: Path) -> None:
    backup = tmp_path / "backup"
    (backup / "ladybug").mkdir(parents=True)
    (backup / "objects").mkdir()
    (backup / "reports").mkdir()
    (backup / "ladybug" / "graph.lbug").write_bytes(b"backup-graph")
    files = [
        {
            "path": str(path.relative_to(backup)),
            "size": path.stat().st_size,
            "sha256": backup_module.sha256(path),
        }
        for path in backup.rglob("*")
        if path.is_file()
    ]
    (backup / "manifest.json").write_text(
        json.dumps(
            {
                "created_at": "2026-12-05T00:00:00Z",
                "application_version": "test",
                "ladybug_version": "0.23.0",
                "schema_versions": [1, 2, 3],
                "fingerprint_versions": ["fp-v1"],
                "embedding_models": ["local"],
                "object_counts": {"nodes": 1, "relations": 0, "topics": 0},
                "files": files,
            }
        ),
        encoding="utf-8",
    )
    data = tmp_path / "data"
    (data / "ladybug").mkdir(parents=True)
    (data / "ladybug" / "graph.lbug").write_bytes(b"old-graph")

    restore_module.restore_backup(
        backup_dir=backup,
        data_dir=data,
        force=True,
    )

    assert (data / "ladybug" / "graph.lbug").read_bytes() == b"backup-graph"
    assert list((data / "restore-backups").rglob("graph.lbug"))

