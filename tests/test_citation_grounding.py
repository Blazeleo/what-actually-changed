"""Tests for the citation_grounded metric (tools/citation_grounding.py).

Pure text processing - no network, no API key, no Chroma. Each test is named
for the specific way a citation can be wrong, or for the specific way a
*correct* citation can look wrong to a naive substring check.

The second group matters as much as the first: a grounding metric that fires
on legitimately re-rendered quotes would be worse than the structural check
it replaces, because it would train the reader to ignore it.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from index_copilot.tools.citation_grounding import (
    check_citation,
    check_fragment,
    normalize,
    resolve_document,
    split_quote,
)

ROOT = Path(__file__).resolve().parents[1]

_SOURCE = (
    "To be eligible for inclusion in the FTSE UK Index Series, a security "
    "must have a minimum free float of 10%. Index Operations confirms each "
    "constituent's calculated free float meets the minimum required."
)


def _load(path):
    return path.read_text() if path else None


# --- the failures this metric exists to catch -------------------------------


def test_directory_as_document_is_ungrounded():
    """The real observed fabrication: document set to a directory path, which
    is non-empty and so passes citation_integrity."""
    result = check_citation(
        {"document": "corpus/provider_docs/", "locator": "6.4", "quote": "anything"},
        ROOT,
        _load,
    )
    assert not result.grounded
    assert result.kind == "unresolved_document"


def test_placeholder_quote_is_ungrounded():
    """The 2026-08-02 flagship finding: locator and quote both the literal
    string "none found", passing citation_integrity as non-empty."""
    result = check_citation(
        {
            "document": "notice:demo",
            "locator": "none found",
            "quote": "none found",
        },
        ROOT,
        _load,
        current_label="notice:demo",
        current_text=_SOURCE,
    )
    assert not result.grounded
    assert result.kind == "not_found"


def test_invented_quote_is_ungrounded():
    result = check_citation(
        {
            "document": "notice:demo",
            "locator": "6.4",
            "quote": "a security must have a minimum free float of 25% in all cases",
        },
        ROOT,
        _load,
        current_label="notice:demo",
        current_text=_SOURCE,
    )
    assert not result.grounded


def test_quote_from_a_different_document_is_ungrounded():
    """A citation naming document A whose quote comes from document B must
    fail. Validating a quote against 'whatever text we have' would let this
    through, which is why check_citation resolves the named document first."""
    result = check_citation(
        {
            "document": "notice:demo",
            "locator": "6.4",
            "quote": "the prior wording said 25% for non-UK companies",
        },
        ROOT,
        _load,
        current_label="notice:demo",
        current_text=_SOURCE,
        prior_text="the prior wording said 25% for non-UK companies",
    )
    assert not result.grounded


# --- correct citations that must NOT be flagged -----------------------------


def test_exact_quote_is_grounded():
    result = check_citation(
        {
            "document": "notice:demo",
            "locator": "6.4",
            "quote": "a security must have a minimum free float of 10%.",
        },
        ROOT,
        _load,
        current_label="notice:demo",
        current_text=_SOURCE,
    )
    assert result.grounded


def test_markdown_emphasis_stripped_by_display_quote_still_grounds():
    """impact_mapper._display_quote strips ** from SOP text before showing
    it. The rendered quote must still match the raw Markdown source."""
    result = check_citation(
        {
            "document": "notice:demo",
            "locator": "2.1",
            "quote": "confirms each constituent's calculated free float meets",
        },
        ROOT,
        _load,
        current_label="notice:demo",
        current_text="Index Operations **confirms** each constituent's calculated free float meets",
    )
    assert result.grounded


def test_truncated_quote_with_ellipsis_is_grounded():
    result = check_citation(
        {
            "document": "notice:demo",
            "locator": "6.4",
            "quote": "… a security must have a minimum free float of 10%. Index Operations …",
        },
        ROOT,
        _load,
        current_label="notice:demo",
        current_text=_SOURCE,
    )
    assert result.grounded


def test_redline_was_half_is_checked_against_the_prior_version():
    """The 'was' text is by definition absent from the current document.
    Checking it against the current version would fail every correct diff
    citation the watcher emits."""
    result = check_citation(
        {
            "document": "notice:demo",
            "locator": "changed text in 6.4",
            "quote": "a minimum free float of [was: 25% if it is non-UK incorporated.] [now: 10%.]",
        },
        ROOT,
        _load,
        current_label="notice:demo",
        current_text=_SOURCE,
        prior_text="a minimum free float of 25% if it is non-UK incorporated.",
    )
    assert result.grounded


# --- resolution and parsing -------------------------------------------------


def test_resolves_sop_label_by_document_code():
    path = resolve_document("Constituent Eligibility Screening (SOP-001)", ROOT)
    assert path is not None
    assert path.name == "sop_001_constituent_eligibility_screening.md"


def test_resolves_internal_document_labelled_by_bare_heading():
    """The index register's label carries no document code - it is the H1
    verbatim, parenthetical and all. An earlier version of the resolver only
    handled the 'Title (CODE)' shape and scored real register citations as
    fabricated."""
    path = resolve_document("Index Register — Fenwick Street Fund Management (fictional)", ROOT)
    assert path is not None
    assert path.name == "index_register.md"


def test_unknown_label_does_not_resolve():
    assert resolve_document("Some Document That Does Not Exist (XX-999)", ROOT) is None


# --- format fairness across code versions -----------------------------------
#
# This metric is applied retrospectively to runs recorded by earlier code.
# Those runs used different label and redline conventions. Scoring an old
# run's correct citation as fabricated because a *format* changed would
# manufacture an improvement that never happened - so each legacy shape has
# a test pinning it as resolvable.


def test_resolves_legacy_bare_document_code():
    """Before the readable-names fix, the label was a bare "SOP-001"."""
    path = resolve_document("SOP-001", ROOT)
    assert path is not None
    assert path.name == "sop_001_constituent_eligibility_screening.md"


def test_resolves_legacy_heading_prefix_label():
    """An older register label omitted the "(fictional)" parenthetical."""
    path = resolve_document("Index Register — Fenwick Street Fund Management", ROOT)
    assert path is not None
    assert path.name == "index_register.md"


def test_prefix_matching_cannot_rescue_an_invented_document():
    """The prefix tolerance above is bounded to real headings - it must not
    turn a fabricated label into a resolvable one."""
    assert resolve_document("Index", ROOT) is not None  # genuine prefix
    assert resolve_document("Fenwick Internal Risk Register", ROOT) is None


def test_legacy_removed_notation_is_checked_against_the_prior_version():
    """The older watcher wrote deletions as "[removed: …]" rather than
    "[was: …]"; both mean text present only in the prior version."""
    assert [(t.strip(), side) for t, side in split_quote("[removed: old text]")] == [
        ("old text", "prior")
    ]


def test_legacy_triple_dot_elision_marker_is_stripped():
    """Older quotes lead with "..." where current ones use "…"."""
    result = check_citation(
        {
            "document": "notice:demo",
            "locator": "6.4",
            "quote": "...a security must have a minimum free float of 10%.",
        },
        ROOT,
        _load,
        current_label="notice:demo",
        current_text=_SOURCE,
    )
    assert result.grounded


@pytest.mark.parametrize(
    "quote,expected",
    [
        ("plain text", [("plain text", "either")]),
        ("[was: old] [now: new]", [("old", "prior"), ("new", "current")]),
        ("context [was: old] [now: new] tail", [("context", "either"), ("old", "prior"), ("new", "current"), ("tail", "either")]),
    ],
)
def test_split_quote_separates_redline_halves(quote, expected):
    assert [(t.strip(), side) for t, side in split_quote(quote)] == expected


def test_normalize_keeps_numbers_and_punctuation_distinct():
    """10% and 10 must not normalize to the same thing - that difference is
    exactly what a threshold-change citation turns on."""
    assert normalize("**10%**") != normalize("10")


def test_shingle_fallback_needs_substantial_coverage():
    """A quote sharing scattered vocabulary with the source is not grounded;
    only near-contiguous reproduction counts."""
    ok, _ = check_fragment("free float index operations minimum security series", [_SOURCE])
    assert not ok
