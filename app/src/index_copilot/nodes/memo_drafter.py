"""Memo drafter node: produce an impact memo, every claim cited.

Phase 3: real LLM-drafted prose for applicable documents, replacing the
Phase 2 template stub. The stub remains as the fallback when no
OPENAI_API_KEY is configured, or when the LLM call itself fails - a failure
here must stay visible in the memo, not be silently smoothed over into a
clean-looking summary.

Deadline extraction is deliberately NOT part of the LLM call (docs/design/brief.md:
"parsed from the document, not LLM-estimated") - tools/deadline_extraction.py
runs first and its result is handed to the model as a given fact.
"""

from __future__ import annotations

import logging
import re

from index_copilot.graph.state import GraphState, MemoDraft, SourceCitation
from index_copilot.llm.client import LLMError, call_structured, is_configured
from index_copilot.prompts.memo import DEFAULT_VARIANT, VARIANTS
from index_copilot.tools.deadline_extraction import extract_deadline_sentence

logger = logging.getLogger("index_copilot.nodes.memo_drafter")


def _not_applicable_memo() -> MemoDraft:
    return MemoDraft(
        summary="Document reviewed: does not apply to any tracked index. No action needed.",
        deadline=None,
        citations=[],
        requires_signoff=True,
        error=None,
    )


def _template_summary(applicability, impact, diff) -> str:
    # No repo paths in analyst-facing text. The 2-problem-framing.md reference belonged in a
    # code comment, not in the memo a reviewer reads.
    gap_note = (
        " No existing internal SOP was matched to this change - this is "
        "itself a finding, not a gap in the tool."
        if impact and impact["gap_found"]
        else ""
    )
    return (
        f"Document applies to: {', '.join(applicability['matched_funds'])}. "
        f"{diff['summary'] if diff else ''}{gap_note}"
    )


def _screened_text(impact) -> str:
    """The candidates the relevance gate retrieved but did NOT confirm as
    coverage, handed to the memo so it can (a) never present a screened-out
    section as governing the change, and (b) explicitly flag uncertain fits
    for analyst judgment. This is the structured signal 5-evaluation-
    report.md Limitation 2 said the memo drafter was missing - it can now
    distinguish citation presence from citation relevance because the gate
    already did."""
    screened = (impact or {}).get("screened_out") or []
    if not screened:
        return ""

    lines = [
        "CANDIDATE SOP SECTIONS RETRIEVED BUT NOT CONFIRMED AS COVERAGE by "
        "the relevance gate - do NOT present these as governing the change "
        "and do NOT cite them as coverage:"
    ]
    for c in screened:
        if c["verdict"] == "uncertain":
            tag = "UNCERTAIN FIT - flag explicitly for analyst judgment"
        elif c["verdict"] == "unscreened":
            tag = "NOT ASSESSED - relevance gate failed, needs manual review"
        else:
            tag = "judged unrelated"
        lines.append(f"- {c['document']} {c['locator']} [{tag}]: {c['reason']}")
    return "\n".join(lines)


def _sop_context_text(impact) -> str:
    screened_text = _screened_text(impact)

    def _join(*parts: str) -> str:
        return "\n".join(p for p in parts if p)

    if impact and impact.get("error"):
        return _join(
            f"Impact mapping could not be completed: {impact['error']}. Say "
            "explicitly that internal SOP impact could not be determined - "
            "do not claim there is no match, and do not claim one either.",
            screened_text,
        )

    glossary = impact.get("glossary_context") if impact else None
    glossary_text = (
        "\n".join(f"- (glossary definition, NOT an internal SOP) {c['document']} {c['locator']}: {c['quote']}" for c in glossary)
        if glossary
        else ""
    )

    if not impact or not impact["affected_sops"]:
        gap_line = (
            "No internal SOP was confirmed to govern this change (the "
            "relevance gate found that no retrieved section actually covers "
            "it) - flag this as a coverage gap, not a missing feature."
        )
        return _join(gap_line, screened_text, glossary_text)

    lines = [
        f"- {c['document']} {c['locator']}: {c['quote']}" for c in impact["affected_sops"]
    ]
    sop_text = "\n".join(lines)
    return _join(sop_text, screened_text, glossary_text)


def _diff_excerpt_text(diff) -> str:
    if not diff or not diff["citations"]:
        return "(no specific change text available - diff produced a summary only)"
    lines = [f"- document={c['document']} locator={c['locator']}: {c['quote']}" for c in diff["citations"]]
    return "\n".join(lines)


