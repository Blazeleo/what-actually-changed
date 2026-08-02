"""Impact mapper node: RAG over the internal ops corpus, then a relevance gate.

Phase 4: real embeddings + retrieval (Chroma, per docs/design/brief.md's stack
decision), replacing the Phase 2 placeholder. Falls back to the old
"always a gap" stub when no OPENAI_API_KEY is configured, same pattern as
the other two LLM-backed nodes - keeps the graph and tests runnable
without a secret.

Relevance gate (5-evaluation-report.md, Limitation 1). Chroma always
returns its closest-k SOP chunks whether or not any of them actually
governs the change - so a genuinely uncovered change (a real gap) used to
come back with a confident SOP-001 citation at cosine distance ~0.72,
indistinguishable in the output from a true match. The report showed a
fixed distance threshold can't separate the two on this corpus (a real
SOP-002 match sat at distance 0.96, worse than the false positives), so
the disambiguation is a judgment, not a number: after retrieval, an LLM
gate (prompts/relevance.py) reads each candidate against what changed and
keeps only the sections whose subject matter actually governs it. The rest
are moved to ImpactResult.screened_out with the gate's reason - visible and
auditable, never silently dropped, never counted as coverage. gap_found is
now driven by "did anything survive the gate", not "did retrieval return
anything". This is the citation-presence-vs-relevance distinction the
evaluation report flagged the pipeline as previously not making.

The query handed to retrieval is built purely from the watcher's diff
citations - what actually changed - not the applicability screen's
reasoning. See _build_query's docstring: mixing scope-matching language in
was tried and confirmed live to hurt retrieval, pulling results toward
chunks that coincidentally share applicability vocabulary instead of the
SOP section whose content actually matches. (The gate, unlike the embedding
query, *is* given the applicability reasoning as background context - it's
a reasoning step, not a similarity match, so richer context helps it rather
than skewing it.)

A real FTSE methodology glossary (corpus/reference/methodology_glossary.md)
is indexed alongside the SOPs and independently queryable (see
tools/vector_store.py, kind="glossary"; also exposed via the MCP
`search_internal_policies` tool) but is deliberately NOT consulted here.
Two attempts at using it for automated gap-detection were built and tested
against the labeled eval set: a shared top-k (regressed a genuinely correct
but weak SOP match by letting glossary content outrank it) and a
kind-filtered "closest side wins" comparison (fixed one gap case but broke
the flagship free-float citation - the glossary's clean definition
out-embedded the real SOP-001 match by a razor-thin margin, 0.6967 vs
0.7088, purely because they cover the same topic in different prose
styles). Neither was a net improvement, so neither shipped - see
5-evaluation-report.md for the full before/after. The glossary
remains real, cited, standalone-useful content; it's just not safe to let
an embedding-distance heuristic decide "is this an SOP match or not" when
the two corpora can legitimately describe the same concept. The relevance
gate above is the LLM-judged relevance check that report named as the
principled alternative to a raw-distance heuristic."""

from __future__ import annotations

import logging
import re

from index_copilot.graph.state import (
    GraphState,
    ImpactResult,
    ScreenedCandidate,
    SourceCitation,
)
from index_copilot.llm.client import LLMError, call_structured, is_configured
from index_copilot.prompts import relevance
from index_copilot.tools.vector_store import RetrievedChunk, retrieve

logger = logging.getLogger("index_copilot.nodes.impact_mapper")

TOP_K = 3
# How much of each candidate SOP section to show the gate. The internal SOPs
# are chunked per heading; a section like "2.1 Free float" runs ~900 chars
# because it holds both what it covers and the numbered procedure to follow
# when the rule changes. Show the whole thing so the gate judges on the full
# section, and so the governing section's own action steps reach the memo
# drafter (see _QUOTE_CHARS).
_CANDIDATE_CHARS = 1200

# How much of a governing SOP section to quote back to the analyst. Sized to
# hold a full short SOP section rather than clip it to the opening sentence:
# the whole point of citing a governing SOP is its *procedure* - "2.1 Free
# float"'s "If FTSE Russell changes this threshold, Index Operations must:
# 1... 2... 3... 4..." - and clipping at 400 chars dropped exactly those
# steps, leaving the memo with a bland "confirms free float" line and nothing
# to act on.
_QUOTE_CHARS = 1200

# The internal SOPs are authored in Markdown, so emphasis markers are literal
# in the retrieved text. Quoting them raw put "**before**" in front of a
# reviewer in the 2026-07-26 flagship run - a reader shouldn't have to know
# the corpus is Markdown to read a citation.
_EMPHASIS = re.compile(r"(\*\*|__|\*|_|`)")


