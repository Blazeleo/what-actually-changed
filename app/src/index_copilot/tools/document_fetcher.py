"""Fetches a provider document (local path or http(s) URL) and returns its
extracted text.

docs/design/brief.md names this - "the watcher's document fetcher" - as one of three
tools to wrap as an MCP server in Phase 5. Kept as a plain function here so
it has exactly one implementation: the graph calls it directly (no reason
to pay IPC overhead for an in-process call), and
mcp_servers/server.py exposes the same function to external MCP clients
(Claude Desktop, etc.) without a second copy of the logic to keep in sync.

Three input shapes are handled: PDFs (pypdf, page by page), HTML (tags
stripped to readable text - the real FTSE press releases are published as
HTML, and handing 80k characters of raw markup to the LLM was producing a
vacuous memo because the actual content was buried in navigation and
scripts), and everything else as plain text.
"""

from __future__ import annotations

import re
import urllib.request
from html.parser import HTMLParser
from io import BytesIO
from pathlib import Path

from pypdf import PdfReader


def _extract_pdf(data: bytes) -> str:
    reader = PdfReader(BytesIO(data))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


# Tags whose contents are never document text - dropped wholesale so their
# bodies (script source, CSS, SVG paths) never reach the word stream.
_NON_CONTENT_TAGS = {"script", "style", "head", "noscript", "svg", "template"}
# Block-level tags: a boundary here is a real line/paragraph break, not just
# a place two inline words happen to sit next to each other.
_BLOCK_TAGS = {
    "p", "div", "br", "li", "tr", "section", "article", "header", "footer",
    "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "table", "blockquote",
}


class _HTMLTextExtractor(HTMLParser):
    """Strip HTML to readable text. Deliberately conservative: it drops only
    tags whose *contents* are definitely not prose (script/style/svg/...),
    and keeps everything else, so it can never silently discard the one
    paragraph that was the actual notice. Boilerplate (nav, footer) is left
    in rather than guessed at - noisy but never lossy, and the downstream
    LLM handles the noise far better than it handled raw markup."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip_depth = 0
        self._parts: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag in _NON_CONTENT_TAGS:
            self._skip_depth += 1
        elif tag in _BLOCK_TAGS:
            self._parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in _NON_CONTENT_TAGS and self._skip_depth:
            self._skip_depth -= 1
        elif tag in _BLOCK_TAGS:
            self._parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip_depth == 0 and data.strip():
            self._parts.append(data.strip())

    def text(self) -> str:
        raw = " ".join(self._parts)
        raw = re.sub(r"[ \t\xa0]+", " ", raw)
        raw = re.sub(r"\n[ \t]*", "\n", raw)
        raw = re.sub(r"\n{3,}", "\n\n", raw)
        return raw.strip()


def _extract_html(data: bytes) -> str:
    parser = _HTMLTextExtractor()
    parser.feed(data.decode("utf-8", errors="replace"))
    parser.close()
    return parser.text()


def _extract(data: bytes, source: str) -> str:
    lower = source.lower()
    if lower.endswith(".pdf"):
        return _extract_pdf(data)
    if lower.endswith((".html", ".htm")):
        return _extract_html(data)
    return data.decode("utf-8", errors="replace")


def fetch_document(source: str) -> str:
    """Fetch a document from a local path or an http(s) URL and return its
    text. PDFs are extracted page by page; HTML is stripped to readable
    text; anything else is decoded as plain text. Raises on a missing local
    file or a failed HTTP request - callers must treat that as a real
    failure (docs/design/brief.md's "document fetch fails -> say so, don't hallucinate"
    edge case), not an empty document.
    """
    if source.startswith(("http://", "https://")):
        with urllib.request.urlopen(source) as response:  # noqa: S310 - provider docs only, URLs are user/config-supplied, not attacker-controlled input
            data = response.read()
        return _extract(data, source)

    path = Path(source)
    if not path.exists():
        raise FileNotFoundError(f"Document not found: {source}")
    return _extract(path.read_bytes(), source)
