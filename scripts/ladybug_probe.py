"""Minimal LadybugDB platform and lifecycle probe.

The concrete API is discovered at runtime to keep this early feasibility check
usable across compatible 0.23.x builds. Stage 2 replaces this with the typed
repository adapter.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import shutil
import tempfile
from pathlib import Path
from typing import Any


def _load_driver() -> tuple[Any, str]:
    try:
        import ladybug as driver

        return driver, "ladybug"
    except ImportError as first_error:
        try:
            import real_ladybug as driver  # type: ignore[import-not-found]

            return driver, "real_ladybug"
        except ImportError:
            raise RuntimeError(
                "Neither 'ladybug' nor its compatible alias could be imported"
            ) from first_error


def _database_factory(driver: Any) -> Any:
    for name in ("Database", "AsyncDatabase"):
        candidate = getattr(driver, name, None)
        if candidate is not None:
            return candidate
    raise RuntimeError("LadybugDB package does not expose Database/AsyncDatabase")


def _read_all(connection: Any, query: str) -> list[list[Any]]:
    result = connection.execute(query)
    try:
        return result.get_all()
    finally:
        result.close()


def _run_async_probe(database_path: Path, driver: Any) -> None:
    async def probe() -> None:
        database = driver.Database(str(database_path))
        connection = driver.AsyncConnection(database)
        try:
            result = await connection.execute(
                "MATCH (n:Probe) RETURN n.id AS id, n.value AS value"
            )
            rows = result.get_all()
            result.close()
            if rows != [["probe-1", "persisted"]]:
                raise AssertionError(f"unexpected async query result: {rows}")
        finally:
            connection.close()
            database.close()

    asyncio.run(probe())


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--keep",
        action="store_true",
        help="keep the probe database directory for inspection",
    )
    args = parser.parse_args()

    driver, module_name = _load_driver()
    database_factory = _database_factory(driver)
    workdir = Path(tempfile.mkdtemp(prefix="weavemind-ladybug-"))
    database_path = workdir / "probe.lbug"
    try:
        database = database_factory(str(database_path))
        connection = driver.Connection(database)
        _read_all(
            connection,
            "CREATE NODE TABLE Probe(id STRING, value STRING, PRIMARY KEY(id))",
        )
        _read_all(connection, "BEGIN TRANSACTION")
        _read_all(connection, "CREATE (:Probe {id: 'rolled-back', value: 'no'})")
        _read_all(connection, "ROLLBACK")
        _read_all(
            connection,
            "CREATE (:Probe {id: 'probe-1', value: 'persisted'})",
        )
        rows = _read_all(
            connection,
            "MATCH (n:Probe) RETURN n.id AS id, n.value AS value ORDER BY id",
        )
        if rows != [["probe-1", "persisted"]]:
            raise AssertionError(f"unexpected query result: {rows}")

        second_open_blocked = False
        try:
            second_database = driver.Database(str(database_path))
            second_database.close()
        except RuntimeError:
            second_open_blocked = True

        connection.close()
        database.close()

        reopened = database_factory(str(database_path))
        reopened_connection = driver.Connection(reopened)
        persisted_rows = _read_all(
            reopened_connection,
            "MATCH (n:Probe) RETURN n.id AS id, n.value AS value",
        )
        if persisted_rows != [["probe-1", "persisted"]]:
            raise AssertionError(f"data did not survive restart: {persisted_rows}")

        extensions: dict[str, str] = {}
        for extension in ("vector", "fts"):
            try:
                _read_all(reopened_connection, f"LOAD EXTENSION {extension}")
                extensions[extension] = "loaded"
            except RuntimeError as error:
                extensions[extension] = f"unavailable: {error}"

        reopened_connection.close()
        reopened.close()
        _run_async_probe(database_path, driver)

        report = {
            "status": "ok",
            "module": module_name,
            "module_version": getattr(driver, "__version__", "unknown"),
            "database_factory": database_factory.__name__,
            "database_path": str(database_path),
            "created": database_path.exists(),
            "reopened": True,
            "transaction_rollback": True,
            "single_writer_lock": second_open_blocked,
            "async_api": True,
            "extensions": extensions,
            "python_version": __import__("sys").version,
        }
        print(json.dumps(report, ensure_ascii=False, indent=2))
    finally:
        if not args.keep:
            shutil.rmtree(workdir, ignore_errors=True)


if __name__ == "__main__":
    main()

