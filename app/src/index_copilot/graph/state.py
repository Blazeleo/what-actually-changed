"""Graph state schema for the index methodology change copilot.

Kept as a single flat TypedDict deliberately: four nodes, one state object,
no separate memory system layered on top. The LangGraph checkpointer
persisting this state across the interrupt node *is* the Phase 6 memory
story (see docs/design/brief.md).
"""

from __future__ import annotations

from typing import Literal, TypedDict


class SourceCitation(TypedDict):
    """A pointer back to a specific place in a specific document.

    Every claim the memo drafter makes must be backed by one of these -
    citation integrity is the single most-weighted eval metric (see
    2-problem-framing.md).
    """

    document: str
    """Path or identifier of the source document, e.g. a provider doc filename
    or an internal SOP filename."""

    locator: str
    """Human-readable pointer within the document, e.g. 'Section 6.4.A' or
    'SOP-001 Section 2.1'."""

    quote: str
    """The exact text being cited, kept short."""


class ScreenedCandidate(TypedDict):
    """A SOP section retrieval surfaced but the relevance gate did NOT count
    as coverage - kept for the audit trail so a rejected candidate is
    visible and explained, never silently dropped (see impact_mapper's
    module docstring).

    A vector search returns its closest-k chunks whether or not they
    actually govern a change; the gate reads each candidate against what
    changed and rejects the ones whose subject matter doesn't cover it.
    That rejection is itself a reviewable judgment, so it's recorded here
    with the gate's reason rather than discarded."""

    document: str
    locator: str
    verdict: Literal["uncertain", "unrelated", "unscreened"]
    """'unrelated' - the section covers a different procedure; the retrieval
    match was coincidental vocabulary overlap. 'uncertain' - plausibly
    related but not confidently a match; surfaced for analyst judgment
    rather than counted as coverage. 'unscreened' - the gate's own LLM call
    failed, so this candidate could not be judged at all (never silently
    promoted to a match nor dropped)."""

    reason: str
    """One-line justification from the gate for why this candidate was not
    counted as governing the change."""


class DiffSegment(TypedDict):
    """One run of the inline redline for a single change. `op` is "equal"
    (unchanged surrounding words), "delete" (present in the prior version
    only) or "insert" (present in the current version only). Rendering them
    in order reproduces a Word-style tracked-changes line, so the UI never
    has to re-derive the diff or parse markers out of a quote string."""

    op: Literal["equal", "delete", "insert"]
    text: str


class DiffChange(TypedDict):
    """One interpreted change: a complete before/after statement, located,
    classified, and ranked.

    This is the layer that sits between raw `difflib` opcodes and anything a
    human reads. The opcodes themselves stay the ground truth (docs/design/brief.md:
    diffing is deterministic, never LLM-estimated) - but an opcode is a span
    of differing words, not a change a policy reviewer can act on. A single
    edit can span several opcodes, land mid-clause, or sit in a page footnote
    that no one should be asked to review. Every field here exists to answer
    a question a reviewer would otherwise have to answer by hand.
    """

    section: str | None
    """Canonical section label, taken from the current version's own heading
    text ("6.4 Investability weightings"). None when the change sits before
    any detected heading."""

    region: Literal["body", "appendix", "front matter", "footnote"]
    """Which part of the document the change sits in. Rule text is "body";
    everything else is publishing apparatus and is classified accordingly -
    see `severity`."""

    before: str
    """The complete prior-version statement, expanded out to sentence
    boundaries. Empty string when the change is a pure addition."""

    after: str
    """The complete current-version statement. Empty string when the change
    is a pure removal."""

    segments: list[DiffSegment]
    """Word-level redline over `before` -> `after`."""

    truncated: bool
    """True when `before`/`after`/`segments` were shortened for display, so
    the reader is told the text was cut rather than left to assume a
    dangling fragment is how the document actually reads."""

    kind: Literal[
        "threshold", "requirement_added", "requirement_removed", "rewording", "apparatus"
    ]

    severity: Literal["material", "clarifying", "administrative"]
    """"material" - what a constituent/fund has to satisfy changed (a stated
    threshold, or an obligation added or removed). "clarifying" - the wording
    changed but no threshold or obligation did. "administrative" - footnotes,
    appendix and contents furniture, renumbering; real, recorded, but not
    something an ops analyst acts on."""

    severity_reason: str
    """Which classification rule fired, in plain words. A severity label an
    analyst can't audit is worse than no label, so every change carries the
    reason it was graded the way it was."""

    values_before: list[str]
    values_after: list[str]
    """Stated figures (percentages, amounts, counts) inside the changed span,
    per version. Populated only for `kind == "threshold"`; this is what makes
    "25% -> 10%" sayable in one line."""

    theme: str | None
    """Label shared by changes that are the same underlying edit appearing at
    several places in the document. None when a change stands alone."""

    theme_id: int | None


