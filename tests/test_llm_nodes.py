"""Tests for the Phase 3 LLM-backed paths in applicability_screen and
memo_drafter. The real OpenAI client is never called here - these mock
index_copilot.llm.client.call_structured so the suite runs without a
secret, and so CI/grading doesn't need one either. Live end-to-end
behavior against the real API is a manual check, not part of this suite.
"""

from __future__ import annotations

import index_copilot.nodes.applicability_screen as applicability_mod
import index_copilot.nodes.memo_drafter as memo_mod
import index_copilot.tools.feedback_log as feedback_log
from index_copilot.graph.state import SourceCitation
from index_copilot.llm.client import LLMError, LLMResult


def test_applicability_screen_uses_llm_when_configured(monkeypatch):
    monkeypatch.setattr(applicability_mod, "is_configured", lambda: True)
    monkeypatch.setattr(
        applicability_mod,
        "call_structured",
        lambda **kwargs: LLMResult(
            data={
                "applies": True,
                "confidence": "high",
                "reasoning": "Document scope names the FTSE UK Index Series.",
                # deliberately include one hallucinated fund name to prove filtering works
                "matched_funds": ["Fenwick FTSE 100 UCITS ETF", "Not A Real Fund"],
            },
            variant="v2_reasoned",
            model="gpt-4o-mini",
            latency_ms=42,
        ),
    )

    state = {"document_text": "This concerns the FTSE UK Index Series."}
    result = applicability_mod.applicability_screen(state)["applicability_result"]

    assert result["applies"] is True
    assert result["confidence"] == "high"
    assert result["matched_funds"] == ["Fenwick FTSE 100 UCITS ETF"]
    assert result["error"] is None


def test_applicability_screen_llm_failure_is_explicit_not_a_negative(monkeypatch):
    monkeypatch.setattr(applicability_mod, "is_configured", lambda: True)

    def _raise(**kwargs):
        raise LLMError("simulated API outage")

    monkeypatch.setattr(applicability_mod, "call_structured", _raise)

    state = {"document_text": "This concerns the FTSE UK Index Series."}
    result = applicability_mod.applicability_screen(state)["applicability_result"]

    assert result["applies"] is False
    assert result["error"] == "simulated API outage"
    assert "manual review" in result["reasoning"]


def test_relevant_past_feedback_reaches_the_prompt(tmp_path, monkeypatch):
    monkeypatch.setattr(feedback_log, "LOG_PATH", tmp_path / "log.jsonl")
    feedback_log.record_decision(
        document_text="Prior notice about free float minimum requirements for the FTSE UK Index Series.",
        applicability_reasoning="Matches the free float screen, SOP-001.",
        matched_funds=["Fenwick FTSE 100 UCITS ETF"],
        memo_summary="Free float threshold aligned.",
        decision="approved",
    )

    monkeypatch.setattr(applicability_mod, "is_configured", lambda: True)
    captured = {}

    def _capture(**kwargs):
        captured.update(kwargs)
        return LLMResult(
            data={"applies": True, "confidence": "high", "reasoning": "ok", "matched_funds": []},
            variant="v1_direct",
            model="gpt-4o-mini",
            latency_ms=1,
        )

    monkeypatch.setattr(applicability_mod, "call_structured", _capture)

    state = {"document_text": "New notice about free float minimum requirements for UK securities."}
    applicability_mod.applicability_screen(state)

    assert "free float screen, SOP-001" in captured["user_prompt"]
    assert "[approved]" in captured["user_prompt"]


def test_memo_drafter_deadline_is_deterministic_not_llm_authored(monkeypatch):
    monkeypatch.setattr(memo_mod, "is_configured", lambda: True)
    monkeypatch.setattr(
        memo_mod,
        "call_structured",
        lambda **kwargs: LLMResult(
            data={"summary": "Free-float minimum aligned to 10% for all issuers.", "citations": []},
            variant="v2_structured",
            model="gpt-4o-mini",
            latency_ms=42,
        ),
    )

    state = {
        "document_text": (
            "Rule 6.4.A is amended. This change is effective from the June 2026 "
            "quarterly review."
        ),
        "applicability_result": {
            "applies": True,
            "confidence": "high",
            "reasoning": "matches FTSE UK Index Series",
            "matched_funds": ["Fenwick FTSE 100 UCITS ETF"],
            "error": None,
        },
        "impact_result": {"affected_sops": [], "gap_found": True},
        "diff_result": {"changed": True, "summary": "1 changed line", "citations": []},
    }

    memo = memo_mod.memo_drafter(state)["memo"]

    assert memo["deadline"] == "This change is effective from the June 2026 quarterly review."
    assert memo["error"] is None
    assert "10%" in memo["summary"]


def test_memo_drafter_llm_failure_stays_visible(monkeypatch):
    monkeypatch.setattr(memo_mod, "is_configured", lambda: True)

    def _raise(**kwargs):
        raise LLMError("simulated timeout")

    monkeypatch.setattr(memo_mod, "call_structured", _raise)

    state = {
        "document_text": "This document restates existing eligibility criteria only.",
        "applicability_result": {
            "applies": True,
            "confidence": "high",
            "reasoning": "matches",
            "matched_funds": ["Fenwick FTSE 100 UCITS ETF"],
            "error": None,
        },
        "impact_result": {"affected_sops": [], "gap_found": True},
        "diff_result": {"changed": True, "summary": "1 changed line", "citations": []},
    }

    memo = memo_mod.memo_drafter(state)["memo"]

    assert memo["error"] == "simulated timeout"
    assert "FAILED" in memo["summary"]
    assert memo["deadline"] is None


