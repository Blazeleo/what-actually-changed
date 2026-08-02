"""Analyst feedback log - Phase 7 (Adaptive Behavior), deliberately minimal.

docs/design/brief.md: "analyst sign-off/rejection at the interrupt node feeds back into
future applicability screening; keep this simple and honestly scoped, do
not oversell it." This is not a learning system - nothing here trains a
model or updates weights. Every completed sign-off is appended to a JSONL
log; a future run's applicability_screen surfaces whichever past decisions
are topically closest to the current document (plain keyword overlap via
tools/text_relevance.py, shared with deadline_extraction.py's relevance
scoring - no new dependency, no embeddings call, so this stays free and
instant even though it's cruder than real semantic search). The LLM sees
this as extra context, not as a rule to follow; it is not told to imitate
past decisions, only to be aware of them.

`relevant_past_decisions` ranks primarily by keyword overlap (relevance);
at equal overlap, a rejected/corrected past decision is surfaced ahead of
a routine approval, since a correction is the rarer signal worth the LLM's
attention. Still no rule changes and no ranking override on relevance
itself - see that function's docstring for the exact tie-break logic.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

from index_copilot.tools.text_relevance import content_words as _content_words

LOG_PATH = Path(__file__).resolve().parents[3] / "data/feedback_log.jsonl"


def record_decision(
    *,
    document_text: str,
    applicability_reasoning: str,
    matched_funds: list[str],
    memo_summary: str,
    decision: str,
) -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "timestamp": time.time(),
        # Whitespace-collapsed so the stored excerpt is readable text rather
        # than a wall of PDF-extraction "\n \n" noise. Length kept (not
        # shortened) because relevant_past_decisions matches on this
        # excerpt's content words - trimming it would cost recall signal.
        "document_excerpt": " ".join(document_text.split())[:800],
        "applicability_reasoning": applicability_reasoning,
        "matched_funds": matched_funds,
        "memo_summary": memo_summary,
        "decision": decision,
    }
    with LOG_PATH.open("a") as f:
        f.write(json.dumps(entry) + "\n")


MIN_OVERLAP = 2
"""Require at least two shared content words, not one. A single shared
word is too easy to hit by accident on generic-but-not-stopworded terms
("ground" from "Ground Rules," which every FTSE Russell product's
documents share regardless of which index they're about) - confirmed live
against the real feedback log, where a UK free-float decision was recalled
for an unrelated FTSE China A50 document purely on "ground" overlap.
Two words cuts single-accidental-word noise; it does not eliminate the
deeper issue below."""


def relevant_past_decisions(document_text: str, limit: int = 3) -> list[dict]:
    """Past log entries whose document excerpt shares real vocabulary with
    `document_text`, most-overlapping first. Empty if the log doesn't exist
    yet or nothing overlaps - a cold start is expected and not an error.

    Known limitation, left as-is per docs/design/brief.md's "keep this simple"
    instruction rather than engineered around: `document_excerpt` is
    whatever the first ~800 characters of the source document are. For a
    short notice that's the actual content; for a long ground rules PDF
    it's often still cover-page/table-of-contents boilerplate, which is a
    weak basis for relevance matching no matter how the stopword list is
    tuned. A real fix would need content-aware excerpting (e.g. skip to the
    first heading past the TOC), which is exactly the kind of scope this
    Phase 7 feature is deliberately not taking on."""
    if not LOG_PATH.exists():
        return []

    query_words = _content_words(document_text[:2000])
    if not query_words:
        return []

    scored = []
    for line in LOG_PATH.read_text().splitlines():
        line = line.strip()
        if not line:
            continue
        entry = json.loads(line)
        overlap = len(_content_words(entry["document_excerpt"]) & query_words)
        if overlap >= MIN_OVERLAP:
            was_rejected = entry.get("decision") not in ("approved", None)
            scored.append((overlap, was_rejected, entry))

    # Relevance (overlap) still decides the ranking; a rejected/corrected
    # past decision only breaks ties at equal overlap. A rejection is the
    # rarer, higher-signal case - it means the model's default reasoning
    # was wrong on a topically similar document - so it's worth surfacing
    # ahead of a routine approval when both are equally relevant, but not
    # worth ever outranking a more topically relevant approval.
    scored.sort(key=lambda triple: (triple[0], triple[1]), reverse=True)
    return [entry for _overlap, _was_rejected, entry in scored[:limit]]