class DiffResult(TypedDict):
    changed: bool
    summary: str
    citations: list[SourceCitation]
    totals: dict[str, int]
    """Severity counts over the *whole* diff, not just the changes carried in
    `changes` (which is capped per severity for display). Kept as structured
    counts rather than left to be parsed out of `summary`, so the UI can state
    "8 of 113 shown" without either side guessing."""

    changes: list[DiffChange]
    """The interpreted view of the same diff `citations` is built from.
    `citations` stays the auditable evidence trail (verbatim before/after
    text, fed to the memo drafter and checked by citation_integrity);
    `changes` is what a reviewer reads. Both come from one pass over the
    same deterministic opcodes - they can't disagree."""


class FundScreening(TypedDict):
    """Per-fund in/out-of-scope verdict, covering every fund in the
    register - not just the ones that matched. Lets an analyst see which
    funds were screened out and why, rather than only the funds that made
    the cut (see ApplicabilityResult.matched_funds, which stays the
    authoritative "applies to" list this is the reasoning trail behind)."""

    fund: str
    in_scope: bool
    reason: str
    """One-line justification, e.g. "constituent of the FTSE UK Index
    Series - within the document's stated scope" or "tracks a benchmark
    from another provider; equity eligibility rules do not apply"."""


class ApplicabilityResult(TypedDict):
    applies: bool
    confidence: Literal["low", "medium", "high"]
    reasoning: str
    matched_funds: list[str]
    """Fund names from corpus/internal_ops/index_register.md this change
    applies to. Empty if applies is False."""
    scope_quote: SourceCitation | None
    """The document's own scope-defining sentence, quoted verbatim, so the
    analyst can check the applicability judgment against the actual source
    language rather than take the LLM's paraphrase on faith. None when the
    document has no clear scope statement or the LLM didn't return one."""
    fund_screening: list[FundScreening]
    """Every fund in the register with an explicit in/out-of-scope verdict
    and reason - not just the ones matched_funds names. Empty in the no-key
    fallback only when the document doesn't even keyword-match a tracked
    index name."""
    error: str | None
    """Set when the LLM call itself failed (not when it judged 'no match').
    A failure is not the same as a true negative - keep them distinguishable
    so a bad API call can never silently read as 'doesn't apply'."""


class ImpactResult(TypedDict):
    affected_sops: list[SourceCitation]
    """SOP sections the relevance gate confirmed actually govern the change -
    not merely the closest retrieval hits. A section is here only if the
    gate judged its subject matter to cover what changed; a topically-near
    but non-governing hit is moved to screened_out instead. This is the
    distinction 5-evaluation-report.md's Limitation 2 flagged the
    pipeline as previously not making (citation *presence* vs *relevance*)."""

    gap_found: bool
    """True if the change is applicable but no existing SOP covers it -
    see 2-problem-framing.md Section 6, this is a real finding, not
    an error state. With the relevance gate in place this now means "no
    retrieved candidate was judged to actually govern the change", not just
    "retrieval returned nothing"."""

    screened_out: list[ScreenedCandidate]
    """Candidates retrieval surfaced that the relevance gate did not count
    as coverage (unrelated / uncertain / unscreened). Kept rather than
    discarded so the memo drafter can flag uncertain fits for analyst
    judgment and an auditor can see what was considered and rejected -
    the "surface everything, hide nothing" contract. Never treated as SOP
    coverage; gap_found is driven by affected_sops alone."""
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
