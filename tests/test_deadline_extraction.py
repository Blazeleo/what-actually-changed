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


def test_carve_out_clause_is_not_reported_as_a_deadline():
    """The real failure from the 2026-07-26 flagship run: this clause matches
    "effective", shares almost all its vocabulary with a free-float change
    hint, and so outscored every other candidate - while saying nothing about
    when anything starts."""
    text = (
        "For the avoidance of doubt, free float and shares in issue updates "
        "which are due to be implemented on the review effective date will "
        "not be included within the calculation."
    )
    hint = "free float shares in issue updates review calculation"
    assert extract_deadline_sentence(text, context_hint=hint) is None


def test_keyword_without_any_date_is_rejected():
    text = "The revised approach is effective as set out in the table above."
    assert extract_deadline_sentence(text) is None


def test_exclusion_wording_rejected_even_when_it_cites_a_date():
    text = "Constituents added after 1 June 2026 shall not apply the revised screen."
    assert extract_deadline_sentence(text) is None


def test_generic_document_vocabulary_is_not_topical_evidence():
    """The second failure from the flagship run: after the carve-out was
    filtered out, a *trading venues* clause won instead, sharing exactly
    {annual, ground, review, trading} with a free-float change hint - four
    words of methodology-document boilerplate, none of them the subject.

    Needs enough sentences to pass _MIN_SENTENCES_FOR_FREQUENCY, and the
    generic words repeated widely enough to exceed the document share ceiling.
    """
    boilerplate = " ".join(
        f"The annual ground review covers trading item {i}." for i in range(60)
    )
    venues = (
        " Any changes to the trading venues will be announced following the "
        "March quarterly review and will become effective from the June annual review."
    )
    hint = "annual ground review trading"
    assert extract_deadline_sentence(boilerplate + venues, context_hint=hint) is None


def test_distinctive_hint_word_still_matches_in_a_long_document():
    """The frequency floor must not suppress a genuine match: a rare, on-topic
    word still carries the sentence."""
    boilerplate = " ".join(
        f"The annual ground review covers trading item {i}." for i in range(60)
    )
    real = " The investability weighting change is effective from 20 March 2026."
    hint = "investability weighting change"
    result = extract_deadline_sentence(boilerplate + real, context_hint=hint)
    assert result == "The investability weighting change is effective from 20 March 2026."


def test_lone_candidate_still_checked_against_hint():
    """Previously a single surviving candidate skipped the relevance check
    entirely, returning an unrelated sentence as authoritative exactly when
    there was least evidence for it."""
    text = "A company reassigned nationality is effective from 1 January 2026."
    result = extract_deadline_sentence(text, context_hint="free float threshold change")
    assert result is None


def test_newlines_do_not_break_sentence():
    text = "The change\nis effective from\n20 March 2026. Unrelated sentence follows."
    result = extract_deadline_sentence(text)
    assert result == "The change is effective from 20 March 2026."


# --- found 2026-08-02, by running the demo on the real .html source ---------
#
# Both of these were invisible to the eval because the labeled case for the
# March 2026 quarterly review uses a hand-transcribed `document_text`, and the
# transcription is kinder to the extractor than the document it came from.


def test_bare_take_effect_is_a_keyword():
    """The real press release says "...and take effect from the start of
    trading on Monday, 23 March 2026". Every earlier pattern required an
    auxiliary ("will/shall take effect") or a conjugated form ("took"/"takes"),
    so the real phrasing matched nothing while the transcription ("took
    effect") matched fine."""
    text = "All changes will be implemented and take effect from 23 March 2026."
    assert extract_deadline_sentence(text) == text


def test_blank_line_is_a_block_boundary_so_tables_do_not_merge():
    """HTML table cells carry no sentence-ending punctuation, so collapsing all
    whitespace glued the constituent tables onto the sentence that followed
    them: the extracted "deadline" came back as 531 characters of flattened
    table ending in the real date. Blank lines separate blocks; single
    newlines (PDF line wraps) must still be collapsed."""
    text = (
        "FTSE 100 Additions FTSE 100 Deletions\n\n"
        "IG Group Holdings Easyjet\n\n"
        "Lion Finance Group Hikma Pharmaceuticals\n\n"
        "All changes take effect from 23 March 2026."
    )
    result = extract_deadline_sentence(text)
    assert result == "All changes take effect from 23 March 2026."
    assert "IG Group Holdings" not in result


def test_single_newlines_still_collapse_within_a_block():
    """The blank-line rule must not regress the PDF behaviour it sits beside."""
    text = "FTSE 100 Additions\n\nThe change\nis effective from\n20 March 2026."
    assert extract_deadline_sentence(text) == "The change is effective from 20 March 2026."
