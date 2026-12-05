"""Deliver WeaveMind outbox messages through the local OpenClaw Gateway."""

import asyncio
import contextlib
import json
import os
import shutil
from pathlib import Path
from typing import Any

import httpx
from app.core.config import get_settings


def _openclaw_cli() -> str:
    configured = os.environ.get("OPENCLAW_CLI")
    if configured:
        return configured
    discovered = shutil.which("openclaw")
    if discovered:
        return discovered
    return str(Path.home() / ".npm-global" / "bin" / "openclaw")


def _message_text(payload: dict[str, Any]) -> str:
    return "\n".join(
        value
        for value in (
            str(payload.get("text") or "").strip(),
            str(payload.get("download_url") or "").strip(),
            str(payload.get("pdf_download_url") or "").strip(),
        )
        if value
    )


async def _send_qq_message(
    *,
    recipient: str,
    text: str,
    idempotency_key: str,
) -> None:
    params = {
        "channel": "qqbot",
        "to": f"qqbot:c2c:{recipient}",
        "message": text,
        "idempotencyKey": idempotency_key,
    }
    process = await asyncio.create_subprocess_exec(
        _openclaw_cli(),
        "gateway",
        "call",
        "send",
        "--params",
        json.dumps(params, ensure_ascii=False),
        "--json",
        "--timeout",
        "20000",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=25)
    except TimeoutError:
        process.kill()
        await process.wait()
        raise RuntimeError("OpenClaw QQ send timed out") from None
    if process.returncode != 0:
        detail = (stderr or stdout).decode("utf-8", errors="replace").strip()
        raise RuntimeError(detail[-2000:] or "OpenClaw QQ send failed")
    try:
        result = json.loads(stdout.decode("utf-8"))
    except json.JSONDecodeError as error:
        raise RuntimeError("OpenClaw QQ send returned invalid JSON") from error
    if result.get("ok") is False:
        raise RuntimeError(str(result.get("error") or "OpenClaw QQ send failed"))


async def deliver_once(client: httpx.AsyncClient, *, worker_id: str) -> int:
    settings = get_settings()
    response = await client.get(
        f"{settings.worker_api_base_url}/internal/v1/outbox/claim",
        params={"worker_id": worker_id, "limit": 20},
    )
    response.raise_for_status()
    messages = response.json()
    for message in messages:
        text = _message_text(message.get("payload") or {})
        if not text:
            await client.post(
                f"{settings.worker_api_base_url}/internal/v1/outbox/{message['id']}/ack",
                json={"success": True},
            )
            continue
        try:
            await _send_qq_message(
                recipient=str(message["recipient"]),
                text=text,
                idempotency_key=f"weavemind:{message['id']}",
            )
        except Exception as error:
            await client.post(
                f"{settings.worker_api_base_url}/internal/v1/outbox/{message['id']}/ack",
                json={"success": False, "error": str(error)},
            )
        else:
            await client.post(
                f"{settings.worker_api_base_url}/internal/v1/outbox/{message['id']}/ack",
                json={"success": True},
            )
    return len(messages)


async def main() -> None:
    settings = get_settings()
    poll_seconds = float(os.environ.get("QQ_OUTBOX_POLL_SECONDS", "5"))
    worker_id = os.environ.get("QQ_OUTBOX_WORKER_ID", "weavemind-qq-outbox")
    headers = {"X-Internal-Token": settings.internal_api_token}
    async with httpx.AsyncClient(timeout=30, headers=headers) as client:
        while True:
            try:
                delivered = await deliver_once(client, worker_id=worker_id)
            except (httpx.HTTPError, OSError, RuntimeError) as error:
                print(f"QQ outbox worker: {error}", flush=True)
                delivered = 0
            await asyncio.sleep(0.5 if delivered else poll_seconds)


if __name__ == "__main__":
    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(main())
