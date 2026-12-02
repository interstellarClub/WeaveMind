import importlib.util
import sqlite3
from pathlib import Path

import pytest

_SPEC = importlib.util.spec_from_file_location(
    "weavemind_backup",
    Path(__file__).parents[2] / "scripts" / "backup.py",
)
assert _SPEC and _SPEC.loader
backup_module = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(backup_module)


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

