import asyncio
from pathlib import Path
from typing import Any

import ladybug

from app.repositories.ladybug.schema import SCHEMA_STATEMENTS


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
