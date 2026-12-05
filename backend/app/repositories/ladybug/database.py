import asyncio
import hashlib
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import ladybug

from app.repositories.ladybug.schema import GRAPH_MIGRATIONS, SCHEMA_STATEMENTS


class GraphStore:
    """Single-process graph owner.

    Reads use LadybugDB's async connection. Every write is serialized through
    ``write`` so transaction boundaries cannot interleave.
    """

    def __init__(self, database_path: Path) -> None:
        database_path.parent.mkdir(parents=True, exist_ok=True)
        self.database_path = database_path
        self.database = ladybug.Database(str(database_path))
        self.connection = ladybug.AsyncConnection(self.database)
        self._write_lock = asyncio.Lock()

    async def initialize(self) -> None:
        async with self._write_lock:
            for statement in SCHEMA_STATEMENTS:
                result = await self.connection.execute(statement)
                if not isinstance(result, list):
                    result.close()
            await self._apply_migrations()

    async def _apply_migrations(self) -> None:
        applied_rows = await self.read(
            "MATCH (m:SchemaMigration) RETURN m.version"
        )
        applied = {int(row[0]) for row in applied_rows}
        for migration in GRAPH_MIGRATIONS:
            if migration.version in applied:
                continue
            statements: list[str] = []
            column_cache: dict[str, set[str]] = {}
            for statement in migration.statements:
                table, column = _alter_target(statement)
                if table not in column_cache:
                    rows = await self.read(
                        f"CALL table_info('{table}') RETURN *"
                    )
                    column_cache[table] = {str(row[1]) for row in rows}
                if column in column_cache[table]:
                    continue
                statements.append(statement)
                column_cache[table].add(column)
            for statement in statements:
                result = await self.connection.execute(statement)
                if not isinstance(result, list):
                    result.close()
            checksum = hashlib.sha256(
                "\n".join(migration.statements).encode("utf-8")
            ).hexdigest()
            result = await self.connection.execute(
                """CREATE (:SchemaMigration {
                    version: $version,
                    name: $name,
                    checksum: $checksum,
                    applied_at: CAST($applied_at AS TIMESTAMP)
                })""",
                {
                    "version": migration.version,
                    "name": migration.name,
                    "checksum": checksum,
                    "applied_at": datetime.now(UTC).isoformat(),
                },
            )
            if not isinstance(result, list):
                result.close()

    async def read(
        self,
        query: str,
        parameters: dict[str, Any] | None = None,
    ) -> list[list[Any]]:
        result = await self.connection.execute(query, parameters)
        if isinstance(result, list):
            return [list(row) for item in result for row in item.get_all()]
        try:
            return result.get_all()
        finally:
            result.close()

    async def write(
        self,
        statements: list[tuple[str, dict[str, Any] | None]],
    ) -> list[list[list[Any]]]:
        async with self._write_lock:
            connection = self.connection.acquire_connection()
            try:
                results: list[list[list[Any]]] = []
                connection.execute("BEGIN TRANSACTION").close()
                for query, parameters in statements:
                    result = connection.execute(query, parameters)
                    if isinstance(result, list):
                        rows = [row for item in result for row in item.get_all()]
                    else:
                        try:
                            rows = result.get_all()
                        finally:
                            result.close()
                    results.append(rows)
                connection.execute("COMMIT").close()
            except Exception:
                try:
                    connection.execute("ROLLBACK").close()
                finally:
                    raise
            finally:
                self.connection.release_connection(connection)
            return results

    def close(self) -> None:
        self.connection.close()
        self.database.close()


def _alter_target(statement: str) -> tuple[str, str]:
    tokens = statement.split()
    if len(tokens) < 6 or tokens[:3] != ["ALTER", "TABLE", tokens[2]]:
        raise ValueError(f"unsupported graph migration statement: {statement}")
    return tokens[2], tokens[4]
