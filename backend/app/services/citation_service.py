import hashlib
import ipaddress
import socket
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import urlparse

import httpx


@dataclass(frozen=True)
class VerifiedCitation:
    url: str
    title: str
    status_code: int
    content_hash: str


class _TitleParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.in_title = False
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag.casefold() == "title":
            self.in_title = True

    def handle_endtag(self, tag: str) -> None:
        if tag.casefold() == "title":
            self.in_title = False

    def handle_data(self, data: str) -> None:
        if self.in_title and data.strip():
            self.parts.append(data.strip())


async def verify_external_citations(
    citations: list[str | dict],
) -> list[VerifiedCitation]:
    verified = []
    seen = set()
    for citation in citations:
        url = str(citation.get("url", "")) if isinstance(citation, dict) else str(citation)
        if not url.startswith(("http://", "https://")) or url in seen:
            continue
        seen.add(url)
        if not _public_hostname(url):
            continue
        try:
            async with httpx.AsyncClient(
                timeout=15,
                follow_redirects=True,
                max_redirects=3,
            ) as client:
                response = await client.get(
                    url,
                    headers={"User-Agent": "WeaveMind-CitationVerifier/1.0"},
                )
                response.raise_for_status()
        except (httpx.HTTPError, ValueError):
            continue
        content_type = response.headers.get("content-type", "")
        if "text/html" not in content_type and "text/plain" not in content_type:
            continue
        parser = _TitleParser()
        parser.feed(response.text[:500_000])
        title = " ".join(parser.parts).strip() or str(
            (citation.get("title", "") if isinstance(citation, dict) else "")
            or urlparse(url).netloc
        )
        verified.append(
            VerifiedCitation(
                url=url,
                title=title[:500],
                status_code=response.status_code,
                content_hash=hashlib.sha256(response.content).hexdigest(),
            )
        )
    return verified


def _public_hostname(url: str) -> bool:
    hostname = urlparse(url).hostname
    if not hostname or hostname.casefold() in {"localhost", "localhost.localdomain"}:
        return False
    try:
        addresses = {
            item[4][0] for item in socket.getaddrinfo(hostname, None)
        }
    except socket.gaierror:
        return False
    for address in addresses:
        try:
            ip = ipaddress.ip_address(address)
        except ValueError:
            return False
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_reserved
            or ip.is_multicast
        ):
            return False
    return True
