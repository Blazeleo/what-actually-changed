"""Tests for the watcher node.

Two things are being protected here. The older half is the citation locator:
it must read as something an analyst recognizes from the actual document - a
real section title ("in 6.4 Investability weightings") where one can be found,
a bare rule number as fallback, and plain language as a last resort - never a
raw word-count offset.

The newer half is the interpretation layer, and every test in it corresponds
to a specific way the raw word-level diff misled a reader on the real
ground-rules pair: quotes cut mid-clause, an appendix footnote ranked above an
eligibility threshold, a rule renumbering reported as a threshold move, one
edit reported as several disconnected fragments, and the same section named
two different ways in one summary. See the module docstring in watcher.py.
"""

from __future__ import annotations

from index_copilot.nodes.watcher import (
    _blocks,
    _document_map,
    _nearby_rule_number,
    _normalize_words,
    _section_at,
    _section_headings,
    watcher,
)


def _diff(prior: str, current: str) -> dict:
    return watcher(
        {"document_text": current, "prior_document_text": prior, "document_path": "doc.pdf"}
    )["diff_result"]


def _redline(change: dict) -> str:
    return " ".join(
        f"[-{s['text']}-]" if s["op"] == "delete" else f"[+{s['text']}+]" if s["op"] == "insert" else s["text"]
        for s in change["segments"]
    )


# --------------------------------------------------------------- locators

def test_locator_falls_back_to_bare_rule_number_with_no_heading_nearby():
    prior = "5.1.2 A constituent must have a minimum free float of 10%."
    current = "5.1.2 A constituent must have a minimum free float of 15%."
    citations = _diff(prior, current)["citations"]
    assert len(citations) == 1
    assert citations[0]["locator"] == "changed text in Rule 5.1.2"


def test_locator_falls_back_to_plain_language_when_nothing_nearby():
    prior = "This paragraph has no section numbering anywhere near it at all so nothing should match."
    current = "This paragraph has no section labeling anywhere near it at all so nothing should match."
    citations = _diff(prior, current)["citations"]
    assert len(citations) == 1
    assert citations[0]["locator"] == "changed text (see excerpt)"


def test_section_headings_detects_real_heading_lines():
    text = (
        "1. Introduction\n"
        "Some opening text about the document.\n"
        "6.4 Investability weightings\n"
        "Constituents are weighted by free float."
    )
    labels = [label for _start, label in _section_headings(text)]
    assert "1 Introduction" in labels
    assert "6.4 Investability weightings" in labels


def test_section_headings_does_not_match_rule_prose():
    # A full sentence that happens to start with a number must not be
    # mistaken for a heading - real prose has digits/periods a heading's
    # short title line doesn't.
    text = "5.1.2 If a company is not incorporated in the UK, the company must have a minimum free float of 25%."
    assert _section_headings(text) == []


def test_diff_locator_uses_containing_heading_not_bare_number():
    prior = "6.4 Investability weightings\nConstituents are weighted for free float at 10%."
    current = "6.4 Investability weightings\nConstituents are weighted for free float at 25%."
    citations = _diff(prior, current)["citations"]
    assert len(citations) == 1
    assert citations[0]["locator"] == "changed text in 6.4 Investability weightings"


def test_diff_locator_does_not_pick_up_cross_reference_number():
    # The change sits inside 6.7's paragraph; a rule-number-shaped
    # cross-reference inside 6.6's prose ("see rules 6.4 and 6.7") must not
    # be mistaken for the section actually governing the change.
    prior = (
        "6.6 Size\n"
        "Constituents must pass the size screen, and free float and liquidity "
        "(see rules 6.4 and 6.7) before they are eligible for the review.\n"
        "6.7 Liquidity\n"
        "Constituents must have a minimum free float of 10% to remain eligible."
    )
    current = prior.replace("minimum free float of 10%", "minimum free float of 25%")
    citations = _diff(prior, current)["citations"]
    assert len(citations) == 1
    assert citations[0]["locator"] == "changed text in 6.7 Liquidity"


def test_section_at_returns_none_before_any_heading():
    headings = [(10, "1 Introduction")]
    assert _section_at(headings, 3) is None
    assert _section_at(headings, 10) == "1 Introduction"
    assert _section_at(headings, 50) == "1 Introduction"


def test_locator_never_leaks_a_raw_word_offset():
    prior = " ".join(["filler"] * 50) + " 6.4.A the free float minimum is 10%."
    current = " ".join(["filler"] * 50) + " 6.4.A the free float minimum is 25%."
    citations = _diff(prior, current)["citations"]
    assert citations
    for citation in citations:
        assert "word " not in citation["locator"]


