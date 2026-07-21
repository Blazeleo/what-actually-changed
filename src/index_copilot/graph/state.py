"""Graph state schema for the index methodology change copilot.

Kept as a single flat TypedDict deliberately: four nodes, one state object,
no separate memory system layered on top. The LangGraph checkpointer
persisting this state across the interrupt node *is* the Phase 6 memory
story (see BRIEF.md).
"""

from __future__ import annotations

from typing import Literal, TypedDict


class SourceCitation(TypedDict):
    """A pointer back to a specific place in a specific document.

    Every claim the memo drafter makes must be backed by one of these -
    citation integrity is the single most-weighted eval metric (see
    docs/01-problem-framing.md).
    """

    document: str
    """Path or identifier of the source document, e.g. a provider doc filename
    or an internal SOP filename."""

    locator: str
    """Human-readable pointer within the document, e.g. 'Section 6.4.A' or
    'SOP-001 Section 2.1'."""

    quote: str
    """The exact text being cited, kept short."""


class DiffResult(TypedDict):
    changed: bool
    summary: str
    citations: list[SourceCitation]


class ApplicabilityResult(TypedDict):
    applies: bool
    confidence: Literal["low", "medium", "high"]
    reasoning: str
    matched_funds: list[str]
    """Fund names from corpus/internal_ops/index_register.md this change
    applies to. Empty if applies is False."""
    error: str | None
    """Set when the LLM call itself failed (not when it judged 'no match').
    A failure is not the same as a true negative - keep them distinguishable
    so a bad API call can never silently read as 'doesn't apply'."""


class ImpactResult(TypedDict):
    affected_sops: list[SourceCitation]
    gap_found: bool
    """True if the change is applicable but no existing SOP covers it -
    see docs/01-problem-framing.md Section 6, this is a real finding, not
    an error state."""
    glossary_context: list[SourceCitation]
    """Retrieved hits from corpus/reference/methodology_glossary.md, kept
    strictly separate from affected_sops - a glossary definition explains
    a term, it is not evidence an internal SOP covers the change. Mixing
    the two would let a well-matched glossary entry masquerade as SOP
    coverage and silently flip gap_found to False when it shouldn't."""
    error: str | None
    """Set when retrieval itself failed (embedding call error, etc.) - not
    the same as gap_found=True, which means retrieval ran fine and found
    nothing. A failure must never be reported as a confirmed gap."""


class MemoDraft(TypedDict):
    summary: str
    deadline: str | None
    """Extracted verbatim from the source document, never LLM-estimated."""
    citations: list[SourceCitation]
    requires_signoff: bool
    error: str | None
    """Set when memo drafting's LLM call failed; summary falls back to the
    deterministic template in that case but the failure must stay visible."""


class GraphState(TypedDict, total=False):
    # watcher input/output
    document_path: str
    document_text: str
    prior_document_text: str | None
    diff_result: DiffResult

    # prompt variant selection (Phase 3 prompt-comparison mechanism);
    # defaults applied in-node when absent, see prompts/*.py DEFAULT_VARIANT
    applicability_prompt_variant: str
    memo_prompt_variant: str

    # applicability_screen output
    applicability_result: ApplicabilityResult

    # impact_mapper output
    impact_result: ImpactResult

    # memo_drafter output
    memo: MemoDraft

    # interrupt / sign-off
    analyst_decision: Literal["approved", "rejected", "pending"]
