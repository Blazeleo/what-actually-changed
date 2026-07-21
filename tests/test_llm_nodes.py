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
