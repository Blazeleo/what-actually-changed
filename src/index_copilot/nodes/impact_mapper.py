"""Impact mapper node: RAG over the internal ops corpus.

Phase 4: real embeddings + retrieval over corpus/internal_ops/ (Chroma, per
BRIEF.md's stack decision), replacing the Phase 2 placeholder. Falls back
to the old "always a gap" stub when no OPENAI_API_KEY is configured, same
pattern as the other two LLM-backed nodes - keeps the graph and tests
runnable without a secret.

The query handed to retrieval is built purely from the watcher's diff
citations - what actually changed - not the applicability screen's
reasoning. See _build_query's docstring: mixing scope-matching language in
was tried and confirmed live to hurt retrieval, pulling results toward
chunks that coincidentally share applicability vocabulary instead of the
SOP section whose content actually matches.
"""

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
            "impact_result": ImpactResult(affected_sops=[], gap_found=False, error=None),
        }

    if not is_configured():
        logger.warning("OPENAI_API_KEY not set; impact mapping RAG unavailable")
        return {
            **state,
            "impact_result": ImpactResult(affected_sops=[], gap_found=True, error=None),
        }

    query = _build_query(state)
    try:
        results = retrieve(query, k=TOP_K)
    except LLMError as exc:
        logger.error("impact_mapper retrieval failed: %s", exc)
        return {
            **state,
            "impact_result": ImpactResult(affected_sops=[], gap_found=False, error=str(exc)),
        }

    if not results:
        return {
            **state,
            "impact_result": ImpactResult(affected_sops=[], gap_found=True, error=None),
        }

    affected_sops = [
        SourceCitation(document=r.document, locator=r.locator, quote=r.text[:400])
        for r in results
    ]
    logger.info(
        "impact_mapper_retrieved query_chars=%d top_distances=%s",
        len(query), [round(r.distance, 4) for r in results],
    )

    return {
        **state,
        "impact_result": ImpactResult(affected_sops=affected_sops, gap_found=False, error=None),
    }
