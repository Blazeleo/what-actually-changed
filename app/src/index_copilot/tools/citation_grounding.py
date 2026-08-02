"""Does a citation's quote actually appear in the document it names?

`citation_integrity` in `scripts/run_eval.py` checks that a citation's
document/locator/quote fields are non-empty strings. That check passed on
`document: "corpus/provider_docs/"` (a directory, not a file) and
`locator: "N/A"` - both non-empty, both fabricated. A metric that checks
structure but not grounding will pass a hallucinated-but-well-formed
citation, which is the one failure mode a cited memo exists to prevent.

This module is the grounding half: resolve the named document to real text,
then check the quote reconstructs against it.

Two things make that harder than a substring test, and both are handled
explicitly rather than by loosening the check until it passes:

1. **Quotes are rendered, not raw.** `_display_quote` in
   `nodes/impact_mapper.py` strips Markdown emphasis, collapses whitespace,
   and cuts at a sentence boundary with a "…" marker. The same
   normalization is applied to both sides here before comparing.
2. **Diff citations carry two documents.** The watcher emits redlines as
   `[was: <prior text>] [now: <current text>]`. The `was` half is by
   definition *absent* from the current document - checking it against the
   current document would fail every correct diff citation. Each half is
   checked against the version it came from.

Shingle coverage, not fuzzy similarity, is the fallback when an exact
substring match fails. A quote that was truncated or lightly re-rendered
keeps nearly all of its consecutive word-runs; a fabricated one keeps
almost none. Similarity scores blur that distinction, so they aren't used.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

_EMPHASIS = re.compile(r"(\*\*|__|\*|_|`)")
# Both elision markers this project has used: the current "…" and the older
# "...". Leading/trailing only - a "..." inside a quote may be the source's
# own punctuation.
_ELISION = re.compile(r"^\s*(?:…|\.\.\.)|(?:…|\.\.\.)\s*$")

# The redline notation the watcher emits, e.g. "[was: 25%.] [now: 10%.]".
# "removed"/"added" are the older spelling of the same thing, kept so this
# metric can be applied retrospectively to runs from earlier code versions.
_REDLINE = re.compile(r"\[(was|now|removed|added):\s*(.*?)\]", re.DOTALL)
_PRIOR_SIDES = {"was", "removed"}

# "Constituent Eligibility Screening (SOP-001)" -> the SOP-001 file. Built by
# _readable_doc_label in tools/vector_store.py from the file's own H1.
_LABELLED_CODE = re.compile(r"^(.*?)\s*\(([A-Z]{2,}-\d+)\)\s*$")

# The label format used before the readable-names fix, e.g. a bare "SOP-001".
# Resolving it matters for honesty, not compatibility: scoring an old run's
# correct citation as fabricated purely because the label format changed
# would manufacture a before/after improvement that never happened.
_BARE_CODE = re.compile(r"^([A-Z]{2,}-\d+)$")

_H1 = re.compile(r"^#\s+(.*)$", re.MULTILINE)

# A quote shorter than this can't be shingled meaningfully, so it is judged
# on exact containment alone.
_SHINGLE = 8

# Fraction of a quote's shingles that must appear in the source for the quote
# to count as grounded-but-re-rendered rather than fabricated. Set high on
# purpose: the failure this metric exists to catch is invention, and a real
# excerpt that has only been truncated retains far more than this.
_COVERAGE_FLOOR = 0.8


@dataclass
class GroundingResult:
    grounded: bool
    reason: str
    # "exact" | "shingled" | "unresolved_document" | "not_found" | "empty"
    kind: str


def _normalize_uncached(text: str) -> str:
    cleaned = _EMPHASIS.sub("", text or "")
    cleaned = _ELISION.sub(" ", cleaned)
    return " ".join(cleaned.split()).lower()


# Source documents are normalized once per fragment otherwise, and a source
# here is a whole 36- or 85-page PDF. Left uncached, scoring one eval run
# spent longer normalizing the same two documents several hundred times than
# the pipeline spent generating the output being scored.
@lru_cache(maxsize=32)
def _normalize_source(text: str) -> str:
    return _normalize_uncached(text)


def normalize(text: str) -> str:
    """Comparable form: emphasis stripped, elision markers dropped,
    whitespace collapsed, lowercased.

    Deliberately does NOT strip punctuation. "10%" vs "10" is exactly the
    kind of difference this metric should notice.
    """
    return _normalize_uncached(text)


def split_quote(quote: str) -> list[tuple[str, str]]:
    """Split a citation quote into (fragment, side) pairs.

    side is "prior" for `[was: …]`, "current" for `[now: …]`, and "either"
    for the surrounding context text, which is unchanged between versions
    and so may legitimately appear in one or both.
    """
    fragments: list[tuple[str, str]] = []
    cursor = 0
    for match in _REDLINE.finditer(quote or ""):
        context = quote[cursor : match.start()]
        if context.strip():
            fragments.append((context, "either"))
        side = "prior" if match.group(1) in _PRIOR_SIDES else "current"
        if match.group(2).strip():
            fragments.append((match.group(2), side))
        cursor = match.end()

    tail = (quote or "")[cursor:]
    if tail.strip():
        fragments.append((tail, "either"))
    return fragments


def resolve_document(label: str, root: Path) -> Path | None:
    """Map a citation's `document` field to a real file, or None.

    None is a *result*, not an error: a citation naming something that
    cannot be resolved to a document is precisely the fabricated citation
    this metric is looking for.
    """
    if not label or not label.strip():
        return None

    candidate = root / label.strip()
    if candidate.is_file():
        return candidate
    # A directory ("corpus/provider_docs/") is the real observed failure -
    # it resolves as a path but names no document.
    if candidate.is_dir():
        return None

    # Internal documents are labelled from their own H1 by
    # _readable_doc_label in tools/vector_store.py, in two shapes: "Title
    # (SOP-001)" where the heading carries a document code, and the bare
    # heading text otherwise ("Index Register - Fenwick Street Fund
    # Management (fictional)"). Both have to resolve, or a real citation to
    # the register scores as fabricated.
    wanted = normalize(label)
    code_match = _LABELLED_CODE.match(label.strip()) or _BARE_CODE.match(label.strip())
    code = code_match.group(code_match.re.groups).lower() if code_match else None

    for path in sorted((root / "corpus/internal_ops").glob("*.md")):
        heading = _H1.search(path.read_text())
        if not heading:
            continue
        heading_text = normalize(heading.group(1))
        if code and code in heading_text:
            return path
        # A label that is a prefix of the document's own heading is the same
        # document under an earlier labelling convention ("Index Register -
        # Fenwick Street Fund Management" vs "... (fictional)"). Bounded to
        # real headings, so it cannot rescue an invented document name.
        if not code and (heading_text == wanted or heading_text.startswith(wanted)):
            return path
    return None


@lru_cache(maxsize=32)
def _source_shingles(source: str) -> frozenset[str]:
    """Every _SHINGLE-word run in a source, built once per document.

    Scanning the source per shingle instead is quadratic in document size,
    which on the flagship PDFs is the difference between a metric that runs
    inside the eval and one that doubles its wall time.
    """
    words = source.split()
    return frozenset(" ".join(words[i : i + _SHINGLE]) for i in range(len(words) - _SHINGLE + 1))


def _shingle_coverage(fragment: str, source: str) -> float:
    words = fragment.split()
    if len(words) < _SHINGLE:
        return 0.0
    available = _source_shingles(source)
    hits = sum(
        1 for i in range(len(words) - _SHINGLE + 1) if " ".join(words[i : i + _SHINGLE]) in available
    )
    return hits / (len(words) - _SHINGLE + 1)


def check_fragment(fragment: str, sources: list[str]) -> tuple[bool, str]:
    """Is this fragment present in any of the candidate source texts?"""
    needle = normalize(fragment)
    if not needle:
        return True, "empty"
    haystacks = [_normalize_source(s) for s in sources if s]
    if not haystacks:
        return False, "unresolved_document"

    if any(needle in hay for hay in haystacks):
        return True, "exact"

    best = max((_shingle_coverage(needle, hay) for hay in haystacks), default=0.0)
    if best >= _COVERAGE_FLOOR:
        return True, "shingled"
    return False, "not_found"


def check_citation(
    citation: dict,
    root: Path,
    load_text,
    current_label: str | None = None,
    current_text: str | None = None,
    prior_text: str | None = None,
) -> GroundingResult:
    """Check one citation. `load_text` maps a Path to its extracted text
    (injected so callers can cache PDF extraction, which is slow).

    `current_label`/`current_text` let a caller supply the document under
    review directly - needed for notice cases, whose text lives in the eval
    case file rather than on disk under the label the citation uses
    ("notice:fast_entry_trading_currency_2025").

    A citation whose document resolves to neither a file nor the document
    under review is ungrounded, full stop. Falling back to "check it against
    whatever text we do have" would let a citation naming one document be
    validated by the contents of another - which is the fabrication this
    metric exists to detect, not a tolerance to build in.
    """
    quote = citation.get("quote") or ""
    label = citation.get("document") or ""

    path = resolve_document(label, root)
    if path is not None:
        cited_text = load_text(path)
    elif current_label and label.strip() == current_label.strip():
        cited_text = current_text
    else:
        return GroundingResult(False, f"document not resolvable: {label!r}", "unresolved_document")

    if not cited_text:
        return GroundingResult(False, f"document resolved but unreadable: {label!r}", "unresolved_document")

    fragments = split_quote(quote)
    # Context is only allowed to match the prior version when it is context
    # *around a redline* - unchanged text spanning both versions. A quote
    # carrying no redline markers has no such excuse: if it names the current
    # document but only appears in the prior one, it is quoting deleted text
    # as though it were current, and that is a defect worth failing on.
    has_redline = any(side != "either" for _, side in fragments)

    for fragment, side in fragments:
        if side == "prior":
            # The "was" half of a redline is by definition absent from the
            # current version - check it against the version it came from.
            sources = [prior_text] if prior_text else []
        elif side == "current":
            sources = [cited_text]
        elif has_redline:
            sources = [t for t in (cited_text, prior_text) if t]
        else:
            sources = [cited_text]

        ok, kind = check_fragment(fragment, sources)
        if not ok:
            excerpt = " ".join(fragment.split())[:80]
            return GroundingResult(False, f"{kind}: {excerpt!r} not in {label}", kind)

    return GroundingResult(True, "all fragments reconstruct against their source", "exact")
