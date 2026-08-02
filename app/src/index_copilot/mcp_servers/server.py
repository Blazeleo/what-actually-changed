"""MCP server wrapping the three tools docs/design/brief.md names for Phase 5: the
watcher's document fetcher, the applicability screen's index register
lookup, and the impact mapper's policy search.

Each tool here is a thin pass-through to its real implementation in
tools/ - the graph nodes call those same functions directly and in-process
(no reason to add IPC/protocol overhead to a call the graph makes on every
run). This server exposes the identical functions to any other MCP client
(Claude Desktop, a different agent framework, a one-off script) without a
second copy of the logic: the justification docs/design/brief.md gives for wrapping
tools as MCP servers at all - one implementation, usable from more than
one agent - only holds if there really is exactly one implementation.

Run standalone: `python -m index_copilot.mcp_servers.server`
Or point an MCP client's config at this module - see mcp_servers/README.md.
"""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from index_copilot.tools.document_fetcher import fetch_document as _fetch_document
from index_copilot.tools.index_register import load_index_register as _load_index_register
from index_copilot.tools.vector_store import retrieve as _retrieve

mcp = FastMCP(
    "index-copilot",
    instructions=(
        "Tools for the index methodology change copilot: fetch a provider "
        "document, look up the tracked-fund index register, and search the "
        "internal SOP corpus for policy sections relevant to a change. "
        "Provider-agnostic and demo-only - built on public FTSE Russell "
        "documents, not affiliated with or using non-public information "
        "from any index provider."
    ),
)


@mcp.tool()
def fetch_document(source: str) -> str:
    """Fetch a provider document and return its extracted text.

    `source` is a local file path or an http(s) URL; PDFs are extracted
    page by page, anything else is returned as plain text. Raises if the
    local file doesn't exist or the URL request fails - a fetch failure
    must be surfaced, never silently treated as an empty document.
    """
    return _fetch_document(source)


@mcp.tool()
def lookup_index_register() -> str:
    """Return the fictional firm's index register: which funds it runs,
    which FTSE index each one tracks, and notes on how a provider
    document's stated scope maps to those funds. This is the source of
    truth the applicability screen checks a document's scope against."""
    return _load_index_register()


@mcp.tool()
def search_internal_policies(query: str, top_k: int = 3) -> list[dict]:
    """Search the internal SOP corpus and the FTSE methodology glossary for
    sections relevant to `query` (typically a description of what changed
    in a provider document). Returns up to `top_k` matches, each with the
    source document name, section locator, matched text, retrieval
    distance (lower is more relevant - there's no fixed relevance cutoff
    yet, see 5-evaluation-report.md's Limitations), and `kind`
    ("sop" or "glossary") - a glossary hit explains a term, it is not
    evidence an internal SOP covers the change, so callers must not treat
    the two as interchangeable. Indexes both corpora lazily on first call,
    so the first call after an edit is slower than subsequent ones."""
    results = _retrieve(query, k=top_k)
    return [
        {"document": r.document, "locator": r.locator, "text": r.text, "distance": r.distance, "kind": r.kind}
        for r in results
    ]


if __name__ == "__main__":
    mcp.run()
