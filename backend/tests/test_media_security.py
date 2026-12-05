from app.services.media_security_service import detect_mime, validate_media


def test_mime_signature_detection_and_valid_png() -> None:
    content = b"\x89PNG\r\n\x1a\n" + b"payload"

    assert detect_mime(content, suffix=".png") == "image/png"
    result = validate_media(content, declared_mime="image/png", filename="image.png")

    assert result.safe is True
    assert result.quarantined is False
    assert result.reason is None


def test_mime_mismatch_is_quarantined() -> None:
    result = validate_media(
        b"%PDF-1.7\ncontent",
        declared_mime="image/png",
        filename="not-an-image.png",
    )

    assert result.safe is False
    assert result.quarantined is True
    assert result.reason == "mime_signature_mismatch"
    assert result.detected_mime == "application/pdf"


def test_executable_file_is_quarantined() -> None:
    result = validate_media(
        b"MZ executable",
        declared_mime="application/octet-stream",
        filename="payload.exe",
    )

    assert result.quarantined is True
    assert result.reason == "executable_file_type"
