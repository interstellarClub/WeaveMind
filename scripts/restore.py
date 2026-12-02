#!/usr/bin/env python3
import argparse
import sqlite3
from pathlib import Path

from backup import verify_backup


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--backup", type=Path, required=True)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    if not args.force:
        raise RuntimeError(
            "restore replaces local data; stop API/Worker and pass --force"
        )
    verify_backup(args.backup)
    sqlite_source = args.backup / "weavemind.db"
    sqlite_target = args.data_dir / "sqlite" / "weavemind.db"
    sqlite_target.parent.mkdir(parents=True, exist_ok=True)
    if sqlite_source.is_file():
        source = sqlite3.connect(sqlite_source)
        target = sqlite3.connect(sqlite_target)
        try:
            source.backup(target)
        finally:
            target.close()
            source.close()
    for name in ("ladybug", "objects", "reports"):
        source_dir = args.backup / name
        if source_dir.is_dir():
            target_dir = args.data_dir / name
            if target_dir.exists():
                target_dir.rename(target_dir.with_name(f"{name}.pre-restore"))
            source_dir.rename(target_dir)
    print(f"restored {args.backup} -> {args.data_dir}")


if __name__ == "__main__":
    main()