def _display_quote(text: str, limit: int = _QUOTE_CHARS) -> str:
    """A citation quote fit to show an analyst: emphasis markers stripped,
    whitespace collapsed, and cut at a sentence or word boundary rather than
    mid-word.

    The previous `chunk.text[:400]` ended the flagship run's SOP citation at
    "...25% minimum free float for non-UK", which reads as though the SOP
    itself is truncated. Ending on a real boundary and marking the cut with an
    ellipsis makes it obvious that the quote is an excerpt of intact text.
    """
    cleaned = " ".join(_EMPHASIS.sub("", text or "").split())
    if len(cleaned) <= limit:
        return cleaned

    window = cleaned[: limit + 1]
    # Prefer ending on a completed sentence, but only if that keeps enough of
    # the section to be informative -- a section opening with a short line
    # would otherwise be cut back to almost nothing.
    sentence_end = max(window.rfind(". "), window.rfind("! "), window.rfind("? "))
    if sentence_end >= limit // 2:
        return cleaned[: sentence_end + 1]

    word_end = window.rfind(" ")
    return cleaned[: word_end if word_end > 0 else limit].rstrip(",;:") + " …"


def _build_query(state: GraphState) -> str:
    """Query on what actually changed, not on why it's applicable.

    Mixing in the applicability screen's reasoning ("the register tracks
    three funds...") pulled retrieval toward chunks that happen to share
    that scope-matching vocabulary (e.g. the index register's own notes)
    instead of the SOP section whose specific content matches - tested
    live and confirmed content-only queries retrieve the right section
    while reasoning-mixed queries don't. Impact mapping is a content-match
    problem, not a scope-match problem; keep the two separate."""
    diff = state.get("diff_result") or {}
    citations = diff.get("citations") or []
    parts = [c["quote"] for c in citations[:3]]
    if parts:
        return " ".join(p for p in parts if p)

    # No diff citations (e.g. no prior version was supplied to watcher, so
    # there was nothing to diff) - fall back to a slice of the raw
    # document rather than returning an empty query.
    return state.get("document_text", "")[:1500]


def _change_description(state: GraphState) -> str:
    """Human-readable "what changed" for the gate. Unlike _build_query
    (which is optimized for embedding retrieval and is content-only), this
    is prose for an LLM to reason over, so it keeps the diff summary and
    labels the before/after quotes. Falls back to a document excerpt for
    notice-type inputs that were never diffed."""
    diff = state.get("diff_result") or {}
    citations = diff.get("citations") or []
    quotes = [c["quote"] for c in citations if c.get("quote")]
    if quotes:
        summary = (diff.get("summary") or "").strip()
        body = "\n".join(f"- {q}" for q in quotes)
        return f"{summary}\n{body}".strip()
    return (state.get("document_text") or "")[:1500]


def _format_candidates(candidates: list[RetrievedChunk]) -> str:
    return "\n\n".join(
        f"CANDIDATE {i} - source: {c.document} | {c.locator}\n{c.text[:_CANDIDATE_CHARS]}"
        for i, c in enumerate(candidates, 1)
    )


def _judge_relevance(change: str, context: str, candidates: list[RetrievedChunk]) -> list[dict]:
    """Ask the gate to rule on each candidate. Returns a verdict dict
    ({"verdict", "reason"}) per candidate, aligned by position to
    `candidates`. Raises LLMError if the underlying call fails - the caller
    decides how to surface that (it must not be read as "no match").

    A candidate the model omits from its answer defaults to "uncertain":
    never silently promoted to a match, never silently dropped as
    unrelated - surfaced for a human instead."""
    result = call_structured(
        node="impact_mapper.relevance_gate",
        variant=relevance.VARIANT_ID,
        system_prompt=relevance.SYSTEM_PROMPT,
        user_prompt=relevance.USER_TEMPLATE.format(
            change=change or "(no change text available)",
            context=context or "(none)",
            candidates=_format_candidates(candidates),
        ),
    )

    by_num: dict[int, dict] = {}
    for item in result.data.get("assessments", []) or []:
        if not isinstance(item, dict) or isinstance(item.get("candidate"), bool):
            continue
        try:
            num = int(item.get("candidate"))
        except (TypeError, ValueError):
            continue
        if not 1 <= num <= len(candidates):
            continue
        verdict = item.get("verdict")
        if verdict not in ("governs", "uncertain", "unrelated"):
            verdict = "uncertain"
        reason = (str(item.get("reason", "")).strip() or "(no reason given)")[:300]
        by_num[num] = {"verdict": verdict, "reason": reason}

    return [
        by_num.get(
            i,
            {
                "verdict": "uncertain",
                "reason": (
                    "the relevance gate returned no assessment for this "
                    "candidate; treated as uncertain rather than assumed "
                    "either way"
                ),
            },
        )
        for i in range(1, len(candidates) + 1)
    ]


