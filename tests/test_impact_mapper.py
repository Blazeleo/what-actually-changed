"""Tests for the Phase 4 impact_mapper node and its relevance gate.

Mocks index_copilot.tools.vector_store.retrieve so no embedding calls or
Chroma disk I/O happen, AND mocks the gate's call_structured so no live LLM
call happens either - same no-network-in-unit-tests principle as
test_llm_nodes.py. Live end-to-end behavior is exercised by the eval
(scripts/run_eval.py), not this suite.
"""

from __future__ import annotations

import index_copilot.nodes.impact_mapper as impact_mod
from index_copilot.llm.client import LLMError, LLMResult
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


def _sop(document="SOP-001", locator="2.1 Free float", text="minimum free float text", distance=0.1):
    return RetrievedChunk(document=document, locator=locator, text=text, distance=distance, kind="sop")


def _mock_gate(monkeypatch, *verdicts):
    """Make the relevance gate return the given per-candidate verdicts (in
    order). Each verdict is a (verdict, reason) tuple."""
    def _call(**kwargs):
        assessments = [
            {"candidate": i, "verdict": v, "reason": r}
            for i, (v, r) in enumerate(verdicts, 1)
        ]
        return LLMResult(
            data={"assessments": assessments}, variant="relevance_gate_v1", model="gpt-4o-mini", latency_ms=1
        )
    monkeypatch.setattr(impact_mod, "call_structured", _call)


def _forbid_gate(monkeypatch):
    """Fail loudly if the gate is called - used by tests that must
    short-circuit before ever judging relevance."""
    def _call(**kwargs):
        raise AssertionError("relevance gate should not have been called")
    monkeypatch.setattr(impact_mod, "call_structured", _call)


def test_not_applicable_short_circuits_without_calling_retrieve(monkeypatch):
    called = False

    def _retrieve(*args, **kwargs):
        nonlocal called
        called = True
        return []

    monkeypatch.setattr(impact_mod, "is_configured", lambda: True)
    monkeypatch.setattr(impact_mod, "retrieve", _retrieve)
    _forbid_gate(monkeypatch)

    state = {"applicability_result": {"applies": False, "confidence": "low", "reasoning": "", "matched_funds": [], "error": None}}
    result = impact_mod.impact_mapper(state)["impact_result"]

    assert result == {
        "affected_sops": [],
        "gap_found": False,
        "glossary_context": [],
        "screened_out": [],
        "error": None,
    }
    assert called is False


def test_no_key_falls_back_to_gap(monkeypatch):
    monkeypatch.setattr(impact_mod, "is_configured", lambda: False)
    _forbid_gate(monkeypatch)
    result = impact_mod.impact_mapper(_applicable_state())["impact_result"]
    assert result["gap_found"] is True
    assert result["affected_sops"] == []
    assert result["screened_out"] == []
    assert result["error"] is None


def test_governing_candidate_becomes_an_affected_sop(monkeypatch):
    monkeypatch.setattr(impact_mod, "is_configured", lambda: True)
    monkeypatch.setattr(impact_mod, "retrieve", lambda query, k=3, glossary_k=0: [_sop()])
    _mock_gate(monkeypatch, ("governs", "SOP-001 §2.1 screens free float, which is what changed"))

    result = impact_mod.impact_mapper(_applicable_state())["impact_result"]

    assert result["gap_found"] is False
    assert result["error"] is None
    assert result["affected_sops"] == [
        {"document": "SOP-001", "locator": "2.1 Free float", "quote": "minimum free float text"}
    ]
    assert result["screened_out"] == []
    assert result["glossary_context"] == []


def test_nongoverning_candidate_is_screened_out_as_a_gap(monkeypatch):
    """The core fix: retrieval returns its closest SOP, but the gate judges
    it doesn't actually govern the change - so it's a gap, not a false
    match, and the rejected candidate is kept (with its reason) rather than
    silently dropped. This is the fast_entry / foreign_ownership_headroom
    failure mode from docs/03-evaluation-report.md Limitation 1."""
    monkeypatch.setattr(impact_mod, "is_configured", lambda: True)
    monkeypatch.setattr(impact_mod, "retrieve", lambda query, k=3, glossary_k=0: [_sop(distance=0.72)])
    _mock_gate(monkeypatch, ("unrelated", "SOP-001 covers free float, not fast-entry IPO thresholds"))

    result = impact_mod.impact_mapper(_applicable_state())["impact_result"]

    assert result["affected_sops"] == []
    assert result["gap_found"] is True
    assert result["error"] is None
    assert result["screened_out"] == [
        {
            "document": "SOP-001",
            "locator": "2.1 Free float",
            "verdict": "unrelated",
            "reason": "SOP-001 covers free float, not fast-entry IPO thresholds",
        }
    ]


def test_gate_keeps_the_governing_hit_and_screens_the_rest(monkeypatch):
    monkeypatch.setattr(impact_mod, "is_configured", lambda: True)
    monkeypatch.setattr(
        impact_mod,
        "retrieve",
        lambda query, k=3, glossary_k=0: [
            _sop(document="SOP-002", locator="2 Steps", text="quarterly review processing steps"),
            _sop(document="SOP-001", locator="2.1 Free float", text="free float minimum"),
        ],
    )
    _mock_gate(
        monkeypatch,
        ("governs", "SOP-002 governs quarterly review processing"),
        ("unrelated", "free float screen unrelated to a routine review result"),
    )

    result = impact_mod.impact_mapper(_applicable_state())["impact_result"]

    assert result["affected_sops"] == [
        {"document": "SOP-002", "locator": "2 Steps", "quote": "quarterly review processing steps"}
    ]
    assert result["gap_found"] is False
    assert [c["document"] for c in result["screened_out"]] == ["SOP-001"]
    assert result["screened_out"][0]["verdict"] == "unrelated"


