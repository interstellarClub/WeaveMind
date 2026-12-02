#!/usr/bin/env python3
import argparse
import hashlib
import json
import shutil
import sqlite3
from datetime import UTC, datetime
from pathlib import Path


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def create_backup(*, data_dir: Path, output_dir: Path) -> Path:
    data_dir = data_dir.resolve()
    output_dir = output_dir.resolve()
    if output_dir.exists() and any(output_dir.iterdir()):
        raise RuntimeError(f"backup target must be empty: {output_dir}")
    output_dir.mkdir(parents=True, exist_ok=True)
    sqlite_source = data_dir / "sqlite" / "weavemind.db"
    sqlite_target = output_dir / "weavemind.db"
    if sqlite_source.is_file():
        source_connection = sqlite3.connect(sqlite_source)
        target_connection = sqlite3.connect(sqlite_target)
        try:
            source_connection.backup(target_connection)
        finally:
            target_connection.close()
            source_connection.close()

    ladybug_source = data_dir / "ladybug"
    ladybug_target = output_dir / "ladybug"
    if ladybug_source.is_dir():
        shutil.copytree(ladybug_source, ladybug_target)

    for name in ("objects", "reports"):
        source = data_dir / name
        if source.is_dir():
            shutil.copytree(source, output_dir / name)

    files = [
        {
            "path": str(path.relative_to(output_dir)),
            "size": path.stat().st_size,
            "sha256": sha256(path),
        }
        for path in sorted(output_dir.rglob("*"))
        if path.is_file()
    ]
    manifest = {
        "created_at": datetime.now(UTC).isoformat(),
        "application_version": "0.1.0",
        "ladybug_version": "0.23.0",
        "files": files,
    }
    manifest_path = output_dir / "manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return manifest_path


def verify_backup(backup_dir: Path) -> None:
    manifest_path = backup_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    for item in manifest["files"]:
        path = backup_dir / item["path"]
        if not path.is_file():
            raise RuntimeError(f"missing backup file: {path}")
        if path.stat().st_size != item["size"] or sha256(path) != item["sha256"]:
            raise RuntimeError(f"checksum mismatch: {path}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    output = args.output or Path("data/backups") / timestamp
    manifest = create_backup(data_dir=args.data_dir, output_dir=output)
    verify_backup(output)
    print(manifest)


if __name__ == "__main__":
    main()

