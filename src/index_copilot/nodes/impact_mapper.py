"""Impact mapper node: RAG over the internal ops corpus.

Phase 4: real embeddings + retrieval (Chroma, per BRIEF.md's stack
decision), replacing the Phase 2 placeholder. Falls back to the old
"always a gap" stub when no OPENAI_API_KEY is configured, same pattern as
the other two LLM-backed nodes - keeps the graph and tests runnable
without a secret.

The query handed to retrieval is built purely from the watcher's diff
citations - what actually changed - not the applicability screen's
reasoning. See _build_query's docstring: mixing scope-matching language in
was tried and confirmed live to hurt retrieval, pulling results toward
chunks that coincidentally share applicability vocabulary instead of the
SOP section whose content actually matches.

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
docs/03-evaluation-report.md for the full before/after. The glossary
remains real, cited, standalone-useful content; it's just not safe to let
an embedding-distance heuristic decide "is this an SOP match or not" when
the two corpora can legitimately describe the same concept."""

from __future__ import annotations

import logging

from index_copilot.graph.state import GraphState, ImpactResult, SourceCitation
from index_copilot.llm.client import LLMError, is_configured
from index_copilot.tools.vector_store import retrieve

logger = logging.getLogger("index_copilot.nodes.impact_mapper")

TOP_K = 3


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


def impact_mapper(state: GraphState) -> GraphState:
    applicability = state.get("applicability_result")

    if not applicability or not applicability["applies"]:
        return {
            **state,
            "impact_result": ImpactResult(affected_sops=[], gap_found=False, glossary_context=[], error=None),
        }

    if not is_configured():
        logger.warning("OPENAI_API_KEY not set; impact mapping RAG unavailable")
        return {
            **state,
            "impact_result": ImpactResult(affected_sops=[], gap_found=True, glossary_context=[], error=None),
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
            "impact_result": ImpactResult(affected_sops=[], gap_found=False, glossary_context=[], error=str(exc)),
        }

    if not results:
        return {
            **state,
            "impact_result": ImpactResult(affected_sops=[], gap_found=True, glossary_context=[], error=None),
        }

    # Defensive, even though glossary_k=0 above means retrieve() should
    # never hand back a glossary-kind hit here: a glossary definition must
    # never be counted as SOP coverage, so filter by kind rather than trust
    # the caller-side k=0 alone to keep that guarantee.
    sop_hits = [r for r in results if r.kind != "glossary"]
    affected_sops = [
        SourceCitation(document=r.document, locator=r.locator, quote=r.text[:400])
        for r in sop_hits
    ]
    logger.info(
        "impact_mapper_retrieved query_chars=%d top_distances=%s",
        len(query), [round(r.distance, 4) for r in results],
    )

    return {
        **state,
        "impact_result": ImpactResult(
            affected_sops=affected_sops, gap_found=len(affected_sops) == 0, glossary_context=[], error=None
        ),
    }
