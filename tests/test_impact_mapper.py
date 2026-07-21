"""Tests for the Phase 4 impact_mapper node. Mocks
index_copilot.tools.vector_store.retrieve so no embedding calls or Chroma
disk I/O happen in the suite - same no-network-in-unit-tests principle as
test_llm_nodes.py.
"""

from __future__ import annotations

import index_copilot.nodes.impact_mapper as impact_mod
from index_copilot.llm.client import LLMError
from index_copilot.tools.vector_store import RetrievedChunk


def _applicable_state(**overrides):
    state = {
        "document_text": "irrelevant",
        "applicability_result": {
            "applies": True,
            "confidence": "high",
            "reasoning": "matches free float screen",
            "matched_funds": ["Fenwick FTSE 100 UCITS ETF"],
            "error": None,
        },
        "diff_result": {"changed": True, "summary": "1 block", "citations": []},
    }
    state.update(overrides)
    return state


def test_not_applicable_short_circuits_without_calling_retrieve(monkeypatch):
    called = False

    def _retrieve(*args, **kwargs):
        nonlocal called
        called = True
        return []

    monkeypatch.setattr(impact_mod, "is_configured", lambda: True)
    monkeypatch.setattr(impact_mod, "retrieve", _retrieve)

    state = {"applicability_result": {"applies": False, "confidence": "low", "reasoning": "", "matched_funds": [], "error": None}}
    result = impact_mod.impact_mapper(state)["impact_result"]

    assert result == {"affected_sops": [], "gap_found": False, "glossary_context": [], "error": None}
    assert called is False


def test_no_key_falls_back_to_gap(monkeypatch):
    monkeypatch.setattr(impact_mod, "is_configured", lambda: False)
    result = impact_mod.impact_mapper(_applicable_state())["impact_result"]
    assert result["gap_found"] is True
    assert result["affected_sops"] == []
    assert result["error"] is None


def test_retrieval_hit_populates_citations(monkeypatch):
    monkeypatch.setattr(impact_mod, "is_configured", lambda: True)
    monkeypatch.setattr(
        impact_mod,
        "retrieve",
        lambda query, k=3, glossary_k=0: [
            RetrievedChunk(
                document="SOP-001", locator="2.1 Free float", text="minimum free float text", distance=0.1, kind="sop"
            )
        ],
    )

    result = impact_mod.impact_mapper(_applicable_state())["impact_result"]

    assert result["gap_found"] is False
    assert result["error"] is None
    assert result["affected_sops"] == [
        {"document": "SOP-001", "locator": "2.1 Free float", "quote": "minimum free float text"}
    ]
    assert result["glossary_context"] == []


def test_glossary_only_hit_is_not_counted_as_sop_coverage(monkeypatch):
    """impact_mapper always calls retrieve(..., glossary_k=0), so this
    shouldn't happen in real operation - but the kind filter is kept as a
    defensive belt-and-suspenders check anyway: a glossary definition must
    never be counted as SOP coverage, even if a future bug ever let one
    through. See the module docstring for why glossary-assisted automated
    gap-detection was tried and reverted (it regressed the flagship
    free-float case) - the glossary itself is still real, cited content,
    just not safe to use for this specific decision."""
    monkeypatch.setattr(impact_mod, "is_configured", lambda: True)
    monkeypatch.setattr(
        impact_mod,
        "retrieve",
        lambda query, k=3, glossary_k=0: [
            RetrievedChunk(
                document="FTSE UK Index Series — methodology glossary",
                locator="Fast entry",
                text="A mechanism letting a large new listing join the FTSE 100 or FTSE 250 immediately.",
                distance=0.2,
                kind="glossary",
            )
        ],
    )

    result = impact_mod.impact_mapper(_applicable_state())["impact_result"]

    assert result["gap_found"] is True
    assert result["affected_sops"] == []


def test_retrieval_failure_is_not_reported_as_a_gap(monkeypatch):
    monkeypatch.setattr(impact_mod, "is_configured", lambda: True)

    def _raise(query, k=3, glossary_k=0):
        raise LLMError("simulated embedding outage")

    monkeypatch.setattr(impact_mod, "retrieve", _raise)

    result = impact_mod.impact_mapper(_applicable_state())["impact_result"]

    assert result["gap_found"] is False
    assert result["error"] == "simulated embedding outage"
    assert result["affected_sops"] == []
