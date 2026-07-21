"""Shared plain-keyword relevance scoring - no embeddings, no network call.

Used by deadline_extraction.py (find the deadline sentence actually about
the diffed change) and feedback_log.py (find past decisions actually about
a similar document). Both need "does this text share real topical
vocabulary with that text," and both hit the identical bug independently:
generic near-universal words in this corpus ("index", "ftse", "notice",
"document") outscore genuinely distinctive words ("free float",
"nationality") purely by being common, not by being relevant. One shared
stopword list and scoring function, fixed once instead of twice.
"""

from __future__ import annotations

import re

_WORD = re.compile(r"[a-z0-9]+")

STOPWORDS = {
    # Generic English function words.
    "the", "a", "an", "is", "are", "was", "were", "be", "been", "being",
    "of", "to", "in", "on", "at", "for", "and", "or", "if", "will", "this",
    "that", "it", "its", "as", "by", "with", "from", "following", "such",
    "any", "may", "has", "have", "had", "not", "no", "so", "than", "then",
    # Domain-generic terms: near-universal in this corpus regardless of
    # topic (an index-methodology document mentions "index"/"ftse" in
    # almost every sentence; a change record mentions "notice"/"document"
    # in almost every entry), so matching on these alone is not evidence of
    # real topical relevance - confirmed live in both callers.
    "index", "indices", "ftse", "russell", "series", "company", "companies",
    "rule", "rules", "section", "uk", "notice", "notices", "document",
    "documents", "concerns", "concerning", "provider", "regarding",
}


def content_words(text: str) -> set[str]:
    return {w for w in _WORD.findall(text.lower()) if w not in STOPWORDS and len(w) > 2}
