"""Watcher node: ingest a provider document and diff against a prior version.

Deterministic text diffing, not an LLM asked to spot changes - see
BRIEF.md's Architecture section.

Real ground rules PDFs re-print page footers ("FTSE Russell", "16 of 36")
and headers on every page; that boilerplate is stripped before diffing.
Diffing happens at the WORD level, not the line level: PDF text extraction
line-wraps according to each version's own page layout, so a single
sentence being shortened shifts every subsequent line's wrap point for the
rest of the paragraph, producing a giant spurious line-diff block that
buries the actual change. Word streams don't have this problem - unrelated
line-wrapping never touches word order, so a genuine change (a threshold
"25%" -> "10%") stays isolated to a short, precisely-located span instead
of dragging in a whole paragraph's worth of noise.
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher

from index_copilot.graph.state import DiffResult, GraphState, SourceCitation

_BOILERPLATE_PATTERNS = [
    re.compile(r"^\d+\s+of\s+\d+$", re.IGNORECASE),
    re.compile(r"^FTSE Russell$", re.IGNORECASE),
    re.compile(r"^FTSE\s.*,\s*v[\d.]+,\s*\w+\s+\d{4}$", re.IGNORECASE),  # running header
]

MAX_CITATIONS = 6
MAX_QUOTE_CHARS = 300
CONTEXT_WORDS = 8

_PERCENT_PATTERN = re.compile(r"\d+(\.\d+)?\s*%")
_DIGIT_PATTERN = re.compile(r"\d")


def _normalize_words(text: str) -> list[str]:
    lines = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if any(pattern.match(stripped) for pattern in _BOILERPLATE_PATTERNS):
            continue
        lines.append(stripped)
    return " ".join(lines).split()


_ALNUM_ONLY = re.compile(r"[^a-z0-9]+")


def _is_punctuation_only_change(core_before: str, core_after: str) -> bool:
    """True if the two spans are identical once punctuation/whitespace is
    stripped - e.g. "50%," vs "50%". These are PDF-reflow artifacts, not
    content changes, and being short they'd otherwise win the "smallest
    precise edit" ranking below by pure accident of size."""
    before_alnum = _ALNUM_ONLY.sub("", core_before.lower())
    after_alnum = _ALNUM_ONLY.sub("", core_after.lower())
    return before_alnum == after_alnum


def _diff_citations(prior_words: list[str], current_words: list[str], document_path: str) -> list[SourceCitation]:
    matcher = SequenceMatcher(a=prior_words, b=current_words, autojunk=False)
    blocks = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        core_before = " ".join(prior_words[i1:i2])
        core_after = " ".join(current_words[j1:j2])
        if tag == "replace" and _is_punctuation_only_change(core_before, core_after):
            continue
        core_size = len(core_before) + len(core_after)
        before_ctx = " ".join(prior_words[max(0, i1 - CONTEXT_WORDS):i1])
        after_ctx = " ".join(current_words[j2:j2 + CONTEXT_WORDS])
        blocks.append((core_size, tag, i1, j1, core_before, core_after, before_ctx, after_ctx))

    # Rank precise numeric edits (a threshold or percentage changing) ahead
    # of large reformatted blocks. In a methodology document the single
    # most substantive change is often a short "25% -> 10%"-style edit;
    # ranking purely by span size would surface the largest reflowed
    # paragraph instead, which usually carries no real content change.
    def _priority(block):
        core_size, _tag, _i1, _j1, core_before, core_after, _bc, _ac = block
        combined = f"{core_before} {core_after}"
        if _PERCENT_PATTERN.search(combined) and core_size < 200:
            return (0, core_size)
        if _DIGIT_PATTERN.search(combined) and core_size < 120:
            return (1, core_size)
        return (2, -core_size)

    blocks.sort(key=_priority)

    citations: list[SourceCitation] = []
    for _core_size, tag, i1, j1, core_before, core_after, before_ctx, after_ctx in blocks[:MAX_CITATIONS]:
        if tag == "insert":
            quote = f"...{before_ctx} [added: {core_after}] {after_ctx}..."
            locator = f"new text near word {j1}"
        elif tag == "delete":
            quote = f"...{before_ctx} [removed: {core_before}] {after_ctx}..."
            locator = f"removed text near prior-version word {i1}"
        else:  # replace
            quote = f"...{before_ctx} [was: {core_before}] [now: {core_after}] {after_ctx}..."
            locator = f"changed text near word {j1}"

        citations.append(
            SourceCitation(
                document=document_path,
                locator=locator,
                quote=quote[:MAX_QUOTE_CHARS],
            )
        )

    return citations


def watcher(state: GraphState) -> GraphState:
    document_text = state.get("document_text", "")
    prior_text = state.get("prior_document_text")
    document_path = state.get("document_path", "current document")

    if not document_text:
        return {
            **state,
            "diff_result": DiffResult(
                changed=False,
                summary="No document text provided - nothing to diff.",
                citations=[],
            ),
        }

    if not prior_text:
        return {
            **state,
            "diff_result": DiffResult(
                changed=True,
                summary=(
                    "No prior version supplied; treating full document as "
                    "new content rather than diffing."
                ),
                citations=[],
            ),
        }

    prior_words = _normalize_words(prior_text)
    current_words = _normalize_words(document_text)
    citations = _diff_citations(prior_words, current_words, document_path)

    if not citations:
        return {
            **state,
            "diff_result": DiffResult(
                changed=False,
                summary="No textual differences found after stripping page headers/footers.",
                citations=[],
            ),
        }

    return {
        **state,
        "diff_result": DiffResult(
            changed=True,
            summary=(
                f"{len(citations)} substantive change block(s) found after normalizing "
                "page headers/footers (see citations for the actual before/after text)."
            ),
            citations=citations,
        ),
    }
