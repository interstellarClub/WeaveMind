from typing import Any, Protocol

import httpx

from app.schemas.graph import NodeResponse, RelationResponse, SubgraphResponse


class GraphCommandClient(Protocol):
    async def context(self, user_id: str, node_id: str) -> SubgraphResponse: ...

    async def create_node(self, user_id: str, payload: dict[str, Any]) -> NodeResponse: ...

    async def create_relation(self, user_id: str, payload: dict[str, Any]) -> RelationResponse: ...

    async def ingest_source(self, user_id: str, source_id: str) -> None: ...


class InternalAPIClient:
    def __init__(self, base_url: str, token: str) -> None:
        self.client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            headers={"X-Internal-Token": token},
            timeout=30,
        )

    async def context(self, user_id: str, node_id: str) -> SubgraphResponse:
        response = await self.client.get(
            "/internal/v1/graph/context",
            params={"user_id": user_id, "node_id": node_id, "depth": 1},
        )
        response.raise_for_status()
        return SubgraphResponse.model_validate(response.json())

    async def create_node(self, user_id: str, payload: dict[str, Any]) -> NodeResponse:
        response = await self.client.post(
            "/internal/v1/graph/commands",
            json={"user_id": user_id, "command": "create_node", "payload": payload},
        )
        response.raise_for_status()
        return NodeResponse.model_validate(response.json())

    async def create_relation(self, user_id: str, payload: dict[str, Any]) -> RelationResponse:
        response = await self.client.post(
            "/internal/v1/graph/commands",
            json={
                "user_id": user_id,
                "command": "create_relation",
                "payload": payload,
            },
        )
        response.raise_for_status()
        return RelationResponse.model_validate(response.json())

    async def ingest_source(self, user_id: str, source_id: str) -> None:
        response = await self.client.post(
            "/internal/v1/sources/process",
            params={"user_id": user_id, "source_id": source_id},
        )
        response.raise_for_status()

    async def close(self) -> None:
        await self.client.aclose()
