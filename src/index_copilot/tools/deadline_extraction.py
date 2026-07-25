"""Deterministic deadline extraction.

BRIEF.md is explicit: "Deadline extraction is parsed from the document, not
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
needed it, not preemptively - see `docs/03-evaluation-report.md`.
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
        "will take effect",
        "shall take effect",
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


def extract_deadline_sentence(text: str, context_hint: str = "") -> str | None:
    """Return the sentence mentioning an effective-date keyword that's most
    relevant to `context_hint` (typically the diff's changed-text excerpt),
    verbatim and whitespace-collapsed. Returns None if no such sentence
    exists, or - when multiple candidates exist and a hint was given - if
    none of them share any real vocabulary with the hint (safer to report
    "not found" than to guess among unrelated candidates).

    Word-boundary matching, not substring - "ineffective" must not match
    "effective". Collapses all whitespace (including newlines) before
    splitting into sentences: PDF text extraction inserts a line break
    wherever a line visually wrapped, not at sentence boundaries, so
    splitting on newlines would cut sentences mid-way."""
    if not text:
        return None

    collapsed = " ".join(text.split())

    candidates = []
    for sentence in _SENTENCE_SPLIT.split(collapsed):
        sentence = sentence.strip()
        if not sentence:
            continue
        lowered = sentence.lower()
        if any(pattern.search(lowered) for pattern in _KEYWORD_PATTERNS):
            candidates.append(sentence)

    if not candidates:
        return None
    if len(candidates) == 1 or not context_hint:
        return candidates[0]

    hint_words = _content_words(context_hint)
    if not hint_words:
        return candidates[0]

    scored = [(len(_content_words(c) & hint_words), c) for c in candidates]
    best_score, best_sentence = max(scored, key=lambda pair: pair[0])
    if best_score == 0:
        return None
    return best_sentence