# Anchored deterministically onto every applicable memo (LLM path or
# fallback) regardless of what the model chooses to cite - these came
# straight out of the watcher's diff, not a model guess, so they're safe to
# attach unconditionally as ground truth for "what changed".
def _anchored_diff_citations(diff) -> list[SourceCitation]:
    if not diff:
        return []
    return list(diff["citations"][:3])


def _dedupe_citations(citations: list[SourceCitation]) -> list[SourceCitation]:
    """The model is instructed to reuse the anchored diff citations verbatim
    rather than paraphrase them - which means they'd otherwise show up
    twice: once anchored, once echoed back in the model's own output.

    Exact-tuple matching was not enough. The 2026-07-27 quarterly-review run
    printed SOP-002 section 1 twice - once as the model wrote the locator
    ("1") and once as retrieval supplies it ("1. Purpose"), with the model's
    quote a truncated prefix of the retrieved one. To a reviewer that reads as
    two separate pieces of evidence for the same claim, which is exactly the
    impression a citation list must not create.

    So identity is (document, leading locator number, opening of the quote).
    The longer quote wins, since the retrieved text is the complete one.
    """
    seen: dict[tuple[str, str, str], int] = {}
    deduped: list[SourceCitation] = []
    for c in citations:
        key = (c["document"], _locator_key(c["locator"]), _quote_key(c["quote"]))
        if key in seen:
            existing = deduped[seen[key]]
            if len(c["quote"]) > len(existing["quote"]):
                deduped[seen[key]] = c
            continue
        seen[key] = len(deduped)
        deduped.append(c)
    return deduped


def _locator_key(locator: str) -> str:
    """"1" and "1. Purpose" are the same section; "6.4" and "6.4 Investability
    weightings" likewise. Compare on the leading section number when there is
    one, and fall back to the whole string when there isn't (SOP locators like
    "2.1 Free float" still carry their number; prose locators like "provider
    document" have none and must stay distinct)."""
    match = re.match(r"\s*(\d+(?:\.\d+)*)", locator or "")
    return match.group(1) if match else (locator or "").strip().lower()


def _quote_key(quote: str, chars: int = 60) -> str:
    """Opening of the quote, normalised. A truncated citation is a prefix of
    the full one, so comparing openings catches the pair that comparing whole
    strings misses."""
    return " ".join((quote or "").split())[:chars].lower()


def _provider_fallback_citation(state: GraphState) -> SourceCitation | None:
    """Guarantee an applicable memo always cites the source that triggered
    it. Diff-based inputs anchor the watcher's before/after citations, and
    real SOP matches anchor their sections - but an applicable *notice* with
    no prior version to diff and no confirmed SOP match (an honest gap) would
    otherwise carry zero citations, leaving the applicability claim itself
    ungrounded. Before the relevance gate this was masked: a false-positive
    SOP citation always filled the slot. Now that the gate correctly screens
    those out, ground the claim on the provider document itself - a verbatim
    opening excerpt, which is the text that established the change. Returns
    None only when there is no document text at all."""
    text = " ".join((state.get("document_text") or "").split())
    if not text:
        return None
    return SourceCitation(
        document=state.get("document_path") or "provider document",
        locator="provider document (no prior version supplied to diff)",
        quote=text[:200],
    )


def _ensure_grounded(citations: list[SourceCitation], state: GraphState) -> list[SourceCitation]:
    """Dedupe, then guarantee at least one citation on an applicable memo -
    see _provider_fallback_citation for why a gap notice would otherwise be
    citation-less. citation_integrity (5-evaluation-report.md) requires
    every applicable memo to be grounded; a correct gap finding must not cost
    it that grounding."""
    deduped = _dedupe_citations(citations)
    if deduped:
        return deduped
    fallback = _provider_fallback_citation(state)
    return [fallback] if fallback else []


# Values the model reaches for when it has no real locator but the schema
# demands one. "none found" was found on 2026-08-02 by the citation_grounded
# metric, on a real flagship run that passed citation_integrity: the model
# returned locator and quote both as the literal string "none found",
# non-empty on both counts and therefore invisible to a structural check.
#
# This list is a cheap fast-path, not the fix. A fixed set of literals will
# always miss the next phrasing the model invents; the actual guarantee is
# tools/citation_grounding.py, which checks the quote against the document
# it names rather than against a list of things it must not say.
_PLACEHOLDER_VALUES = {
    "n/a",
    "none",
    "unknown",
    "-",
    "",
    "none found",
    "not found",
    "not available",
    "no locator",
}


