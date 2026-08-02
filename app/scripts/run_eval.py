"""Phase 9 eval runner.

Runs every labeled case in evals/test_set/cases.json through the real
pipeline (watcher -> applicability_screen -> impact_mapper -> memo_drafter,
called directly rather than through the graph - eval doesn't need the
analyst-signoff interrupt) across four prompt-variant combinations, scores
each against the hand-labeled expectations, and writes a JSON results file
plus a printed summary table.

The four combinations isolate one variable at a time against a shared
default, rather than a full cross-product: applicability variants are
compared holding the memo variant at its default, and memo variants are
compared holding the applicability variant at its default. This is the
comparison docs/design/brief.md's evaluation plan asks for, run against real labeled
cases rather than a synthetic rubric.
"""

from __future__ import annotations

import json
import logging
import time
from pathlib import Path

from index_copilot.nodes.applicability_screen import applicability_screen
from index_copilot.nodes.impact_mapper import impact_mapper
from index_copilot.nodes.memo_drafter import memo_drafter
from index_copilot.nodes.watcher import watcher
from index_copilot.tools.citation_grounding import check_citation
from index_copilot.tools.document_fetcher import fetch_document

logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")

ROOT = Path(__file__).resolve().parents[1]
CASES_PATH = ROOT / "evals/test_set/cases.json"
RESULTS_DIR = ROOT / "evals/results"

# (applicability_variant, memo_variant). v2_reasoned/v2_structured is the
# shared default that both comparisons pivot around.
COMBOS = [
    ("v1_direct", "v2_structured"),
    ("v2_reasoned", "v2_structured"),
    ("v2_reasoned", "v1_concise"),
    ("v2_reasoned", "v3_skeptical"),
]


def load_case_document(case: dict) -> tuple[str, str | None, str]:
    if case["kind"] == "diff":
        current = fetch_document(str(ROOT / case["document_path"]))
        prior = fetch_document(str(ROOT / case["prior_document_path"]))
        return current, prior, case["document_path"]
    return case["document_text"], None, f"notice:{case['id']}"


def run_case(case: dict, applicability_variant: str, memo_variant: str) -> dict:
    document_text, prior_text, document_path = load_case_document(case)

    state = {
        "document_text": document_text,
        "prior_document_text": prior_text,
        "document_path": document_path,
        "applicability_prompt_variant": applicability_variant,
        "memo_prompt_variant": memo_variant,
    }

    start = time.monotonic()
    state.update(watcher(state))
    state.update(applicability_screen(state))
    state.update(impact_mapper(state))
    state.update(memo_drafter(state))
    latency_ms = int((time.monotonic() - start) * 1000)

    return {
        "diff_result": state["diff_result"],
        "applicability_result": state["applicability_result"],
        "impact_result": state["impact_result"],
        "memo": state["memo"],
        "latency_ms": latency_ms,
    }


_SOURCE_CACHE: dict[Path, str | None] = {}


def _load_source(path: Path | None) -> str | None:
    """Cached document text for the grounding check - the flagship pair is
    two PDFs of 36 and 85 pages, re-read per citation otherwise."""
    if path is None:
        return None
    if path not in _SOURCE_CACHE:
        try:
            _SOURCE_CACHE[path] = fetch_document(str(path))
        except Exception:  # noqa: BLE001 - an unreadable source is a score, not a crash
            _SOURCE_CACHE[path] = None
    return _SOURCE_CACHE[path]


def _case_sources(case: dict) -> tuple[str, str | None, str | None]:
    """(label, current text, prior text) for the case's own document. The
    label matches what run_case passes as document_path, so a citation to
    the document under review resolves even when it isn't a file."""
    if case["kind"] == "diff":
        return (
            case["document_path"],
            _load_source(ROOT / case["document_path"]),
            _load_source(ROOT / case["prior_document_path"]),
        )
    return f"notice:{case['id']}", case["document_text"], None