def test_uncertain_candidate_is_not_counted_as_coverage(monkeypatch):
    """A hedge is surfaced for analyst judgment, never counted as coverage -
    a wrong-but-confident match is worse than an admitted maybe."""
    monkeypatch.setattr(impact_mod, "is_configured", lambda: True)
    monkeypatch.setattr(impact_mod, "retrieve", lambda query, k=3, glossary_k=0: [_sop()])
    _mock_gate(monkeypatch, ("uncertain", "possibly related but can't confirm from the text shown"))

    result = impact_mod.impact_mapper(_applicable_state())["impact_result"]

    assert result["affected_sops"] == []
    assert result["gap_found"] is True
    assert result["screened_out"][0]["verdict"] == "uncertain"


def test_missing_assessment_defaults_to_uncertain_not_a_match(monkeypatch):
    """If the model omits a candidate from its answer, it must not be
    silently promoted to a match nor dropped - it defaults to uncertain and
    is surfaced."""
    monkeypatch.setattr(impact_mod, "is_configured", lambda: True)
    monkeypatch.setattr(impact_mod, "retrieve", lambda query, k=3, glossary_k=0: [_sop()])
    # Gate returns an empty assessment list - candidate 1 is unaccounted for.
    monkeypatch.setattr(
        impact_mod,
        "call_structured",
        lambda **kwargs: LLMResult(data={"assessments": []}, variant="relevance_gate_v1", model="m", latency_ms=1),
    )

    result = impact_mod.impact_mapper(_applicable_state())["impact_result"]

    assert result["affected_sops"] == []
    assert result["gap_found"] is True
    assert result["screened_out"][0]["verdict"] == "uncertain"


def test_gate_failure_surfaces_unscreened_candidates_not_a_gap(monkeypatch):
    """If the gate's own LLM call fails, that is neither a confirmed gap nor
    confirmed coverage - the candidates are surfaced 'unscreened' and the
    failure is flagged, exactly as a retrieval failure is kept distinct from
    gap_found. A gate outage must never read as 'no SOP covers this'."""
    monkeypatch.setattr(impact_mod, "is_configured", lambda: True)
    monkeypatch.setattr(impact_mod, "retrieve", lambda query, k=3, glossary_k=0: [_sop()])

    def _raise(**kwargs):
        raise LLMError("simulated gate outage")

    monkeypatch.setattr(impact_mod, "call_structured", _raise)

    result = impact_mod.impact_mapper(_applicable_state())["impact_result"]

    assert result["affected_sops"] == []
    assert result["gap_found"] is False
    assert result["error"] is not None and "simulated gate outage" in result["error"]
    assert result["screened_out"][0]["verdict"] == "unscreened"


def test_glossary_only_hit_is_not_counted_as_sop_coverage(monkeypatch):
    """impact_mapper always calls retrieve(..., glossary_k=0), so this
    shouldn't happen in real operation - but the kind filter is kept as a
    defensive belt-and-suspenders check anyway: a glossary definition must
    never be counted as SOP coverage, even if a future bug ever let one
    through. With no real SOP candidates, the gate is never even consulted."""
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
    _forbid_gate(monkeypatch)

    result = impact_mod.impact_mapper(_applicable_state())["impact_result"]

    assert result["gap_found"] is True
    assert result["affected_sops"] == []
    assert result["screened_out"] == []


def test_retrieval_failure_is_not_reported_as_a_gap(monkeypatch):
    monkeypatch.setattr(impact_mod, "is_configured", lambda: True)

    def _raise(query, k=3, glossary_k=0):
        raise LLMError("simulated embedding outage")

    monkeypatch.setattr(impact_mod, "retrieve", _raise)
    _forbid_gate(monkeypatch)

    result = impact_mod.impact_mapper(_applicable_state())["impact_result"]

    assert result["gap_found"] is False
    assert result["error"] == "simulated embedding outage"
    assert result["affected_sops"] == []
    assert result["screened_out"] == []


def test_display_quote_strips_markdown_emphasis():
    """SOPs are authored in Markdown, so emphasis markers are literal in the
    retrieved text. The 2026-07-26 flagship run showed "**before**" to a
    reviewer, who should not need to know the corpus format to read a quote."""
    assert "**" not in impact_mod._display_quote("meets the minimum **before** it is added")
    assert impact_mod._display_quote("a `code` span and _italic_") == "a code span and italic"


def test_display_quote_does_not_cut_mid_word():
    """The old chunk.text[:400] ended a citation at "...for non-UK", reading
    as though the SOP itself were truncated."""
    text = "word " * 200
    quote = impact_mod._display_quote(text, limit=50)
    assert not quote.replace(" …", "").endswith("wor")
    assert quote.endswith("…")


def test_display_quote_prefers_a_sentence_boundary():
    text = "This first sentence is reasonably long and ends here. " + ("filler " * 40)
    quote = impact_mod._display_quote(text, limit=60)
    assert quote == "This first sentence is reasonably long and ends here."


def test_display_quote_keeps_content_over_an_early_sentence_boundary():
    """A sentence ending in the first half of the budget is deliberately not
    used: cutting a 400-char quote back to 30 chars to land on a period loses
    more than the ragged edge costs. Word boundary plus an ellipsis instead."""
    text = "Short. " + ("filler words follow " * 40)
    quote = impact_mod._display_quote(text, limit=60)
    assert quote.startswith("Short. filler")
    assert quote.endswith("…")


def test_display_quote_collapses_newlines():
    assert impact_mod._display_quote("line one\nline two\n\nline three") == (
        "line one line two line three"
    )


def test_display_quote_leaves_short_text_untouched():
    assert impact_mod._display_quote("Short and complete.") == "Short and complete."
