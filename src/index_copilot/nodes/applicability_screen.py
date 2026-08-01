"""Applicability screen node: does this notice apply to our tracked indices?

Phase 3: real LLM judgment, reading the document's stated scope against the
firm's index register (docs/01-problem-framing.md's worked example). Falls
back to Phase 2's keyword-match stub when no OPENAI_API_KEY is configured,
so the graph, CLI, and tests stay runnable without a secret.

A failed LLM call is never treated as "doesn't apply" - see the `error`
field on ApplicabilityResult. Silently reading a call failure as a true
negative would be exactly the kind of missed notice this project exists to
prevent.
"""

from __future__ import annotations

import logging

from index_copilot.graph.state import ApplicabilityResult, FundScreening, GraphState, SourceCitation
from index_copilot.llm.client import LLMError, call_structured, is_configured
from index_copilot.prompts.applicability import DEFAULT_VARIANT, VARIANTS
from index_copilot.tools.feedback_log import relevant_past_decisions
from index_copilot.tools.index_register import load_index_register

logger = logging.getLogger("index_copilot.nodes.applicability_screen")

# Used by both the LLM path (to validate output isn't hallucinating fund
# names) and the no-key fallback stub.
TRACKED_INDICES = ["FTSE 100", "FTSE 250", "FTSE All-Share", "FTSE UK Index Series"]
FUND_BY_INDEX = {
    "FTSE 100": "Fenwick FTSE 100 UCITS ETF",
    "FTSE 250": "Fenwick FTSE 250 UCITS ETF",
    "FTSE All-Share": "Fenwick FTSE All-Share UCITS ETF",
}
KNOWN_FUNDS = set(FUND_BY_INDEX.values())
INDEX_BY_FUND = {fund: idx for idx, fund in FUND_BY_INDEX.items()}


def _stub_fund_screening(matched_funds: list[str]) -> list[FundScreening]:
    matched = set(matched_funds)
    return [
        FundScreening(
            fund=fund,
            in_scope=fund in matched,
            reason=(
                f"Keyword-match fallback: tracks {INDEX_BY_FUND[fund]}, "
                + ("named in the document text." if fund in matched else "not named in the document text.")
            ),
        )
        for fund in sorted(KNOWN_FUNDS)
    ]


def _stub_screen(document_text: str) -> ApplicabilityResult:
    matched_indices = [idx for idx in TRACKED_INDICES if idx in document_text]

    if not matched_indices:
        return ApplicabilityResult(
            applies=False,
            confidence="low",
            reasoning=(
                "No OPENAI_API_KEY configured; used keyword-match fallback. "
                f"None of the tracked index names ({', '.join(TRACKED_INDICES)}) "
                "were found in the document text."
            ),
            matched_funds=[],
            scope_quote=None,
            fund_screening=_stub_fund_screening([]),
            error=None,
        )

    matched_funds = sorted(
        {FUND_BY_INDEX[idx] for idx in matched_indices if idx in FUND_BY_INDEX}
    ) or list(KNOWN_FUNDS)

    return ApplicabilityResult(
        applies=True,
        confidence="low",
        reasoning=(
            "No OPENAI_API_KEY configured; used keyword-match fallback. "
            f"Matched: {', '.join(matched_indices)}. Confidence capped at "
            "'low' - this is not the real scope-reasoning path."
        ),
        matched_funds=matched_funds,
        scope_quote=None,
        fund_screening=_stub_fund_screening(matched_funds),
        error=None,
    )


def _format_past_feedback(document_text: str) -> str:
    past = relevant_past_decisions(document_text)
    if not past:
        return "(no topically similar past decisions on file)"
    lines = [
        f"- [{entry['decision']}] funds={entry['matched_funds']}: {entry['applicability_reasoning'][:200]}"
        for entry in past
    ]
    return "\n".join(lines)


def applicability_screen(state: GraphState) -> GraphState:
    document_text = state.get("document_text", "")

    if not is_configured():
        logger.warning("OPENAI_API_KEY not set; falling back to keyword-match stub")
        return {**state, "applicability_result": _stub_screen(document_text)}

    variant_id = state.get("applicability_prompt_variant") or DEFAULT_VARIANT
    if variant_id not in VARIANTS:
        logger.warning("Unknown applicability prompt variant %r, falling back to %r", variant_id, DEFAULT_VARIANT)
        variant_id = DEFAULT_VARIANT
    variant = VARIANTS[variant_id]

    try:
        result = call_structured(
            node="applicability_screen",
            variant=variant_id,
            system_prompt=variant["system"],
            user_prompt=variant["user_template"].format(
                register=load_index_register(),
                past_feedback=_format_past_feedback(document_text),
                document=document_text[:12000],
            ),
        )
        data = result.data
        matched_funds = [f for f in data.get("matched_funds", []) if f in KNOWN_FUNDS]
        confidence = data.get("confidence")
        if confidence not in ("low", "medium", "high"):
            confidence = "low"

        quote_text = str(data.get("scope_quote", "") or "").strip()
        scope_quote = (
            SourceCitation(document=state.get("document_path", ""), locator="stated scope", quote=quote_text)
            if quote_text
            else None
        )

        # Never trust the model's fund names or in_scope bit blindly: only
        # known register funds are kept, and any fund it omitted is filled
        # in from matched_funds rather than silently dropped from the view.
        raw_screening = {
            str(item.get("fund")): item
            for item in data.get("fund_screening", []) or []
            if isinstance(item, dict) and item.get("fund") in KNOWN_FUNDS
        }
        fund_screening = [
            FundScreening(
                fund=fund,
                in_scope=bool(raw_screening[fund].get("in_scope", fund in matched_funds))
                if fund in raw_screening
                else fund in matched_funds,
                reason=(
                    str(raw_screening[fund].get("reason", "")).strip()
                    if fund in raw_screening
                    else "(the model did not return a per-fund verdict for this fund)"
                ),
            )
            for fund in sorted(KNOWN_FUNDS)
        ]

        return {
            **state,
            "applicability_result": ApplicabilityResult(
                applies=bool(data.get("applies", False)),
                confidence=confidence,
                reasoning=str(data.get("reasoning", "")),
                matched_funds=matched_funds,
                scope_quote=scope_quote,
                fund_screening=fund_screening,
                error=None,
            ),
        }
    except LLMError as exc:
        logger.error("applicability_screen LLM call failed: %s", exc)
        return {
            **state,
            "applicability_result": ApplicabilityResult(
                applies=False,
                confidence="low",
                reasoning=(
                    "Applicability screening failed - LLM call did not "
                    "succeed. This document needs manual review, it has NOT "
                    "been determined to be inapplicable."
                ),
                matched_funds=[],
                scope_quote=None,
                fund_screening=[],
                error=str(exc),
            ),
        }
