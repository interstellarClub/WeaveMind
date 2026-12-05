import asyncio
import base64
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Protocol

import httpx

from app.core.config import Settings
from app.domain.privacy import PrivacyLevel


class SpeechProvider(Protocol):
    async def transcribe(self, content: bytes, filename: str) -> str: ...


class VisionProvider(Protocol):
    async def describe(self, content: bytes, filename: str) -> str: ...


class OpenAIMultimodalProvider:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def transcribe(self, content: bytes, filename: str) -> str:
        if not self._configured(self.settings.ai_transcription_model):
            return ""
        headers = self._headers()
        data = {"model": self.settings.ai_transcription_model or ""}
        files = {"file": (filename, content, "application/octet-stream")}
        async with httpx.AsyncClient(timeout=120) as client:
            response = await client.post(
                f"{self._base_url()}/audio/transcriptions",
                headers=headers,
                data=data,
                files=files,
            )
            response.raise_for_status()
            payload = response.json()
        return str(payload.get("text", "")).strip()

    async def describe(self, content: bytes, filename: str) -> str:
        if not self._configured(self.settings.ai_vision_model):
            return ""
        encoded = base64.b64encode(content).decode("ascii")
        mime_type = _mime_from_name(filename)
        response = await self._chat(
            model=self.settings.ai_vision_model or "",
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Extract factual text and concepts from the media. "
                        "Do not invent details. Respond in the media's language."
                    ),
                },
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": (
                                "Transcribe visible text, describe the content, "
                                "and list key entities."
                            ),
                        },
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:{mime_type};base64,{encoded}"},
                        },
                    ],
                },
            ],
        )
        return response

    async def _chat(self, *, model: str, messages: list[dict]) -> str:
        async with httpx.AsyncClient(timeout=120) as client:
            response = await client.post(
                f"{self._base_url()}/chat/completions",
                headers={**self._headers(), "Content-Type": "application/json"},
                json={"model": model, "messages": messages},
            )
            response.raise_for_status()
            payload = response.json()
        return str(payload["choices"][0]["message"]["content"]).strip()

    def _configured(self, model: str | None) -> bool:
        return bool(self.settings.ai_base_url and model and self.settings.ai_api_key)

    def _base_url(self) -> str:
        return (self.settings.ai_base_url or "").rstrip("/")

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.settings.ai_api_key}"}


class MultimodalService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.provider = OpenAIMultimodalProvider(settings)

    async def extract_text(
        self,
        content: bytes,
        *,
        mime_type: str,
        filename: str,
        privacy_level: PrivacyLevel,
    ) -> str:
        normalized = mime_type.casefold()
        if privacy_level == PrivacyLevel.L3:
            return ""
        if normalized.startswith("audio/"):
            return await self.provider.transcribe(content, filename)
        if normalized.startswith("image/"):
            return await self.provider.describe(content, filename)
        if normalized.startswith("video/"):
            frames = await extract_video_frames(
                content,
                filename=filename,
                ffmpeg_path=self.settings.ffmpeg_path,
            )
            descriptions = []
            for index, frame in enumerate(frames):
                text = await self.provider.describe(
                    frame,
                    f"{Path(filename).stem}-frame-{index + 1}.jpg",
                )
                if text:
                    descriptions.append(text)
            return "\n\n".join(descriptions)
        return ""


async def extract_video_frames(
    content: bytes,
    *,
    filename: str,
    ffmpeg_path: str | None = None,
) -> list[bytes]:
    executable = ffmpeg_path or shutil.which("ffmpeg")
    if not executable:
        return []

    def run() -> list[bytes]:
        with tempfile.TemporaryDirectory(prefix="weavemind-video-") as temp_dir:
            root = Path(temp_dir)
            suffix = Path(filename).suffix or ".mp4"
            source = root / f"input{suffix}"
            source.write_bytes(content)
            output_pattern = root / "frame-%02d.jpg"
            command = [
                executable,
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                str(source),
                "-vf",
                "fps=1/5",
                "-frames:v",
                "3",
                str(output_pattern),
            ]
            try:
                subprocess.run(
                    command,
                    check=True,
                    timeout=30,
                    capture_output=True,
                )
            except (OSError, subprocess.SubprocessError):
                return []
            return [path.read_bytes() for path in sorted(root.glob("frame-*.jpg"))]

    return await asyncio.to_thread(run)


def _mime_from_name(filename: str) -> str:
    suffix = Path(filename).suffix.casefold()
    return {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".gif": "image/gif",
        ".webp": "image/webp",
    }.get(suffix, "image/jpeg")