def impact_mapper(state: GraphState) -> GraphState:
    applicability = state.get("applicability_result")

    if not applicability or not applicability["applies"]:
        return {
            **state,
            "impact_result": ImpactResult(
                affected_sops=[], gap_found=False, glossary_context=[], screened_out=[], error=None
            ),
        }

    if not is_configured():
        logger.warning("OPENAI_API_KEY not set; impact mapping RAG unavailable")
        return {
            **state,
            "impact_result": ImpactResult(
                affected_sops=[], gap_found=True, glossary_context=[], screened_out=[], error=None
            ),
        }

    query = _build_query(state)
    try:
        # glossary_k=0: don't let glossary hits into this decision at all -
        # see the module docstring for why that was tried and reverted.
        results = retrieve(query, k=TOP_K, glossary_k=0)
    except LLMError as exc:
        logger.error("impact_mapper retrieval failed: %s", exc)
        return {
            **state,
            "impact_result": ImpactResult(
                affected_sops=[], gap_found=False, glossary_context=[], screened_out=[], error=str(exc)
            ),
        }

    # Defensive, even though glossary_k=0 above means retrieve() should
    # never hand back a glossary-kind hit here: a glossary definition must
    # never be counted as SOP coverage, so filter by kind rather than trust
    # the caller-side k=0 alone to keep that guarantee.
    sop_hits = [r for r in results if r.kind != "glossary"]
    if not sop_hits:
        return {
            **state,
            "impact_result": ImpactResult(
                affected_sops=[], gap_found=True, glossary_context=[], screened_out=[], error=None
            ),
        }

    # Relevance gate: retrieval found the closest SOP sections, but "closest"
    # isn't "governs". Judge each candidate; only the ones that actually
    # govern the change count as coverage.
    try:
        verdicts = _judge_relevance(
            _change_description(state),
            (applicability.get("reasoning") or ""),
            sop_hits,
        )
    except LLMError as exc:
        # The gate itself failed. Retrieval succeeded, so this is neither a
        # confirmed gap nor confirmed coverage - surface the candidates
        # unscreened and flag the failure, exactly as a retrieval failure is
        # kept distinct from gap_found (see state.py). Never let a gate
        # outage read as "no SOP covers this".
        logger.error("impact_mapper relevance gate failed: %s", exc)
        screened = [
            ScreenedCandidate(
                document=r.document,
                locator=r.locator,
                verdict="unscreened",
                reason="the relevance gate's LLM call failed; candidate retrieved but not assessed - needs manual review",
            )
            for r in sop_hits
        ]
        return {
            **state,
            "impact_result": ImpactResult(
                affected_sops=[],
                gap_found=False,
                glossary_context=[],
                screened_out=screened,
                error=f"relevance screening failed: {exc}",
            ),
        }

    affected_sops: list[SourceCitation] = []
    screened_out: list[ScreenedCandidate] = []
    for chunk, verdict in zip(sop_hits, verdicts):
        if verdict["verdict"] == "governs":
            affected_sops.append(
                SourceCitation(
                    document=chunk.document,
                    locator=chunk.locator,
                    quote=_display_quote(chunk.text),
                )
            )
        else:
            screened_out.append(
                ScreenedCandidate(
                    document=chunk.document,
                    locator=chunk.locator,
                    verdict=verdict["verdict"],
                    reason=verdict["reason"],
                )
            )

    logger.info(
        "impact_mapper_gated query_chars=%d candidates=%d governs=%d screened=%d distances=%s verdicts=%s",
        len(query),
        len(sop_hits),
        len(affected_sops),
        len(screened_out),
        [round(r.distance, 4) for r in sop_hits],
        [v["verdict"] for v in verdicts],
    )

    return {
        **state,
        "impact_result": ImpactResult(
            affected_sops=affected_sops,
            gap_found=len(affected_sops) == 0,
            glossary_context=[],
            screened_out=screened_out,
            error=None,
        ),
    }
