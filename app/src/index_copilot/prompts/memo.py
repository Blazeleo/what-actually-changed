"""Prompt variants for the memo_drafter node.

Three variants, selectable via MEMO_PROMPT_VARIANT (env) or
--memo-prompt-variant (CLI) - this is the specific comparison the capstone
brief asks for (docs/design/brief.md, Evaluation plan). See
4-prompt-comparison.md for the write-up once the eval set exists.

Deadlines are NOT produced by the LLM. The node extracts a deadline
deterministically from the source text and passes it into the prompt as a
given fact; the model may reference it in prose but must not invent one.
This mirrors docs/design/brief.md's "deadline extraction is parsed, not LLM-estimated"
requirement.

All variants return a single JSON object:
{"summary": str, "citations": [{"document": str, "locator": str, "quote": str}, ...]}
"""

from __future__ import annotations

RESPONSE_SHAPE = (
    '{"summary": str, "citations": '
    '[{"document": str, "locator": str, "quote": str}, ...]}'
)

_GUARDRAILS = (
    "Hard rules: (1) Never estimate rebalance flows, suggest positioning, or "
    "say anything that could be read as investment advice - this is an "
    "operations memo, not a trading note. (2) Every factual claim in the "
    "summary must be backed by an entry in 'citations' pointing at text you "
    "were actually given below - never cite a document or section you were "
    "not shown. The DIFF EXCERPT block gives you real before/after quotes "
    "with a document path and locator already attached - prefer citing "
    "those verbatim over paraphrasing. (3) If the deadline given to you is 'none found', say so "
    "plainly rather than guessing one. (4) If no internal SOP context was "
    "provided, say explicitly that impact mapping found no matching SOP "
    "rather than inventing one. (5) Be concrete, not abstract: name the "
    "specific thresholds, figures, sections and dates that changed rather "
    "than saying a change 'impacts how things are evaluated'. When the "
    "internal SOP context includes a numbered procedure for this kind of "
    "change, base the operational actions on THAT procedure's own steps "
    "(paraphrased into the memo), not a general description of the change."
)

_ROLE = (
    "You are drafting the first-pass impact memo for an index operations "
    "analyst, who will review and sign off before anything in this memo is "
    "actionable. " + _GUARDRAILS + f" Respond with exactly one JSON object, "
    f"no prose outside it: {RESPONSE_SHAPE}"
)

VARIANTS: dict[str, dict[str, str]] = {
    "v1_concise": {
        "system": _ROLE,
        "user_template": (
            "APPLICABILITY: {applicability_reasoning}\n"
            "MATCHED FUNDS: {matched_funds}\n"
            "DOCUMENT DIFF SUMMARY: {diff_summary}\n"
            "DIFF EXCERPT (real before/after text; document+locator to cite):\n{diff_excerpt}\n"
            "INTERNAL SOP CONTEXT: {sop_context}\n"
            "DEADLINE (pre-extracted, verbatim or 'none found'): {deadline}\n\n"
            "Write a 2-4 sentence operations memo summary. Return the JSON "
            "object now."
        ),
    },
    "v2_structured": {
        "system": (
            _ROLE
            + " Structure the summary as three labeled parts within the "
            "single summary string: 'What changed:' (name the specific "
            "figures/rules that moved), 'What to do:' (the concrete next "
            "steps - use the internal SOP's own numbered procedure if one is "
            "provided; if no SOP governs the change, say it must be escalated "
            "rather than actioned), and 'What's affected:' (which funds)."
        ),
        "user_template": (
            "APPLICABILITY: {applicability_reasoning}\n"
            "MATCHED FUNDS: {matched_funds}\n"
            "DOCUMENT DIFF SUMMARY: {diff_summary}\n"
            "DIFF EXCERPT (real before/after text; document+locator to cite):\n{diff_excerpt}\n"
            "INTERNAL SOP CONTEXT: {sop_context}\n"
            "DEADLINE (pre-extracted, verbatim or 'none found'): {deadline}\n\n"
            "Write the three-part structured summary. Return the JSON object "
            "now."
        ),
    },
    "v3_skeptical": {
        "system": (
            _ROLE
            + " Default to flagging uncertainty rather than resolving it: if "
            "the SOP context doesn't clearly cover the change, or the "
            "applicability reasoning is anything less than confident, say so "
            "explicitly in the summary rather than writing as if the "
            "analysis is complete. This variant is deliberately more "
            "conservative than the others - prefer 'needs analyst judgment' "
            "over a clean-sounding answer."
        ),
        "user_template": (
            "APPLICABILITY: {applicability_reasoning}\n"
            "MATCHED FUNDS: {matched_funds}\n"
            "DOCUMENT DIFF SUMMARY: {diff_summary}\n"
            "DIFF EXCERPT (real before/after text; document+locator to cite):\n{diff_excerpt}\n"
            "INTERNAL SOP CONTEXT: {sop_context}\n"
            "DEADLINE (pre-extracted, verbatim or 'none found'): {deadline}\n\n"
            "Write the summary, erring toward flagged uncertainty over false "
            "confidence. Return the JSON object now."
        ),
    },
}

DEFAULT_VARIANT = "v2_structured"
