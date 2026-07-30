"""In-memory tracking for in-flight runs, plus disk persistence for
completed ones.

A run's thread_id is just its run_id - one graph, one MemorySaver, many
concurrent threads, exactly how the CLI and eval runner already use it.
The in-memory dict only needs to survive one browser session (this is a
local demo tool, not a multi-user service); completed runs are appended to
data/run_history.jsonl so the History page survives a server restart.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from threading import Lock
from typing import Any, Literal

HISTORY_PATH = Path(__file__).resolve().parents[3] / "data/run_history.jsonl"

RunStatus = Literal["created", "running", "awaiting_decision", "completed"]


@dataclass
class RunRecord:
    run_id: str
    document_label: str
    prior_document_label: str | None
    applicability_variant: str | None
    memo_variant: str | None
    initial_state: dict[str, Any]
    status: RunStatus = "created"
    memo: dict[str, Any] | None = None
    final_state: dict[str, Any] | None = None
    created_at: float = field(default_factory=time.time)
    # When the analyst actually signed off. created_at is when the run started,
    # which is not the question a reviewer coming back next quarter is asking.
    decided_at: float | None = None


class RunStore:
    def __init__(self) -> None:
        self._runs: dict[str, RunRecord] = {}
        self._lock = Lock()

    def create(self, record: RunRecord) -> None:
        with self._lock:
            self._runs[record.run_id] = record

    def get(self, run_id: str) -> RunRecord | None:
        with self._lock:
            return self._runs.get(run_id)

    def set_status(self, run_id: str, status: RunStatus) -> None:
        with self._lock:
            if run_id in self._runs:
                self._runs[run_id].status = status

    def set_memo(self, run_id: str, memo: dict[str, Any]) -> None:
        with self._lock:
            if run_id in self._runs:
                self._runs[run_id].memo = memo

    def complete(self, run_id: str, final_state: dict[str, Any]) -> RunRecord | None:
        with self._lock:
            record = self._runs.get(run_id)
            if not record:
                return None
            record.status = "completed"
            record.final_state = final_state
            record.decided_at = time.time()
        self._persist(record)
        return record

    def _persist(self, record: RunRecord) -> None:
        HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
        entry = {
            "run_id": record.run_id,
            "created_at": record.created_at,
            "decided_at": record.decided_at,
            "document_label": record.document_label,
            "prior_document_label": record.prior_document_label,
            "applicability_variant": record.applicability_variant,
            "memo_variant": record.memo_variant,
            "applicability_result": (record.final_state or {}).get("applicability_result"),
            "impact_result": (record.final_state or {}).get("impact_result"),
            "diff_result": (record.final_state or {}).get("diff_result"),
            "memo": (record.final_state or {}).get("memo"),
            "decision": (record.final_state or {}).get("analyst_decision"),
        }
        with HISTORY_PATH.open("a") as f:
            f.write(json.dumps(entry) + "\n")


def read_history() -> list[dict[str, Any]]:
    if not HISTORY_PATH.exists():
        return []
    entries = []
    for line in HISTORY_PATH.read_text().splitlines():
        line = line.strip()
        if line:
            entries.append(json.loads(line))
    entries.sort(key=lambda e: e["created_at"], reverse=True)
    return entries


def read_history_entry(run_id: str) -> dict[str, Any] | None:
    for entry in read_history():
        if entry["run_id"] == run_id:
            return entry
    return None


store = RunStore()
