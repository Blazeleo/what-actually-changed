"""Phase 5: confirms the three tools are actually registered and callable
through the real MCP call path (not just as plain Python functions) -
registration alone doesn't prove the server wiring is correct."""

from __future__ import annotations

import asyncio

from pathlib import Path

APP_ROOT = Path(__file__).resolve().parents[1]

from index_copilot.mcp_servers.server import mcp


def _run(coro):
    return asyncio.run(coro)


def test_all_three_tools_are_registered():
    tools = _run(mcp.list_tools())
    names = {t.name for t in tools}
    assert names == {"fetch_document", "lookup_index_register", "search_internal_policies"}


def test_lookup_index_register_returns_real_content():
    result = _run(mcp.call_tool("lookup_index_register", {}))
    text = result[0][0].text
    assert "Fenwick Street" in text


def test_fetch_document_reads_a_local_file():
    result = _run(mcp.call_tool("fetch_document", {"source": str(APP_ROOT / "corpus/internal_ops/index_register.md")}))
    text = result[0][0].text
    assert "Index Register" in text


def test_fetch_document_raises_on_missing_file():
    import pytest

    with pytest.raises(Exception):  # noqa: B017 - MCP wraps the underlying FileNotFoundError, exact type not load-bearing here
        _run(mcp.call_tool("fetch_document", {"source": "corpus/does_not_exist.pdf"}))


def test_search_internal_policies_returns_structured_matches(monkeypatch):
    import index_copilot.mcp_servers.server as server_mod
    from index_copilot.tools.vector_store import RetrievedChunk

    monkeypatch.setattr(
        server_mod,
        "_retrieve",
        lambda query, k=3: [
            RetrievedChunk(document="SOP-001", locator="2.1 Free float", text="...", distance=0.1, kind="sop")
        ],
    )

    result = _run(mcp.call_tool("search_internal_policies", {"query": "free float"}))
    structured = result[1]
    assert structured["result"] == [
        {"document": "SOP-001", "locator": "2.1 Free float", "text": "...", "distance": 0.1, "kind": "sop"}
    ]
