"""Tests for the deterministic deadline sentence extractor."""

from index_copilot.tools.deadline_extraction import extract_deadline_sentence


def test_no_keyword_returns_none():
    assert extract_deadline_sentence("This document changes nothing dated.") is None


def test_empty_text_returns_none():
    assert extract_deadline_sentence("") is None


def test_single_candidate_returned_verbatim():
    text = "Some intro. The change is effective from 1 June 2026. Some outro."
    result = extract_deadline_sentence(text)
    assert result == "The change is effective from 1 June 2026."


def test_took_effect_phrasing():
    text = "The update took effect from the start of trading on Monday, 23 March 2026."
    assert extract_deadline_sentence(text) == text


def test_with_immediate_effect_phrasing():
    text = "This clarification applies with immediate effect."
    assert extract_deadline_sentence(text) == text


def test_no_later_than_phrasing():
    text = "Index providers must notify affected issuers no later than 5 business days before the review."
    assert extract_deadline_sentence(text) == text


def test_commencing_phrasing():
    text = "The revised screen applies to all reviews commencing after 1 January 2026."
    assert extract_deadline_sentence(text) == text


def test_applicable_from_phrasing():
    text = "The updated free float bands are applicable from the June 2026 review."
    assert extract_deadline_sentence(text) == text


def test_ineffective_does_not_match_effective():
    text = "The old screen proved ineffective at catching this case."
    assert extract_deadline_sentence(text) is None


def test_multiple_candidates_picks_hint_relevant_one():
    text = (
        "A company reassigned nationality is effective from its next annual review. "
        "The free float change to SOP-001 is effective from 20 March 2026."
    )
    result = extract_deadline_sentence(text, context_hint="free float change SOP-001")
    assert "free float" in result


def test_multiple_candidates_no_relevant_hint_returns_none():
    text = (
        "A company reassigned nationality is effective from its next annual review. "
        "The free float change to SOP-001 is effective from 20 March 2026."
    )
    result = extract_deadline_sentence(text, context_hint="unrelated topic entirely")
    assert result is None


def test_newlines_do_not_break_sentence():
    text = "The change\nis effective from\n20 March 2026. Unrelated sentence follows."
    result = extract_deadline_sentence(text)
    assert result == "The change is effective from 20 March 2026."
