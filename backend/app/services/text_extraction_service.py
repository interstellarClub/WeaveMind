import io
import re
import zipfile
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree

MAX_EXTRACTED_TEXT = 200_000
TEXT_SUFFIXES = {".txt", ".md", ".markdown", ".csv", ".json", ".log"}
HTML_SUFFIXES = {".html", ".htm"}


@dataclass(frozen=True)
class TextExtraction:
    text: str
    method: str | None


class _TextOnlyParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        if data.strip():
            self.parts.append(data.strip())


def _clean_text(text: str) -> str:
    normalized = text.replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n")
    normalized = re.sub(r"[ \t]+", " ", normalized)
    normalized = re.sub(r"\n{3,}", "\n\n", normalized)
    return normalized.strip()[:MAX_EXTRACTED_TEXT]


def extract_text(content: bytes, *, mime_type: str, filename: str) -> TextExtraction:
    normalized_mime = mime_type.casefold()
    suffix = Path(filename).suffix.casefold()
    if (
        normalized_mime.startswith("text/")
        or normalized_mime in {"application/json", "application/csv"}
        or suffix in TEXT_SUFFIXES
    ):
        return TextExtraction(
            text=_clean_text(content.decode("utf-8", errors="replace")),
            method="plain_text",
        )
    if normalized_mime == "text/html" or suffix in HTML_SUFFIXES:
        parser = _TextOnlyParser()
        parser.feed(content.decode("utf-8", errors="replace"))
        return TextExtraction(text=_clean_text("\n".join(parser.parts)), method="html")
    if (
        suffix == ".docx"
        or normalized_mime
        == "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    ):
        return TextExtraction(text=_extract_docx(content), method="docx")
    if normalized_mime == "application/pdf" or suffix == ".pdf":
        return TextExtraction(text=_extract_pdf(content), method="pdf")
    return TextExtraction(text="", method=None)


def _extract_docx(content: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            document = archive.read("word/document.xml")
        root = ElementTree.fromstring(document)
    except (KeyError, ElementTree.ParseError, zipfile.BadZipFile):
        return ""
    namespace = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    paragraphs = []
    for paragraph in root.iter(f"{namespace}p"):
        text = "".join(node.text or "" for node in paragraph.iter(f"{namespace}t"))
        if text.strip():
            paragraphs.append(text)
    return _clean_text("\n".join(paragraphs))


def _extract_pdf(content: bytes) -> str:
    try:
        from pypdf import PdfReader
    except ImportError:
        return ""
    try:
        reader = PdfReader(io.BytesIO(content))
        return _clean_text("\n".join(page.extract_text() or "" for page in reader.pages))
    except Exception:
        return ""
