from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.sql.models import ModelInvocation


async def record_model_invocations(
    db: AsyncSession,
    *,
    user_id: str | None,
    task_id: str | None,
    purpose: str,
    privacy_level: str,
    output: dict[str, Any],
    prompt_version: str = "prompt-v2",
) -> list[ModelInvocation]:
    ensemble = output.get("_ensemble", {})
    votes = ensemble.get("votes", []) if isinstance(ensemble, dict) else []
    if not isinstance(votes, list) or not votes:
        provider_meta = output.get("_provider_meta", {})
        votes = [
            {
                "provider": provider_meta.get("provider", "unknown"),
                "model": provider_meta.get("model", "unknown"),
                "error": None,
                "latency_ms": provider_meta.get("latency_ms", 0),
                "input_tokens": provider_meta.get("input_tokens", 0),
                "output_tokens": provider_meta.get("output_tokens", 0),
                "cost": provider_meta.get("cost", 0.0),
                "fallback": provider_meta.get("fallback", True),
            }
        ]
    records = []
    for vote in votes:
        if not isinstance(vote, dict):
            continue
        error = vote.get("error")
        record = ModelInvocation(
            user_id=user_id,
            task_id=task_id,
            purpose=purpose,
            provider=str(vote.get("provider") or "unknown"),
            model=str(vote.get("model") or "unknown"),
            prompt_version=prompt_version,
            privacy_level=privacy_level,
            status="failed" if error else "succeeded",
            latency_ms=int(vote.get("latency_ms", 0) or 0),
            input_tokens=int(vote.get("input_tokens", 0) or 0),
            output_tokens=int(vote.get("output_tokens", 0) or 0),
            cost=float(vote.get("cost", 0.0) or 0.0),
            fallback=bool(vote.get("fallback", False)),
            error=str(error)[:1000] if error else None,
        )
        db.add(record)
        records.append(record)
    await db.flush()
    return records