def test_gap_notice_memo_is_still_grounded_by_provider_citation(monkeypatch):
    """An applicable notice with no prior version to diff and no confirmed
    SOP (an honest gap, post relevance gate) must still cite its source -
    the provider document itself - so citation_integrity holds. Before the
    gate this slot was filled by a false-positive SOP citation; correctly
    screening that out must not leave the memo ungrounded."""
    monkeypatch.setattr(memo_mod, "is_configured", lambda: True)
    monkeypatch.setattr(
        memo_mod,
        "call_structured",
        lambda **kwargs: LLMResult(
            data={"summary": "Applies to tracked funds, but no internal SOP governs it.", "citations": []},
            variant="v2_structured",
            model="gpt-4o-mini",
            latency_ms=1,
        ),
    )

    state = {
        "document_text": "March 2025: Fast Entry thresholds updated for the FTSE UK Index Series.",
        "document_path": "notice:fast_entry_trading_currency_2025",
        "applicability_result": {
            "applies": True,
            "confidence": "high",
            "reasoning": "FTSE UK Index Series",
            "matched_funds": ["Fenwick FTSE 100 UCITS ETF"],
            "error": None,
        },
        "impact_result": {
            "affected_sops": [],
            "gap_found": True,
            "glossary_context": [],
            "screened_out": [
                {"document": "SOP-001", "locator": "2.1 Free float", "verdict": "unrelated", "reason": "covers free float, not fast entry"}
            ],
            "error": None,
        },
        "diff_result": {"changed": True, "summary": "no prior version supplied", "citations": []},
    }

    memo = memo_mod.memo_drafter(state)["memo"]

    assert memo["error"] is None
    assert len(memo["citations"]) == 1
    citation = memo["citations"][0]
    assert citation["document"] == "notice:fast_entry_trading_currency_2025"
    assert citation["quote"]  # verbatim provider excerpt, non-empty
    # A screened-out SOP must never be cited as coverage.
    assert all("SOP-001" not in c["document"] for c in memo["citations"])


def test_screened_out_candidates_reach_the_memo_prompt(monkeypatch):
    """The relevance gate's rejected candidates are handed to the memo so it
    can flag an uncertain fit for analyst judgment rather than silently drop
    it - the citation-presence-vs-relevance signal from
    docs/03-evaluation-report.md Limitation 2."""
    monkeypatch.setattr(memo_mod, "is_configured", lambda: True)
    captured = {}

    def _capture(**kwargs):
        captured.update(kwargs)
        return LLMResult(
            data={"summary": "ok", "citations": []}, variant="v2_structured", model="m", latency_ms=1
        )

    monkeypatch.setattr(memo_mod, "call_structured", _capture)

    state = {
        "document_text": "Some applicable change notice.",
        "document_path": "notice:x",
        "applicability_result": {
            "applies": True,
            "confidence": "high",
            "reasoning": "r",
            "matched_funds": ["Fenwick FTSE 100 UCITS ETF"],
            "error": None,
        },
        "impact_result": {
            "affected_sops": [],
            "gap_found": True,
            "glossary_context": [],
            "screened_out": [
                {"document": "SOP-001", "locator": "2.1 Free float", "verdict": "uncertain", "reason": "borderline fit needs a human"}
            ],
            "error": None,
        },
        "diff_result": {"changed": True, "summary": "s", "citations": []},
    }

    memo_mod.memo_drafter(state)

    prompt = captured["user_prompt"]
    assert "borderline fit needs a human" in prompt
    assert "UNCERTAIN FIT" in prompt
    assert "NOT CONFIRMED AS COVERAGE" in prompt


def test_dedupe_collapses_same_section_with_differing_locator_form():
    """The 2026-07-27 quarterly-review run printed SOP-002 section 1 twice:
    once as the model wrote the locator ("1") and once as retrieval supplies
    it ("1. Purpose"), the model's quote a truncated prefix of the other.
    Two entries read as two pieces of evidence for one claim."""
    short = SourceCitation(document="SOP-002", locator="1", quote="Defines the operational steps Fenwick Street takes when FTSE Russell publishes quarterly review results.")
    full = SourceCitation(document="SOP-002", locator="1. Purpose", quote="Defines the operational steps Fenwick Street takes when FTSE Russell publishes quarterly review results. This SOP is procedural only.")

    result = memo_mod._dedupe_citations([short, full])

    assert len(result) == 1
    assert result[0]["quote"] == full["quote"], "the complete retrieved quote should win"


def test_dedupe_keeps_genuinely_different_sections():
    a = SourceCitation(document="SOP-001", locator="1. Purpose", quote="Defines how Index Operations verifies eligibility screens.")
    b = SourceCitation(document="SOP-001", locator="2.1 Free float", quote="Index Operations confirms each constituent's calculated free float.")

    assert len(memo_mod._dedupe_citations([a, b])) == 2


def test_dedupe_keeps_distinct_unnumbered_locators():
    """Prose locators carry no section number, so they must not all collapse
    onto one another via the numeric fallback."""
    a = SourceCitation(document="notice.txt", locator="provider document", quote="First distinct excerpt of the notice text.")
    b = SourceCitation(document="notice.txt", locator="appendix", quote="Wholly different excerpt from elsewhere.")

    assert len(memo_mod._dedupe_citations([a, b])) == 2
