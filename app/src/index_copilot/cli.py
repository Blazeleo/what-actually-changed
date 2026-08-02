"""Basic CLI entry point.

Trivial end-to-end run: load a document, push it through the four-node
graph, hit the interrupt, and let the analyst approve or reject in the
terminal. Document loading goes through tools/document_fetcher.py - the
same function mcp_servers/server.py exposes to external MCP clients, so
there is exactly one fetch implementation, not a CLI-local copy of it.
"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path
from uuid import uuid4

from langgraph.types import Command

from index_copilot.graph.build import build_graph
from index_copilot.tools.document_fetcher import fetch_document

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("index_copilot.cli")

DEFAULT_DOCUMENT = (
    Path(__file__).resolve().parents[2]
    / "corpus/provider_docs/ftse-uk-index-series-history-of-ground-rule-updates.pdf"
)


def main() -> None:
    parser = argparse.ArgumentParser(description="Index methodology change copilot - basic CLI")
    parser.add_argument("--document", type=Path, default=DEFAULT_DOCUMENT, help="Provider document to process")
    parser.add_argument("--prior-document", type=Path, default=None, help="Prior version to diff against")
    parser.add_argument(
        "--applicability-prompt-variant",
        default=None,
        help="Prompt variant id from prompts/applicability.py (default: DEFAULT_VARIANT there)",
    )
    parser.add_argument(
        "--memo-prompt-variant",
        default=None,
        help="Prompt variant id from prompts/memo.py (default: DEFAULT_VARIANT there)",
    )
    args = parser.parse_args()

    logger.info("Loading document: %s", args.document)
    document_text = fetch_document(str(args.document))
    prior_text = fetch_document(str(args.prior_document)) if args.prior_document else None

    graph = build_graph()
    thread_config = {"configurable": {"thread_id": str(uuid4())}}

    initial_state = {
        "document_path": str(args.document),
        "document_text": document_text,
        "prior_document_text": prior_text,
    }
    if args.applicability_prompt_variant:
        initial_state["applicability_prompt_variant"] = args.applicability_prompt_variant
    if args.memo_prompt_variant:
        initial_state["memo_prompt_variant"] = args.memo_prompt_variant

    logger.info("Running graph")
    result = graph.invoke(initial_state, thread_config)

    if "__interrupt__" in result:
        interrupt_payload = result["__interrupt__"][0].value
        memo = interrupt_payload["memo"]
        applies = bool((result.get("applicability_result") or {}).get("applies"))
        impact = result.get("impact_result") or {}

        print("\n--- DRAFT MEMO (not yet actionable) ---")
        print(memo["summary"])
        # Only meaningful when the document applies. On a declined document
        # there is no change to date, so the line is noise rather than candour.
        if applies:
            if memo.get("deadline"):
                print(f"\nDeadline (extracted, not estimated): {memo['deadline']}")
            else:
                # Say it rather than omitting the line. Scenario 1 requires
                # explaining uncertainty instead of guessing, and a rules
                # document legitimately states no change-specific date
                # (2-problem-framing.md) - silence reads as "not checked" rather than
                # "checked, none there".
                print("\nDeadline: no change-specific date stated in this document.")

        # The coverage gap is the whole point of the relevance-gate interaction
        # and was previously invisible in CLI output - a reader of the log saw
        # a memo citing only the provider document, with no indication that
        # candidate SOPs had been retrieved and deliberately rejected.
        screened = impact.get("screened_out") or []
        if applies and impact.get("gap_found"):
            print(
                "\nCoverage gap: no internal SOP governs this change. "
                "Escalate rather than action."
            )
        elif applies and screened:
            # Without a header these lines dangle under the deadline and read
            # as though something had gone wrong, rather than as the gate
            # doing its job on candidates that were correctly not cited.
            print("\nConsidered and not cited (relevance gate):")
        if applies:
            for candidate in screened:
                print(
                    f"  - [{candidate['document']} | {candidate['locator']}]"
                    f" {candidate['verdict']} - {candidate['reason']}"
                )

        if memo.get("citations"):
            print("\nCitations:")
            for c in memo["citations"]:
                print(f"  - [{c['document']} | {c['locator']}] {c['quote']}")
        if memo.get("error"):
            print(f"\n/!\\ error during drafting: {memo['error']}")
        print("----------------------------------------")
        decision = input("Approve this memo as actionable? [approved/rejected]: ").strip().lower()
        if decision not in ("approved", "rejected"):
            logger.warning("Unrecognized input %r, defaulting to 'rejected'", decision)
            decision = "rejected"
        result = graph.invoke(Command(resume=decision), thread_config)

    logger.info("Final analyst decision: %s", result.get("analyst_decision"))
    print("\nFinal state: analyst_decision =", result.get("analyst_decision"))


if __name__ == "__main__":
    main()
