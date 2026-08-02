"""Deterministic deadline extraction.

docs/design/brief.md is explicit: "Deadline extraction is parsed from the document, not
LLM-estimated." This module is regex/keyword-based on purpose - the LLM in
memo_drafter is given whatever this returns as a fact, not asked to produce
it itself.

Deliberately simple: real provider documents state effective dates in
prose ("effective at the close of business on Friday, 20 March 2026",
"Starting from the June 2026 index review..."), not a structured field, so
this returns the whole sentence verbatim rather than trying to normalize it
into a date object. A human reads the sentence; that's the point.

A full ground rules document typically contains several unrelated
"effective"-type sentences (standing procedural clauses about corporate
actions, nationality reassignment timing, etc.) that have nothing to do
with whatever specific change is being evaluated. Taking the first match in
reading order picks up whichever boilerplate clause happens to appear
earliest - confirmed live against the real FTSE UK Index Series ground
rules, where the first "effective" sentence in the document is a generic
nationality-reassignment clause with no connection to the free-float change
being evaluated. `context_hint` (typically the diff's changed-text excerpt)
lets the caller ask for the candidate that's actually about the same
subject; with no relevant candidate, this returns None rather than
asserting an unrelated sentence as if it were authoritative - an admitted
"not found" is safer than a wrong-but-confident answer.

Known brittleness: this is a fixed keyword list, not a date parser or NLP
model - it will miss any real effective-date phrasing not in
`_KEYWORD_PATTERNS` (e.g. "as of <date>" on its own, without an
accompanying "effective"/"deadline" word, is not currently matched, since
"as of" alone appears too often in unrelated boilerplate to add safely
without a lot more candidate sentences to filter through `context_hint`).
Each phrasing currently in the list was added because a real eval case
needed it, not preemptively - see `5-evaluation-report.md`.
"""

from __future__ import annotations

import re

from index_copilot.tools.text_relevance import content_words as _content_words

_KEYWORD_PATTERNS = [
    re.compile(rf"\b{phrase}\b")
    for phrase in (
        "effective",
        "with effect from",
        "with immediate effect",
        "starting from",
        "deadline",
        # Bare "take effect" subsumes "will/shall take effect", which were
        # listed separately until 2026-08-02. Found by running the demo on the
        # real quarterly-review press release instead of its hand-transcribed
        # copy: the source says "...will be implemented at the close of
        # business on Friday, 20 March 2026 and take effect from the start of
        # trading on Monday, 23 March 2026", and every prior pattern required
        # an auxiliary ("will"/"shall") or a conjugated form ("took"/"takes").
        # The transcription in evals/test_set/cases.json says "took effect",
        # so the eval never exercised the real phrasing.
        "take effect",
        "took effect",
        "takes effect",
        "came into effect",
        "comes into effect",
        "no later than",
        "commencing",
        "applicable from",
    )
]

_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")

# A blank line is a block boundary, not a visual line wrap. PDF extraction
# emits a single newline wherever a line wrapped, which is why single
# newlines are collapsed rather than split on (see extract_deadline_sentence).
# HTML extraction emits a blank line between block elements, and table cells
# carry no sentence punctuation at all - so without this, the March 2026
# quarterly review's constituent tables merged into the sentence that follows
# them, and the extracted "deadline" came back as 531 characters of flattened
# table ending in the real date. Found 2026-08-02 by running the demo against
# the real .html instead of its hand-cleaned copy.
_BLOCK_SPLIT = re.compile(r"\n\s*\n")


def _sentences(text: str) -> list[str]:
    """Split into sentences, treating blank lines as hard boundaries and
    collapsing whitespace within each block."""
    out: list[str] = []
    for block in _BLOCK_SPLIT.split(text or ""):
        collapsed = " ".join(block.split())
        if not collapsed:
            continue
        out.extend(s.strip() for s in _SENTENCE_SPLIT.split(collapsed) if s.strip())
    return out

# A deadline has to say *when*. Keyword presence alone is not enough: the
# real FTSE ground rules contain "...due to be implemented on the review
# effective date will not be included within the calculation", which matches
# "effective", shares most of its vocabulary with a free-float change hint,
# and is therefore the top-scoring candidate for that change - while being a
# carve-out clause, not a deadline. Reported live from the flagship demo run
# (2026-07-26) under the heading "Deadline (extracted, not estimated)", which
# is exactly the wrong-but-confident answer this module's docstring promises
# to avoid.
#
# Requiring a date expression is the general form of the fix: every real
# effective-date sentence in the eval set names a month and/or year ("June
# 2026", "20 March 2026", "September 2025"), and no carve-out clause does,
# because a carve-out refers to a date rather than stating one.
_MONTHS = (
    "january|february|march|april|may|june|july|august|september|october|"
    "november|december|jan|feb|mar|apr|jun|jul|aug|sep|sept|oct|nov|dec"
)
_DATE_PATTERNS = [
    re.compile(rf"\b({_MONTHS})\b"),
    re.compile(r"\b(19|20)\d{2}\b"),
    re.compile(r"\bq[1-4]\b"),
    # Relative deadlines are real deadlines: "no later than 5 business days
    # before the review" states a when without naming a date.
    re.compile(r"\b\d+\s+(business\s+|calendar\s+)?(day|week|month|year)s?\b"),
    # Self-dating: "with immediate effect" needs no date to be actionable.
    re.compile(r"\b(with )?immediate effect\b"),
    re.compile(r"\bimmediately\b"),
]