def test_nearby_rule_number_prefers_backward_match():
    words = ["5.1.2", "some", "rule", "text", "here", "changed", "value"]
    assert _nearby_rule_number(words, 6) == "5.1.2"


def test_nearby_rule_number_returns_none_when_out_of_window():
    words = ["5.1.2"] + ["filler"] * 200 + ["changed"]
    assert _nearby_rule_number(words, len(words) - 1) is None


def test_watcher_node_diff_result_uses_rule_locator():
    result = _diff(
        "5.1.2 A constituent must have a minimum free float of 10%.",
        "5.1.2 A constituent must have a minimum free float of 15%.",
    )
    assert result["changed"] is True
    assert any("Rule 5.1.2" in c["locator"] for c in result["citations"])


# ------------------------------------------------------------ normalization

def _paged(pages: list[str], footer: str = "Index Provider  {n} of 4") -> str:
    return "\n".join(f"{page}\n{footer.format(n=n)}" for n, page in enumerate(pages, 1))


def test_repeated_running_footer_is_stripped_without_naming_the_publisher():
    # Detected by repetition, not by a regex for one provider's wording - the
    # v15.2 ground rules print a footer nothing like v17.1's, and a literal
    # pattern list let 36 pages of it into the diff quotes.
    text = _paged(
        [
            "Constituents are screened for eligibility.",
            "Free float is assessed at each review.",
            "Liquidity is measured over twelve months.",
            "Nationality is allocated once per company.",
        ]
    )
    words = _normalize_words(text)
    assert "Provider" not in words
    assert "of" not in words
    assert "eligibility." in words


def test_page_footnote_is_graded_administrative_not_a_methodology_change():
    # The failure this reproduces: an appendix footnote about "Midday indices"
    # ranked second in the citation list, above real eligibility thresholds.
    # The footnote marker (7) is lower than the last section the document
    # reached (12), which is how a footnote is told apart from a heading of
    # the same shape - a heading always advances the numbering.
    body = "12.1 Index methodology changes\n12.1.1 Changes are announced on the website."
    prior = _paged([body, "More rule text.", "Further rule text.", "Closing rule text."])
    current = _paged(
        [
            body + "\n7 Midday indices are available in gross and net versions",
            "More rule text.",
            "Further rule text.",
            "Closing rule text.",
        ]
    )
    changes = _diff(prior, current)["changes"]
    footnote = [c for c in changes if "Midday" in c["after"]]
    assert footnote, "the footnote change should still be reported, just graded down"
    assert footnote[0]["region"] == "footnote"
    assert footnote[0]["severity"] == "administrative"


def test_appendix_content_is_not_attributed_to_the_last_numbered_section():
    prior = (
        "12.1 Index methodology changes\n"
        "12.1.1 Changes are announced on the website.\n"
        "Appendix B\n"
        "Status of indices\n"
        "The indices may be calculated in real time."
    )
    current = prior.replace("in real time.", "in real time or at midday.")
    change = _diff(prior, current)["changes"][0]
    assert change["region"] == "appendix"
    assert change["section"] == "Appendix B"
    assert change["severity"] == "administrative"


def test_administrative_changes_are_kept_but_excluded_from_citations():
    prior = (
        "6.4 Investability weightings\n"
        "6.4.1 A security must have a minimum free float of 10%.\n"
        "Appendix A\n"
        "Opening hours\n"
        "The index opens at 08:00."
    )
    current = prior.replace("of 10%.", "of 25%.").replace("at 08:00.", "at 09:00.")
    result = _diff(prior, current)
    severities = {c["severity"] for c in result["changes"]}
    assert "administrative" in severities and "material" in severities
    assert all("Appendix" not in c["locator"] for c in result["citations"])


# ---------------------------------------------------------- interpretation

def test_change_is_reported_as_a_whole_statement_not_a_dangling_fragment():
    # The real regression: this edit used to be quoted as "[was: 10% if the
    # issuing company is UK incorporated and a minimum free float of 25% if it
    # is non-UK incorporated. However, a] [now: 10%. Please note: A]" - cut on
    # a dangling "a"/"A" because context was a fixed eight-word window.
    prior = (
        "6.4 Investability weightings\n"
        "6.4.1 A security must have a minimum free float of 10% if the issuing company is "
        "UK incorporated and a minimum free float of 25% if it is non-UK incorporated. "
        "However, a new security may be initially included at the review."
    )
    current = (
        "6.4 Investability weightings\n"
        "6.4.1 A security must have a minimum free float of 10%. "
        "However, a new security may be initially included at the review."
    )
    changes = _diff(prior, current)["changes"]
    assert len(changes) == 1
    change = changes[0]
    assert change["before"].endswith("non-UK incorporated.")
    assert change["after"].endswith("free float of 10%.")
    assert not change["before"].endswith("However, a")


