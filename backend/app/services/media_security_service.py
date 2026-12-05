from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class MediaValidation:
    detected_mime: str
    declared_mime: str
    safe: bool
    quarantined: bool
    reason: str | None


_MIME_SIGNATURES: tuple[tuple[str, tuple[bytes, ...]], ...] = (
    ("application/pdf", (b"%PDF-",)),
    ("image/png", (b"\x89PNG\r\n\x1a\n",)),
    ("image/jpeg", (b"\xff\xd8\xff",)),
    ("image/gif", (b"GIF87a", b"GIF89a")),
    ("image/webp", (b"RIFF",)),
    ("video/mp4", (b"\x00\x00\x00",)),
    ("video/quicktime", (b"\x00\x00\x00", b"ftyp", b"moov")),
    ("audio/mpeg", (b"ID3", b"\xff\xfb", b"\xff\xf3")),
    ("audio/wav", (b"RIFF",)),
    ("audio/ogg", (b"OggS",)),
    ("application/zip", (b"PK\x03\x04",)),
)

_EXECUTABLE_SUFFIXES = {
    ".app",
    ".bat",
    ".cmd",
    ".com",
    ".dll",
    ".dmg",
    ".exe",
    ".jar",
    ".msi",
    ".pkg",
    ".ps1",
    ".scr",
    ".sh",
    ".so",
}


def validate_media(
    content: bytes,
    *,
    declared_mime: str,
    filename: str,
) -> MediaValidation:
    declared = (declared_mime or "application/octet-stream").casefold()
    suffix = Path(filename).suffix.casefold()
    if suffix in _EXECUTABLE_SUFFIXES:
        return MediaValidation(
            detected_mime="application/octet-stream",
            declared_mime=declared,
            safe=False,
            quarantined=True,
            reason="executable_file_type",
        )
    detected = detect_mime(content, suffix=suffix)
    if not content:
        return MediaValidation(
            detected_mime=detected,
            declared_mime=declared,
            safe=False,
            quarantined=True,
            reason="empty_file",
        )
    if detected == "application/zip" and suffix == ".docx":
        detected = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    if _is_known_mime(declared) and _is_known_mime(detected) and not _compatible(
        declared,
        detected,
    ):
        return MediaValidation(
            detected_mime=detected,
            declared_mime=declared,
            safe=False,
            quarantined=True,
            reason="mime_signature_mismatch",
        )
    return MediaValidation(
        detected_mime=detected,
        declared_mime=declared,
        safe=True,
        quarantined=False,
        reason=None,
    )


def detect_mime(content: bytes, *, suffix: str = "") -> str:
    head = content[:32]
    if head.startswith(b"%PDF-"):
        return "application/pdf"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if head.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if head.startswith(b"PK\x03\x04"):
        return (
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            if suffix == ".docx"
            else "application/zip"
        )
    if head.startswith(b"ID3") or head.startswith((b"\xff\xfb", b"\xff\xf3")):
        return "audio/mpeg"
    if head.startswith(b"OggS"):
        return "audio/ogg"
    if head.startswith(b"RIFF") and head[8:12] == b"WEBP":
        return "image/webp"
    if head.startswith(b"RIFF") and head[8:12] == b"WAVE":
        return "audio/wav"
    if b"ftyp" in head:
        return "video/quicktime" if b"qt" in head else "video/mp4"
    if b"moov" in head or b"mdat" in head:
        return "video/quicktime" if head.startswith(b"\x00\x00\x00") else "video/mp4"
    if suffix in {".txt", ".md", ".markdown", ".csv", ".json", ".log"}:
        return "text/plain"
    return "application/octet-stream"


def _is_known_mime(value: str) -> bool:
    return value != "application/octet-stream" and value != ""


def _compatible(declared: str, detected: str) -> bool:
    if declared == detected:
        return True
    if declared == "image/jpg" and detected == "image/jpeg":
        return True
    if declared == "audio/mp4" and detected == "video/mp4":
        return True
    if declared == "video/x-m4v" and detected == "video/mp4":
        return True
    return bool(declared.startswith("text/") and detected == "text/plain")