# Sentences that mention a date but are excluding something from scope rather
# than announcing when it starts. Checked independently of the date rule,
# since a carve-out is free to cite a date.
_EXCLUSION_PATTERNS = [
    re.compile(pattern)
    for pattern in (
        r"for the avoidance of doubt",
        r"will not be (included|applied|treated)",
        r"shall not (apply|be included)",
        r"(does|do) not apply",
        r"will not apply",
        r"(are|is) not included",
        r"with the exception of",
    )
]


def _states_a_date(sentence: str) -> bool:
    return any(pattern.search(sentence) for pattern in _DATE_PATTERNS)


def _is_exclusion(sentence: str) -> bool:
    return any(pattern.search(sentence) for pattern in _EXCLUSION_PATTERNS)


# A hint word must appear in no more than this share of the document's
# sentences to count as topical evidence. Structural rather than hand-tuned:
# the rule is "a word spread across the whole document tells you nothing about
# which sentence is about which change", and it degrades toward None (an
# admitted "not found") rather than toward a confident wrong answer.
_MAX_DOCUMENT_SHARE = 0.02


def _distinctive_words(text: str, hint_words: set[str]) -> set[str]:
    """The hint words rare enough in this document to be evidence of topic.

    Short documents (a changelog entry, a press release) have too few sentences
    for a share threshold to mean anything, so every hint word is kept - there
    is no boilerplate to suppress.
    """
    sentences = _sentences(text)
    if len(sentences) < _MIN_SENTENCES_FOR_FREQUENCY:
        return hint_words

    counts: dict[str, int] = {}
    for sentence in sentences:
        for word in _content_words(sentence) & hint_words:
            counts[word] = counts.get(word, 0) + 1

    ceiling = len(sentences) * _MAX_DOCUMENT_SHARE
    return {word for word in hint_words if counts.get(word, 0) <= ceiling}


# Below this, a document is too short for sentence-share to be meaningful.
_MIN_SENTENCES_FOR_FREQUENCY = 50


def extract_deadline_sentence(text: str, context_hint: str = "") -> str | None:
    """Return the sentence mentioning an effective-date keyword that's most
    relevant to `context_hint` (typically the diff's changed-text excerpt),
    verbatim and whitespace-collapsed. Returns None if no such sentence
    exists, or - whenever a hint was given - if no candidate shares any real
    vocabulary with it (safer to report "not found" than to guess).

    A candidate must also state *when*: a date, a relative duration, or an
    immediate-effect phrase. Keyword presence alone admits carve-out clauses
    that merely refer to an effective date, which is how the flagship demo
    once reported "...will not be included within the calculation" under
    "Deadline (extracted, not estimated)".

    The hint check applies regardless of how many candidates survive
    filtering. It used to be skipped when only one did, which contradicted
    this docstring's own promise: a lone unrelated candidate was returned as
    authoritative precisely when there was least evidence for it.

    Word-boundary matching, not substring - "ineffective" must not match
    "effective". Collapses single newlines before splitting into sentences:
    PDF text extraction inserts a line break wherever a line visually
    wrapped, not at sentence boundaries, so splitting on those would cut
    sentences mid-way. Blank lines are the exception and are treated as hard
    boundaries - see `_BLOCK_SPLIT`."""
    if not text:
        return None

    candidates = []
    for sentence in _sentences(text):
        if not sentence:
            continue
        lowered = sentence.lower()
        if not any(pattern.search(lowered) for pattern in _KEYWORD_PATTERNS):
            continue
        # Both filters are deliberately applied before relevance scoring, not
        # after: a carve-out that shares the change's vocabulary outranks the
        # real effective-date sentence, so filtering afterwards would still
        # have surfaced it.
        if not _states_a_date(lowered) or _is_exclusion(lowered):
            continue
        candidates.append(sentence)

    if not candidates:
        return None
    if not context_hint:
        return candidates[0]

    hint_words = _content_words(context_hint)
    if not hint_words:
        return candidates[0]

    # Overlap alone is not evidence. On the real ground rules the winning
    # candidate was a *trading venues* clause sharing exactly {annual, ground,
    # review, trading} with a free-float change - four words, none of them the
    # subject. STOPWORDS already removes the worst offenders ("index", "ftse")
    # but cannot enumerate every methodology-document commonplace.
    #
    # So genericness is derived from the document being read rather than from a
    # list: a word appearing all over this document is not evidence that one
    # sentence is about one change. Note the measured limitation - on a
    # free-float-heavy rules document "float" occurs in 7.9% of sentences,
    # *more* often than "annual" (5.5%), so frequency cannot rank subject above
    # boilerplate. It is only used the safe way: as a floor on what counts as
    # evidence at all, never to pick a winner. The deliberate consequence is
    # that a rules document with no change-specific date returns None, which is
    # what 2-problem-framing.md says the correct answer is.
    distinctive = _distinctive_words(text, hint_words)
    if not distinctive:
        return None

    scored = [(len(_content_words(c) & distinctive), c) for c in candidates]
    best_score, best_sentence = max(scored, key=lambda pair: pair[0])
    if best_score == 0:
        return None
    return best_sentence