def _impact_citations(impact) -> list[SourceCitation]:
    """Both the real SOP hits and any glossary definitions retrieval
    surfaced - anchored onto the memo deterministically regardless of what
    the LLM chooses to cite, same reasoning as _anchored_diff_citations."""
    if not impact:
        return []
    return list(impact["affected_sops"]) + list(impact.get("glossary_context", []))


def _known_documents(diff, impact, document_path: str) -> set[str]:
    """Documents the model was actually shown, in either the diff excerpt
    or the SOP-context block - the only things it's allowed to cite."""
    known = {document_path}
    if diff:
        known.update(c["document"] for c in diff["citations"])
    if impact:
        known.update(c["document"] for c in impact["affected_sops"])
        known.update(c["document"] for c in impact.get("glossary_context", []))
    return known


def _validate_citations(raw: list, known_documents: set[str]) -> list[SourceCitation]:
    """Reject any citation whose document isn't one the model was actually
    shown, or whose document/locator is an obvious placeholder ("N/A",
    "corpus/provider_docs/" with no filename, etc). The system prompt
    already says "never cite a document or section you were not shown" -
    this is the code-level check for when the model does it anyway."""
    citations: list[SourceCitation] = []
    for item in raw or []:
        if not isinstance(item, dict):
            continue
        if not all(isinstance(item.get(k), str) and item.get(k) for k in ("document", "locator", "quote")):
            continue
        document, locator = item["document"], item["locator"]
        if document.strip().lower() in _PLACEHOLDER_VALUES or locator.strip().lower() in _PLACEHOLDER_VALUES:
            continue
        if document not in known_documents:
            continue
        citations.append(SourceCitation(document=document, locator=locator, quote=item["quote"]))
    return citations


def memo_drafter(state: GraphState) -> GraphState:
    applicability = state.get("applicability_result")
    impact = state.get("impact_result")
    diff = state.get("diff_result")

    if not applicability or not applicability["applies"]:
        return {**state, "memo": _not_applicable_memo()}

    document_text = state.get("document_text", "")
    # Only pass real diff text as a relevance hint - _diff_excerpt_text's
    # "(no specific change text available...)" placeholder isn't content to
    # match against, and would incorrectly suppress a genuine single match.
    deadline_hint = _diff_excerpt_text(diff) if diff and diff["citations"] else ""
    deadline = extract_deadline_sentence(document_text, context_hint=deadline_hint)

    if not is_configured():
        logger.warning("OPENAI_API_KEY not set; falling back to template memo")
        return {
            **state,
            "memo": MemoDraft(
                summary=_template_summary(applicability, impact, diff),
                deadline=deadline,
                citations=_ensure_grounded(
                    _anchored_diff_citations(diff) + _impact_citations(impact), state
                ),
                requires_signoff=True,
                error=None,
            ),
        }

    variant_id = state.get("memo_prompt_variant") or DEFAULT_VARIANT
    if variant_id not in VARIANTS:
        logger.warning("Unknown memo prompt variant %r, falling back to %r", variant_id, DEFAULT_VARIANT)
        variant_id = DEFAULT_VARIANT
    variant = VARIANTS[variant_id]

    try:
        result = call_structured(
            node="memo_drafter",
            variant=variant_id,
            system_prompt=variant["system"],
            user_prompt=variant["user_template"].format(
                applicability_reasoning=applicability["reasoning"],
                matched_funds=", ".join(applicability["matched_funds"]),
                diff_summary=diff["summary"] if diff else "(no diff available)",
                diff_excerpt=_diff_excerpt_text(diff),
                sop_context=_sop_context_text(impact),
                deadline=deadline or "none found",
            ),
        )
        data = result.data
        known_documents = _known_documents(diff, impact, state.get("document_path", ""))
        citations = _anchored_diff_citations(diff)
        citations.extend(_validate_citations(data.get("citations", []), known_documents))
        citations.extend(_impact_citations(impact))
        citations = _ensure_grounded(citations, state)

        return {
            **state,
            "memo": MemoDraft(
                summary=str(data.get("summary", "")),
                deadline=deadline,
                citations=citations,
                requires_signoff=True,
                error=None,
            ),
        }
    except LLMError as exc:
        logger.error("memo_drafter LLM call failed: %s", exc)
        return {
            **state,
            "memo": MemoDraft(
                summary=(
                    "MEMO DRAFTING FAILED (LLM call error) - showing fallback "
                    "template summary; treat as incomplete and needing manual "
                    f"drafting. {_template_summary(applicability, impact, diff)}"
                ),
                deadline=deadline,
                citations=_ensure_grounded(
                    _anchored_diff_citations(diff) + _impact_citations(impact), state
                ),
                requires_signoff=True,
                error=str(exc),
            ),
        }
