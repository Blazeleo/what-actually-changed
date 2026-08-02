"""Phase 7: the feedback log is append-only and its relevance filter
is plain keyword overlap - no embeddings, no learning, per docs/design/brief.md's
"keep this simple" instruction. Uses monkeypatch to redirect LOG_PATH to a
tmp file so tests never touch the real data/feedback_log.jsonl.
"""

from __future__ import annotations

import index_copilot.tools.feedback_log as feedback_log


def test_relevant_past_decisions_empty_before_any_record(tmp_path, monkeypatch):
    monkeypatch.setattr(feedback_log, "LOG_PATH", tmp_path / "log.jsonl")
    assert feedback_log.relevant_past_decisions("anything about free float") == []


def test_record_then_recall_by_keyword_overlap(tmp_path, monkeypatch):
    monkeypatch.setattr(feedback_log, "LOG_PATH", tmp_path / "log.jsonl")

    feedback_log.record_decision(
        document_text="This notice concerns free float minimum requirements for the FTSE UK Index Series.",
        applicability_reasoning="Matches the free float screen.",
        matched_funds=["Fenwick FTSE 100 UCITS ETF"],
        memo_summary="Free float threshold aligned to 10%.",
        decision="approved",
    )
    feedback_log.record_decision(
        document_text="This notice concerns the FTSE China A50 Index trading screen.",
        applicability_reasoning="Out of scope, no tracked China index.",
        matched_funds=[],
        memo_summary="Does not apply.",
        decision="approved",
    )

    results = feedback_log.relevant_past_decisions("A new free float requirement for UK index securities")

    assert len(results) == 1
    assert results[0]["decision"] == "approved"
    assert "free float" in results[0]["applicability_reasoning"]


def test_rejected_decision_breaks_tie_over_approved_at_equal_overlap(tmp_path, monkeypatch):
    monkeypatch.setattr(feedback_log, "LOG_PATH", tmp_path / "log.jsonl")

    # Both entries share the same two content words with the query
    # ("free", "float") and nothing else, so overlap ties at 2.
    feedback_log.record_decision(
        document_text="A free float notice, approved without issue.",
        applicability_reasoning="Routine free float match.",
        matched_funds=["Fenwick FTSE 100 UCITS ETF"],
        memo_summary="Approved as drafted.",
        decision="approved",
    )
    feedback_log.record_decision(
        document_text="A free float notice, corrected on review.",
        applicability_reasoning="Initially wrong free float call.",
        matched_funds=[],
        memo_summary="Rejected, funds list was wrong.",
        decision="rejected",
    )

    results = feedback_log.relevant_past_decisions("free float", limit=1)

    assert len(results) == 1
    assert results[0]["decision"] == "rejected"


def test_no_overlap_returns_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(feedback_log, "LOG_PATH", tmp_path / "log.jsonl")

    feedback_log.record_decision(
        document_text="This notice concerns free float minimum requirements.",
        applicability_reasoning="matches",
        matched_funds=["Fenwick FTSE 100 UCITS ETF"],
        memo_summary="summary",
        decision="approved",
    )

    assert feedback_log.relevant_past_decisions("Completely unrelated topic about zoo animals") == []
