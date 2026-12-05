#!/usr/bin/env python3
import argparse
import shutil
import sqlite3
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from backup import verify_backup


def restore_backup(
    *,
    backup_dir: Path,
    data_dir: Path,
    force: bool,
) -> None:
    if not force:
        raise RuntimeError(
            "restore replaces local data; stop API/Worker and pass --force"
        )
    verify_backup(backup_dir)
    backup_dir = backup_dir.resolve()
    data_dir = data_dir.resolve()
    data_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    staging = Path(
        tempfile.mkdtemp(prefix=".weavemind-restore-", dir=data_dir.parent)
    )
    rollback_dir = data_dir / "restore-backups" / timestamp
    rollback_dir.mkdir(parents=True, exist_ok=True)
    moved: list[tuple[Path, Path]] = []
    installed: list[Path] = []
    try:
        for name in ("ladybug", "objects", "reports"):
            source_dir = backup_dir / name
            if source_dir.is_dir():
                shutil.copytree(
                    source_dir,
                    staging / name,
                    symlinks=False,
                )
        sqlite_source = backup_dir / "weavemind.db"
        staged_sqlite = staging / "sqlite" / "weavemind.db"
        if sqlite_source.is_file():
            staged_sqlite.parent.mkdir(parents=True, exist_ok=True)
            _copy_sqlite(sqlite_source, staged_sqlite)

        targets = [
            ("ladybug", staging / "ladybug"),
            ("objects", staging / "objects"),
            ("reports", staging / "reports"),
        ]
        for name, staged in targets:
            if not staged.exists():
                continue
            target = data_dir / name
            if target.exists():
                preserved = rollback_dir / name
                target.rename(preserved)
                moved.append((preserved, target))
            staged.rename(target)
            installed.append(target)

        if staged_sqlite.is_file():
            target_sqlite = data_dir / "sqlite" / "weavemind.db"
            target_sqlite.parent.mkdir(parents=True, exist_ok=True)
            if target_sqlite.exists():
                preserved_sqlite = rollback_dir / "weavemind.db"
                target_sqlite.rename(preserved_sqlite)
                moved.append((preserved_sqlite, target_sqlite))
            _copy_sqlite(staged_sqlite, target_sqlite)
            installed.append(target_sqlite)
    except Exception:
        for target in installed:
            if target.is_dir():
                shutil.rmtree(target, ignore_errors=True)
            elif target.exists():
                target.unlink()
        for preserved, target in reversed(moved):
            if preserved.exists():
                preserved.rename(target)
        raise
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    print(
        f"restored {backup_dir} -> {data_dir}; "
        f"pre-restore data preserved in {rollback_dir}"
    )


def _copy_sqlite(source: Path, target: Path) -> None:
    source_connection = sqlite3.connect(source)
    target_connection = sqlite3.connect(target)
    try:
        source_connection.backup(target_connection)
    finally:
        target_connection.close()
        source_connection.close()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--backup", type=Path, required=True)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    restore_backup(
        backup_dir=args.backup,
        data_dir=args.data_dir,
        force=args.force,
    )


if __name__ == "__main__":
    main()
