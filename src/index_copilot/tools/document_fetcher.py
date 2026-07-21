"""Fetches a provider document (local path or http(s) URL) and returns its
extracted text.

BRIEF.md names this - "the watcher's document fetcher" - as one of three
tools to wrap as an MCP server in Phase 5. Kept as a plain function here so
it has exactly one implementation: the graph calls it directly (no reason
to pay IPC overhead for an in-process call), and
mcp_servers/server.py exposes the same function to external MCP clients
(Claude Desktop, etc.) without a second copy of the logic to keep in sync.
"""

from __future__ import annotations

import urllib.request
from io import BytesIO
from pathlib import Path

from pypdf import PdfReader


def _extract_pdf(data: bytes) -> str:
    reader = PdfReader(BytesIO(data))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def fetch_document(source: str) -> str:
    """Fetch a document from a local path or an http(s) URL and return its
    text. PDFs are extracted page by page; anything else is decoded as
    plain text. Raises on a missing local file or a failed HTTP request -
    callers must treat that as a real failure (BRIEF.md's "document fetch
    fails -> say so, don't hallucinate" edge case), not an empty document.
    """
    if source.startswith(("http://", "https://")):
        with urllib.request.urlopen(source) as response:  # noqa: S310 - provider docs only, URLs are user/config-supplied, not attacker-controlled input
            data = response.read()
        if source.lower().endswith(".pdf"):
            return _extract_pdf(data)
        return data.decode("utf-8", errors="replace")

    path = Path(source)
    if not path.exists():
        raise FileNotFoundError(f"Document not found: {source}")
    if path.suffix.lower() == ".pdf":
        return _extract_pdf(path.read_bytes())
    return path.read_text()
