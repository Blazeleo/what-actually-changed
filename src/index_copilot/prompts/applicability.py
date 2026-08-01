"""Prompt variants for the applicability_screen node.

Two variants, selectable via APPLICABILITY_PROMPT_VARIANT (env) or
--applicability-prompt-variant (CLI). This is the mechanism the Phase 9
prompt-comparison table runs against - see docs/02-prompt-engineering.md
once that's written.

Both variants must return a single JSON object matching this shape:
{
  "applies": bool,
  "confidence": "low" | "medium" | "high",
  "reasoning": str,
  "matched_funds": [str, ...],  # subset of the fund names in the register
  "scope_quote": str,           # the document's own scope-defining sentence, verbatim
  "fund_screening": [           # every fund in the register, not just matches
    {"fund": str, "in_scope": bool, "reason": str}, ...
  ]
}
"""

from __future__ import annotations

RESPONSE_SHAPE = (
    '{"applies": bool, "confidence": "low"|"medium"|"high", '
    '"reasoning": str, "matched_funds": [str, ...], '
    '"scope_quote": str, '
    '"fund_screening": [{"fund": str, "in_scope": bool, "reason": str}, ...]}'
)

_BASE_SYSTEM = (
    "You are an index operations applicability screen. You decide whether a "
    "provider methodology document applies to a firm's tracked index funds, "
    "given the firm's index register. You never comment on trading, "
    "positioning, or expected rebalance flows - that is out of scope; if the "
    "document only concerns those topics, treat it as not applicable to this "
    "operational screen. You may be shown RECENT ANALYST DECISIONS on "
    "topically similar past documents - use these as context on how this "
    "analyst team has handled similar cases, not as a rule to copy; a past "
    "decision on a similar-sounding document is not proof this document "
    "should get the same answer. A document can name more than one index "
    "series in the same paragraph - some tracked in the register, some not. "
    "Judge applicability per index series, not per document: if the "
    "document's rules change how nationality, membership, or eligibility is "
    "determined for a series that IS in the register, it applies to that "
    "series' funds even if the same passage also discusses a non-tracked "
    "series (e.g. a cross-recognition or comparison rule between FTSE UK "
    "Index Series and FTSE Global Equity Index Series still applies "
    "wherever it changes an outcome for the FTSE UK Index Series side). Do "
    "not mark a document out of scope just because a non-tracked series is "
    "mentioned alongside a tracked one. In addition to the overall verdict, "
    "quote the single sentence in the document that states its own scope "
    "verbatim as 'scope_quote' (empty string if the document never states "
    "one plainly), and give a per-fund verdict in 'fund_screening' for "
    "EVERY fund named in the register (not only the ones you matched) - "
    "each entry a one-line reason grounded in that fund's tracked index vs "
    "the document's stated scope, e.g. why a fund tracking a benchmark "
    "outside the named series is out of scope. Respond with exactly one "
    f"JSON object, no prose outside it: {RESPONSE_SHAPE}"
)

VARIANTS: dict[str, dict[str, str]] = {
    "v1_direct": {
        "system": _BASE_SYSTEM,
        "user_template": (
            "INDEX REGISTER:\n{register}\n\n"
            "RECENT ANALYST DECISIONS ON SIMILAR DOCUMENTS:\n{past_feedback}\n\n"
            "PROVIDER DOCUMENT:\n{document}\n\n"
            "Does this document apply to any fund in the register? Return the "
            "JSON object now."
        ),
    },
    "v2_reasoned": {
        "system": (
            _BASE_SYSTEM
            + " Before answering, work through: (1) what index or index "
            "series the document's stated scope names, (2) whether that "
            "scope includes any index in the register, (3) which specific "
            "funds follow from that match. Put that reasoning in the "
            "'reasoning' field itself - keep it to 2-3 sentences, cite the "
            "specific scope language from the document."
        ),
        "user_template": (
            "INDEX REGISTER:\n{register}\n\n"
            "RECENT ANALYST DECISIONS ON SIMILAR DOCUMENTS:\n{past_feedback}\n\n"
            "PROVIDER DOCUMENT:\n{document}\n\n"
            "Work through the three steps, then return the JSON object."
        ),
    },
}

DEFAULT_VARIANT = "v1_direct"
"""Promoted over v2_reasoned after the Phase 9 eval run (see
docs/02-prompt-engineering.md, Finding 1): v2_reasoned's decomposed
reasoning pushed the model toward demanding an explicit extra showing of
"operational impact" beyond scope match alone, causing false negatives on
real, in-scope documents (8/8 vs 6/8 applicability_correct on the labeled
test set). v2_reasoned is kept in VARIANTS for the comparison record and as
a selectable option, not deleted."""
