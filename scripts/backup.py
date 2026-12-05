#!/usr/bin/env python3
import argparse
import hashlib
import json
import shutil
import sqlite3
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import ladybug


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
        raise RuntimeError("backup target must be empty")
    _require_api_stopped()
    graph_metrics = _inspect_graph(data_dir / "ladybug" / "weavemind.lbug")
    output_dir.mkdir(parents=True, exist_ok=True)

    sqlite_source = data_dir / "sqlite" / "weavemind.db"
    sqlite_target = output_dir / "weavemind.db"
    if sqlite_source.is_file():
        _backup_sqlite(sqlite_source, sqlite_target)

    for name in ("ladybug", "objects", "reports"):
        source = data_dir / name
        if source.is_dir():
            shutil.copytree(source, output_dir / name, symlinks=False)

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
        "application_version": "0.2.0",
        "ladybug_version": ladybug.__version__
        if hasattr(ladybug, "__version__")
        else "0.23.0",
        "schema_versions": graph_metrics["schema_versions"],
        "fingerprint_versions": graph_metrics["fingerprint_versions"],
        "embedding_models": graph_metrics["embedding_models"],
        "object_counts": graph_metrics["object_counts"],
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
    required = {
        "created_at",
        "application_version",
        "ladybug_version",
        "schema_versions",
        "fingerprint_versions",
        "embedding_models",
        "object_counts",
        "files",
    }
    missing = required - set(manifest)
    if missing:
        raise RuntimeError(f"backup manifest missing fields: {sorted(missing)}")
    for item in manifest["files"]:
        path = backup_dir / item["path"]
        if not path.is_file():
            raise RuntimeError(f"missing backup file: {path}")
        if path.stat().st_size != item["size"] or sha256(path) != item["sha256"]:
            raise RuntimeError(f"checksum mismatch: {path}")


def _backup_sqlite(source: Path, target: Path) -> None:
    source_connection = sqlite3.connect(source)
    target_connection = sqlite3.connect(target)
    try:
        source_connection.backup(target_connection)
    finally:
        target_connection.close()
        source_connection.close()


def _inspect_graph(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {
            "schema_versions": [],
            "fingerprint_versions": [],
            "embedding_models": [],
            "object_counts": {},
        }
    try:
        database = ladybug.Database(str(path))
        connection = ladybug.Connection(database)
        try:
            schema_versions = [
                int(row[0])
                for row in connection.execute(
                    "MATCH (m:SchemaMigration) RETURN m.version"
                ).get_all()
            ]
            fingerprints = [
                str(row[0])
                for row in connection.execute(
                    "MATCH (f:NodeFingerprint) "
                    "RETURN DISTINCT f.fingerprint_version"
                ).get_all()
            ]
            embedding_models = [
                str(row[0])
                for row in connection.execute(
                    "MATCH (f:NodeFingerprint) "
                    "RETURN DISTINCT f.embedding_model"
                ).get_all()
            ]
            object_counts = {
                "nodes": int(
                    connection.execute(
                        "MATCH (n:KnowledgeNode) RETURN count(n)"
                    ).get_all()[0][0]
                ),
                "relations": int(
                    connection.execute(
                        "MATCH ()-[r:KnowledgeRelation]->() RETURN count(r)"
                    ).get_all()[0][0]
                ),
                "topics": int(
                    connection.execute(
                        "MATCH (n:KnowledgeNode {type: 'TopicRoot'}) RETURN count(n)"
                    ).get_all()[0][0]
                ),
            }
        finally:
            connection.close()
            database.close()
    except Exception as error:
        raise RuntimeError(
            "LadybugDB 无法一致性打开；请先停止 API 后重新备份"
        ) from error
    return {
        "schema_versions": sorted(schema_versions),
        "fingerprint_versions": sorted(fingerprints),
        "embedding_models": sorted(embedding_models),
        "object_counts": object_counts,
    }


def _require_api_stopped() -> None:
    try:
        with urllib.request.urlopen("http://127.0.0.1:8000/health", timeout=1):
            raise RuntimeError(
                "FastAPI 仍在运行，请先停止 API 和 Worker 再执行一致性备份"
            )
    except (urllib.error.URLError, ConnectionError, TimeoutError):
        return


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
