import hashlib
import json
import math
import re
from collections import Counter
from dataclasses import dataclass

import httpx

from app.core.config import Settings
from app.domain.privacy import PrivacyLevel
from app.services.embedding_service import embed_text, tokenize

FINGERPRINT_VERSION = "fp-v1"
LOCAL_EMBEDDING_MODEL = "local-hash-64-v1"


@dataclass(frozen=True)
class NodeFingerprint:
    content_hash: str
    simhash64: int
    embedding: list[float]
    embedding_model: str
    embedding_dimension: int
    fingerprint_version: str = FINGERPRINT_VERSION


def normalize_node_text(*, title: str, content: str, tags: list[str] | None = None) -> str:
    values = [title.strip(), content.strip(), " ".join(sorted(tags or []))]
    normalized = "\n".join(value for value in values if value)
    normalized = re.sub(r"[ \t]+", " ", normalized)
    return re.sub(r"\n{3,}", "\n\n", normalized).strip()


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def simhash64(text: str) -> int:
    counts = Counter(tokenize(text))
    if not counts:
        return 0
    weighted = {token: 1.0 + math.log(count) for token, count in counts.items()}
    vector = [0.0] * 64
    for token, weight in weighted.items():
        digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
        value = int.from_bytes(digest, "big")
        for bit in range(64):
            vector[bit] += weight if value & (1 << bit) else -weight
    unsigned = sum(1 << bit for bit, score in enumerate(vector) if score >= 0)
    return unsigned - (1 << 64) if unsigned >= (1 << 63) else unsigned


def simhash_distance(left: int, right: int) -> int:
    mask = (1 << 64) - 1
    return ((left & mask) ^ (right & mask)).bit_count()


def build_node_fingerprint(
    *,
    title: str,
    content: str,
    tags: list[str] | None = None,
) -> NodeFingerprint:
    normalized = normalize_node_text(title=title, content=content, tags=tags)
    embedding = embed_text(normalized)
    return NodeFingerprint(
        content_hash=content_hash(normalized),
        simhash64=simhash64(normalized),
        embedding=embedding,
        embedding_model=LOCAL_EMBEDDING_MODEL,
        embedding_dimension=len(embedding),
    )


async def build_node_fingerprint_with_provider(
    settings: Settings,
    *,
    title: str,
    content: str,
    tags: list[str] | None = None,
    privacy_level: PrivacyLevel,
) -> NodeFingerprint:
    local = build_node_fingerprint(title=title, content=content, tags=tags)
    base_url = settings.ai_embedding_base_url or settings.ai_base_url
    if (
        settings.ai_provider != "openai_compatible"
        or not base_url
        or not settings.ai_embedding_model
        or privacy_level == PrivacyLevel.L3
    ):
        return local
    normalized = normalize_node_text(title=title, content=content, tags=tags)
    headers = {"Content-Type": "application/json"}
    if settings.ai_api_key:
        headers["Authorization"] = f"Bearer {settings.ai_api_key}"
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(
                f"{base_url.rstrip('/')}/embeddings",
                headers=headers,
                json={"model": settings.ai_embedding_model, "input": normalized},
            )
            response.raise_for_status()
            embedding = response.json()["data"][0]["embedding"]
        if not isinstance(embedding, list) or not embedding:
            return local
        values = [float(value) for value in embedding]
    except (httpx.HTTPError, KeyError, TypeError, ValueError, json.JSONDecodeError):
        return local
    return NodeFingerprint(
        content_hash=local.content_hash,
        simhash64=local.simhash64,
        embedding=values,
        embedding_model=settings.ai_embedding_model,
        embedding_dimension=len(values),
    )
