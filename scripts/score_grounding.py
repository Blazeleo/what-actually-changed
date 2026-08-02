"""Score `citation_grounded` over eval runs already on disk.

The metric this backfills is described in
`src/index_copilot/tools/citation_grounding.py`. It is pure text processing -
no API calls - so it can be applied retrospectively to every run ever
recorded, including runs from code versions that no longer exist. That is
the point: it produces a real before/after for citation grounding across the
project's history at zero API spend.

Usage:
    .venv/bin/python scripts/score_grounding.py [run.json ...]

With no arguments, scores every run in evals/results/.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from index_copilot.tools.citation_grounding import check_citation  # noqa: E402
from index_copilot.tools.document_fetcher import fetch_document  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RESULTS_DIR = ROOT / "evals/results"
CASES_PATH = ROOT / "evals/test_set/cases.json"

_TEXT_CACHE: dict[Path, str | None] = {}


def load_text(path: Path | None) -> str | None:
    """Extract a document's text, cached - the flagship PDFs are 36 and 85
    pages and get re-read for every citation on every case otherwise."""
    if path is None:
        return None
    if path not in _TEXT_CACHE:
        try:
            _TEXT_CACHE[path] = fetch_document(str(path))
        except Exception as exc:  # noqa: BLE001 - an unreadable source is a result, not a crash
            print(f"  ! could not read {path}: {exc}", file=sys.stderr)
            _TEXT_CACHE[path] = None
    return _TEXT_CACHE[path]


def case_texts(case: dict) -> tuple[str, str | None, str | None]:
    """The (label, current text, prior text) for a case's own document,
    however it is stored. The label mirrors what `scripts/run_eval.py`
    passes as `document_path`, so a citation to the document under review
    resolves even when that document isn't a file on disk."""
    if case["kind"] == "diff":
        return (
            case["document_path"],
            load_text(ROOT / case["document_path"]),
            load_text(ROOT / case["prior_document_path"]),
        )
    return f"notice:{case['id']}", case.get("document_text"), None


def score_run(path: Path, cases: dict[str, dict]) -> dict:
    runs = json.loads(path.read_text())
    per_combo: dict[tuple[str, str], list[bool]] = {}
    failures: list[str] = []

    for entry in runs:
        case = cases.get(entry["case_id"])
        result = entry.get("result") or {}
        memo = result.get("memo") or {}
        citations = memo.get("citations") or []
        # Same convention as citation_integrity: only scored where the memo
        # was expected to make claims at all.
        if case is None or not case["expected"]["applies"] or not citations:
            continue

        label, current, prior = case_texts(case)
        grounded = True
        for citation in citations:
            outcome = check_citation(citation, ROOT, load_text, label, current, prior)
            if not outcome.grounded:
                grounded = False
                failures.append(f"{entry['case_id']} [{entry['applicability_variant']}/{entry['memo_variant']}]: {outcome.reason}")
                break

        combo = (entry["applicability_variant"], entry["memo_variant"])
        per_combo.setdefault(combo, []).append(grounded)

    return {"per_combo": per_combo, "failures": failures}


def main() -> None:
    cases = {c["id"]: c for c in json.loads(CASES_PATH.read_text())["cases"]}
    paths = [Path(a) for a in sys.argv[1:]] or sorted(RESULTS_DIR.glob("eval_run_*.json"))

    for path in paths:
        print(f"\n=== {path.name} ===")
        scored = score_run(path, cases)
        if not scored["per_combo"]:
            print("  (no scorable citations)")
            continue
        for combo, values in sorted(scored["per_combo"].items()):
            print(f"  applicability={combo[0]:12s} memo={combo[1]:12s} citation_grounded={sum(values)}/{len(values)}")
        for failure in scored["failures"]:
            print(f"    FAIL {failure}")


if __name__ == "__main__":
    main()
