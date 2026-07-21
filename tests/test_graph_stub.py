"""Smoke test for the graph's deterministic-stub path: runs end to end
through the interrupt with both analyst decisions. Deliberately forces the
no-LLM fallback (see tests/test_llm_nodes.py for the mocked-LLM path) so
this stays fast, free, and independent of whether OPENAI_API_KEY happens to
be set in the environment it runs in - a stray real key must never turn a
unit test into a live network call. Not an eval - eval/test_set/ covers
correctness against labeled cases once real logic lands in later phases.
"""

from uuid import uuid4

from langgraph.types import Command

import index_copilot.graph.build as build_mod
import index_copilot.nodes.applicability_screen as applicability_mod
import index_copilot.nodes.impact_mapper as impact_mod
import index_copilot.nodes.memo_drafter as memo_mod
from index_copilot.graph.build import build_graph


def _run(document_text: str, decision: str, monkeypatch) -> dict:
    monkeypatch.setattr(applicability_mod, "is_configured", lambda: False)
    monkeypatch.setattr(impact_mod, "is_configured", lambda: False)
    monkeypatch.setattr(memo_mod, "is_configured", lambda: False)
    # Don't let a unit test write to the real feedback log on disk.
    monkeypatch.setattr(build_mod, "record_decision", lambda **kwargs: None)
    graph = build_graph()
    config = {"configurable": {"thread_id": str(uuid4())}}
    result = graph.invoke({"document_text": document_text}, config)
    assert "__interrupt__" in result
    return graph.invoke(Command(resume=decision), config)


def test_applicable_document_reaches_signoff(monkeypatch):
    result = _run("This notice concerns the FTSE 100 index.", "approved", monkeypatch)
    assert result["analyst_decision"] == "approved"
    assert result["applicability_result"]["applies"] is True
    assert result["memo"]["requires_signoff"] is True


def test_inapplicable_document_says_so(monkeypatch):
    result = _run("This notice concerns the Nikkei 225 index.", "rejected", monkeypatch)
    assert result["analyst_decision"] == "rejected"
    assert result["applicability_result"]["applies"] is False
    assert "does not apply" in result["memo"]["summary"]


def test_empty_document_is_handled_not_hallucinated(monkeypatch):
    result = _run("", "rejected", monkeypatch)
    assert result["diff_result"]["summary"].startswith("No document text")