def test_threshold_change_records_both_stated_figures():
    change = _diff(
        "6.4 Investability weightings\n6.4.1 The minimum free float is 25%.",
        "6.4 Investability weightings\n6.4.1 The minimum free float is 10%.",
    )["changes"][0]
    assert change["kind"] == "threshold"
    assert change["severity"] == "material"
    assert change["values_before"] == ["25%"]
    assert change["values_after"] == ["10%"]
    assert "25% → 10%" in change["severity_reason"]


def test_renumbering_is_administrative_not_a_threshold_move():
    # "1.4 IOSCO" becoming "1.3 IOSCO" is the document being renumbered.
    # Reading it as "the threshold moved from 1.4 to 1.3" is exactly the
    # confident nonsense the severity rules exist to prevent.
    changes = _diff(
        "1.4 IOSCO\n1.4.1 FTSE considers that the index series meets the IOSCO principles.",
        "1.3 IOSCO\n1.3.1 FTSE considers that the index series meets the IOSCO principles.",
    )["changes"]
    # Two statements move: the heading and the rule beneath it. Both are the
    # document being renumbered, and neither is something to act on.
    assert changes
    assert all(c["severity"] == "administrative" and c["kind"] == "apparatus" for c in changes)
    assert any("renumbered" in c["severity_reason"] for c in changes)
    assert any("numbering" in c["severity_reason"] for c in changes)


def test_removing_a_condition_is_material_even_with_no_figure_change():
    change = _diff(
        "5 Nationality\n5.1.2 If a company is UK incorporated, FTSE will allocate UK nationality provided it has a sole listing.",
        "5 Nationality\n5.1.2 If a company is UK incorporated, FTSE will allocate UK nationality.",
    )["changes"][0]
    assert change["severity"] == "material"
    assert change["kind"] == "requirement_removed"


def test_pure_rewording_is_clarifying_not_material():
    change = _diff(
        "8.3 Index reviews\n8.3.1 Companies which are large enough shall be included in the index.",
        "8.3 Index reviews\n8.3.1 Companies that are large enough shall be included in the index.",
    )["changes"][0]
    assert change["severity"] == "clarifying"
    assert change["kind"] == "rewording"


def test_case_and_punctuation_drift_is_not_reported_as_a_change():
    # PDF extraction recases headings and gains commas at line wraps between
    # versions; neither is something anyone needs to review.
    result = _diff(
        "6.4 Investability Weightings\n6.4.1 The minimum free float is 10%.",
        "6.4 Investability weightings\n6.4.1 The minimum free float is 10%,",
    )
    assert result["changed"] is False
    assert result["changes"] == []


def test_relocated_statement_is_reported_as_a_move_not_two_unrelated_edits():
    prior = (
        "8.3 Index reviews\n"
        "8.3.1 The FTSE Fledgling will consist of those companies too small for the FTSE SmallCap.\n"
        "8.4 Fast entry\n"
        "8.4.1 A security may be added between reviews."
    )
    current = (
        "8.3 Index reviews\n"
        "8.3.1 A security may be added between reviews.\n"
        "8.4 Fast entry\n"
        "8.4.1 The FTSE Fledgling will consist of those companies too small for the FTSE SmallCap."
    )
    changes = _diff(prior, current)["changes"]
    assert changes, "a relocation is still reported - it is not silently dropped"
    assert all(c["kind"] == "relocation" for c in changes)
    assert all(c["severity"] == "administrative" for c in changes)


def test_section_label_uses_the_current_versions_own_wording():
    # The prior version prints "5.0 Nationality", the current one "5
    # Nationality". Listing both in one summary reads as two sections.
    prior = "5.0 Nationality\n5.1.3 A non-UK company must have a minimum free float of 25%."
    current = "5 Nationality\n5.1.3 A non-UK company must have a minimum free float of 10%."
    change = _diff(prior, current)["changes"][0]
    assert change["section"] == "5 Nationality"