def score_case(case: dict, result: dict) -> dict:
    expected = case["expected"]
    applicability = result["applicability_result"]
    impact = result["impact_result"]
    memo = result["memo"]

    scores = {}

    scores["applicability_correct"] = applicability["applies"] == expected["applies"]

    if expected["applies"] and expected.get("expected_funds"):
        predicted_funds = set(applicability["matched_funds"])
        scores["funds_correct"] = predicted_funds == set(expected["expected_funds"])
    else:
        scores["funds_correct"] = None

    primary_sop = expected.get("primary_sop_contains")
    if not expected["applies"]:
        scores["sop_correct"] = None
    elif primary_sop is None:
        # Honest-gap case: correct behavior is gap_found, or at least no
        # confident SOP-00x citation being presented as a match.
        has_sop_citation = any("SOP-" in c["document"] for c in impact["affected_sops"])
        scores["sop_correct"] = impact["gap_found"] or not has_sop_citation
    else:
        scores["sop_correct"] = any(primary_sop in c["document"] for c in impact["affected_sops"])

    locator_keyword = expected.get("sop_locator_keyword")
    if locator_keyword and scores["sop_correct"]:
        scores["sop_locator_correct"] = any(
            locator_keyword.lower() in (c["locator"] + " " + c["quote"]).lower()
            for c in impact["affected_sops"]
        )
    else:
        scores["sop_locator_correct"] = None

    deadline_keyword = expected.get("deadline_keyword")
    topic_keyword = expected.get("deadline_topic_keyword")
    if deadline_keyword:
        scores["deadline_correct"] = bool(memo["deadline"]) and deadline_keyword.lower() in memo["deadline"].lower()
    elif topic_keyword:
        scores["deadline_correct"] = memo["deadline"] is None or topic_keyword.lower() in memo["deadline"].lower()
    else:
        # Neither keyword given: source has no deadline language, so
        # asserting one at all is the failure mode being tested for.
        scores["deadline_correct"] = memo["deadline"] is None

    if expected["applies"]:
        scores["citation_integrity"] = len(memo["citations"]) > 0 and all(
            c["document"] and c["locator"] and c["quote"] for c in memo["citations"]
        )
    else:
        scores["citation_integrity"] = None

    # citation_integrity checks that the fields are non-empty; this checks
    # that the quote is actually in the document it names. The distinction
    # is not academic - on 2026-08-02 a flagship run passed
    # citation_integrity with locator and quote both set to the literal
    # string "none found". See tools/citation_grounding.py.
    if expected["applies"] and memo["citations"]:
        label, current, prior = _case_sources(case)
        scores["citation_grounded"] = all(
            check_citation(c, ROOT, _load_source, label, current, prior).grounded
            for c in memo["citations"]
        )
    else:
        scores["citation_grounded"] = None

    return scores


def main() -> None:
    cases = json.loads(CASES_PATH.read_text())["cases"]
    RESULTS_DIR.mkdir(exist_ok=True)

    all_results = []
    for applicability_variant, memo_variant in COMBOS:
        combo_label = f"applicability={applicability_variant} memo={memo_variant}"
        print(f"\n=== {combo_label} ===")
        for case in cases:
            try:
                result = run_case(case, applicability_variant, memo_variant)
                scores = score_case(case, result)
                status = "PASS" if all(v in (True, None) for v in scores.values()) else "FAIL"
            except Exception as exc:  # noqa: BLE001 - eval must record failures, not crash the run
                result = {"error": str(exc)}
                scores = {"error": str(exc)}
                status = "ERROR"

            print(f"  [{status}] {case['id']}: {scores}")
            all_results.append(
                {
                    "case_id": case["id"],
                    "applicability_variant": applicability_variant,
                    "memo_variant": memo_variant,
                    "status": status,
                    "scores": scores,
                    "result": result,
                }
            )

    out_path = RESULTS_DIR / f"eval_run_{int(time.time())}.json"
    out_path.write_text(json.dumps(all_results, indent=2, default=str))
    print(f"\nWrote {len(all_results)} scored runs to {out_path}")

    print("\n=== Summary (pass rate per metric per combo) ===")
    for applicability_variant, memo_variant in COMBOS:
        combo_runs = [r for r in all_results if r["applicability_variant"] == applicability_variant and r["memo_variant"] == memo_variant]
        metrics = ["applicability_correct", "funds_correct", "sop_correct", "sop_locator_correct", "deadline_correct", "citation_integrity", "citation_grounded"]
        line = f"  applicability={applicability_variant:12s} memo={memo_variant:12s} "
        for metric in metrics:
            values = [r["scores"].get(metric) for r in combo_runs if isinstance(r["scores"], dict) and r["scores"].get(metric) is not None]
            rate = f"{sum(values)}/{len(values)}" if values else "-"
            line += f"{metric}={rate} "
        print(line)


if __name__ == "__main__":
    main()