def test_same_figure_across_sections_is_grouped_into_one_theme():
    prior = (
        "4.1 Eligible securities\n"
        "4.1.1 Securities traded on the exchange are eligible for inclusion.\n"
        "6.4 Investability weightings\n"
        "6.4.1 A security must have a minimum free float of 25%."
    )
    current = (
        "4.1 Eligible securities\n"
        "4.1.1 Securities traded on the exchange and having a minimum free float of 10% are eligible for inclusion.\n"
        "6.4 Investability weightings\n"
        "6.4.1 A security must have a minimum free float of 10%."
    )
    changes = _diff(prior, current)["changes"]
    themed = [c for c in changes if c["theme_id"] is not None]
    assert len(themed) == 2
    assert len({c["theme_id"] for c in themed}) == 1
    assert "10%" in themed[0]["theme"]
    assert {c["section"] for c in themed} == {"4.1 Eligible securities", "6.4 Investability weightings"}


def test_one_edit_spanning_several_word_opcodes_is_reported_once():
    # Word-level diffing re-anchors on whichever words survive an edit, so
    # this rewrite came back as several spans that each started and ended
    # mid-clause. Aligning whole statements makes it one row.
    prior = (
        "6.4 Investability weightings\n"
        "6.4.1 A security must have a minimum free float of 10% if UK incorporated "
        "and a minimum free float of 25% if it is non-UK incorporated."
    )
    current = (
        "6.4 Investability weightings\n"
        "6.4.1 A security must have a minimum free float of 10% in all cases."
    )
    prior_map, current_map = _document_map(prior), _document_map(current)
    assert len(_blocks(prior_map, current_map)) == 1
    redline = _redline(_diff(prior, current)["changes"][0])
    assert "[-" in redline and "[+" in redline


def test_summary_states_the_severity_mix():
    prior = (
        "6.4 Investability weightings\n"
        "6.4.1 A security must have a minimum free float of 25%.\n"
        "8.3 Index reviews\n"
        "8.3.1 Companies which are large enough shall be included."
    )
    current = (
        "6.4 Investability weightings\n"
        "6.4.1 A security must have a minimum free float of 10%.\n"
        "8.3 Index reviews\n"
        "8.3.1 Companies that are large enough shall be included."
    )
    summary = _diff(prior, current)["summary"]
    assert "1 material" in summary and "1 clarifying" in summary


def test_no_prior_version_reports_new_content_without_inventing_changes():
    result = watcher({"document_text": "A notice with no prior version.", "document_path": "n.pdf"})
    assert result["diff_result"]["changed"] is True
    assert result["diff_result"]["changes"] == []
    assert result["diff_result"]["citations"] == []


def test_citation_quote_reassembles_both_versions_verbatim():
    # The unchanged words between two edits belong to both sides. Dropping
    # them produced a "before" sentence neither document contains, in the one
    # field whose purpose is to be checkable against the source.
    prior = (
        "6.4 Investability weightings\n"
        "6.4.1 A new company may be included with a free float below the above parameters "
        "where the free float is expected to meet the minimum requirements within 12 months."
    )
    current = (
        "6.4 Investability weightings\n"
        "6.4.1 A new security may be included with a free float below 10% "
        "where the free float is expected to meet the minimum requirements within 12 months."
    )
    quote = _diff(prior, current)["citations"][0]["quote"]
    was = quote.split("[was: ")[1].split("] [now: ")[0]
    now = quote.split("] [now: ")[1].rstrip("]")
    assert "company may be included with a free float below the above parameters" in was
    assert "security may be included with a free float below 10%" in now


def test_heading_recasing_is_administrative_not_clarifying():
    # Four consecutive rows of "12.0 Announcing Changes" -> "12. Announcing
    # changes" crowded real rewordings out of the clarifying bucket. Retitling
    # is housekeeping on the document, not a change to what it requires.
    changes = _diff(
        "12.0 Announcing Changes\n12.1.1 Changes are announced on the website.",
        "12. Announcing changes\n12.1.1 Changes are announced on the website.",
    )["changes"]
    assert changes
    assert all(c["severity"] == "administrative" for c in changes)


def test_a_heading_whose_stated_figure_moves_is_still_material():
    # The heading rule must not swallow a real threshold restated in a title.
    change = _diff(
        "6.4 Minimum free float of 25%\n6.4.1 The screen applies at each review.",
        "6.4 Minimum free float of 10%\n6.4.1 The screen applies at each review.",
    )["changes"][0]
    assert change["severity"] == "material"
    assert change["kind"] == "threshold"
