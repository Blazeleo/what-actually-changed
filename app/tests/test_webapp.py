"""Tests for the FastAPI web UI backend. Forces the no-LLM stub fallback
(same pattern as test_graph_stub.py) so this suite stays fast and doesn't
need an API key - the real LLM-backed flow was verified manually end to
end through an actual browser (SSE stream, interrupt, decision, history,
document preview) rather than re-asserted here.
"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

# Fixtures are written at the app root so the suite does not depend on the
# working directory it is invoked from (README documents `pytest app/tests/`
# from the repository root).
APP_ROOT = Path(__file__).resolve().parents[1]

import index_copilot.nodes.applicability_screen as applicability_mod
import index_copilot.nodes.impact_mapper as impact_mod
import index_copilot.nodes.memo_drafter as memo_mod
import index_copilot.tools.feedback_log as feedback_log_mod
import index_copilot.webapp.run_store as run_store_mod
from index_copilot.webapp.app import app

client = TestClient(app)


def _force_stub_mode(monkeypatch):
    monkeypatch.setattr(applicability_mod, "is_configured", lambda: False)
    monkeypatch.setattr(impact_mod, "is_configured", lambda: False)
    monkeypatch.setattr(memo_mod, "is_configured", lambda: False)


def test_list_documents_returns_real_corpus_files():
    response = client.get("/api/documents")
    assert response.status_code == 200
    data = response.json()
    assert any(d["label"].endswith(".pdf") for d in data["provider_docs"])
    assert any(d["label"].startswith("sop_") for d in data["internal_ops"])


def test_document_raw_rejects_path_outside_corpus():
    response = client.get("/api/documents/raw", params={"path": "../pyproject.toml"})
    assert response.status_code == 404


def test_document_raw_rejects_nonexistent_file():
    response = client.get("/api/documents/raw", params={"path": "corpus/provider_docs/does-not-exist.pdf"})
    assert response.status_code == 404


def test_retrieve_returns_hits_with_kind_and_distance(monkeypatch):
    import index_copilot.webapp.app as app_mod
    from index_copilot.tools.vector_store import RetrievedChunk

    monkeypatch.setattr(
        app_mod,
        "retrieve",
        lambda q, k=4, glossary_k=4: [
            RetrievedChunk(document="SOP-001", locator="2.1 Free float", text="free float text", distance=0.1234, kind="sop"),
            RetrievedChunk(document="glossary", locator="Free float", text="definition", distance=0.2, kind="glossary"),
        ],
    )

    response = client.get("/api/retrieve", params={"query": "free float", "top_k": 4})
    assert response.status_code == 200
    data = response.json()
    assert data["query"] == "free float"
    assert [r["kind"] for r in data["results"]] == ["sop", "glossary"]
    assert data["results"][0]["distance"] == 0.1234
    assert data["results"][0]["document"] == "SOP-001"


def test_retrieve_rejects_empty_query():
    response = client.get("/api/retrieve", params={"query": "   "})
    assert response.status_code == 400


def test_retrieve_surfaces_retrieval_unavailable(monkeypatch):
    """No key / embedding outage must read as an explicit 503, never a faked
    empty result - same surface-the-failure principle as the pipeline nodes."""
    import index_copilot.webapp.app as app_mod
    from index_copilot.llm.client import LLMError

    def _raise(q, k=4, glossary_k=4):
        raise LLMError("OPENAI_API_KEY is not set")

    monkeypatch.setattr(app_mod, "retrieve", _raise)

    response = client.get("/api/retrieve", params={"query": "free float"})
    assert response.status_code == 503


def test_full_run_flow_reaches_interrupt_and_persists_history(monkeypatch, tmp_path):
    _force_stub_mode(monkeypatch)
    monkeypatch.setattr(run_store_mod, "HISTORY_PATH", tmp_path / "history.jsonl")
    # This test drives the real graph through analyst_signoff, which calls
    # record_decision() - without this, every test run silently appends a
    # stub-mode entry to the *real* data/feedback_log.jsonl. Confirmed live:
    # that exact leftover entry got surfaced as misleading "recent analyst
    # decision" context in an unrelated eval run and looked like a genuine
    # regression until traced back here.
    monkeypatch.setattr(feedback_log_mod, "LOG_PATH", tmp_path / "feedback_log.jsonl")

    create_resp = client.post(
        "/api/runs",
        json={"document_path": "corpus/provider_docs/ftse-china-a50-ground-rule-update-2019-02-22.pdf"},
    )
    assert create_resp.status_code == 200
    run_id = create_resp.json()["run_id"]

    stream_resp = client.get(f"/api/runs/{run_id}/stream")
    assert stream_resp.status_code == 200
    body = stream_resp.text
    assert "event: node" in body
    assert "event: interrupt" in body
    assert '"node": "watcher"' in body

    decision_resp = client.post(f"/api/runs/{run_id}/decision", json={"decision": "approved"})
    assert decision_resp.status_code == 200
    assert decision_resp.json()["decision"] == "approved"

    history_resp = client.get("/api/runs")
    assert history_resp.status_code == 200
    history = history_resp.json()
    assert len(history) == 1
    assert history[0]["run_id"] == run_id
    assert history[0]["decision"] == "approved"

    # created_at is when the run started; a reviewer coming back next quarter
    # is asking when it was signed off, which is a different moment.
    assert history[0]["decided_at"] is not None
    assert history[0]["decided_at"] >= history[0]["created_at"]

    detail_resp = client.get(f"/api/runs/{run_id}")
    assert detail_resp.status_code == 200
    assert detail_resp.json()["run_id"] == run_id


def test_history_entries_predating_decision_times_still_load(monkeypatch, tmp_path):
    """decided_at was added after runs had already been persisted without it.
    Old rows must keep loading rather than 500-ing the whole History page."""
    history_path = tmp_path / "history.jsonl"
    history_path.write_text(
        json.dumps(
            {
                "run_id": "legacy-run",
                "created_at": 1_700_000_000.0,
                "document_label": "old-notice.pdf",
                "prior_document_label": None,
                "applicability_variant": None,
                "memo_variant": None,
                "applicability_result": {"applies": True, "confidence": "high", "reasoning": "…"},
                "impact_result": None,
                "diff_result": None,
                "memo": None,
                "decision": "approved",
            }
        )
        + "\n"
    )
    monkeypatch.setattr(run_store_mod, "HISTORY_PATH", history_path)

    response = client.get("/api/runs")

    assert response.status_code == 200
    legacy = [r for r in response.json() if r["run_id"] == "legacy-run"]
    assert len(legacy) == 1
    assert legacy[0].get("decided_at") is None


def test_create_run_on_corrupted_pdf_returns_clean_422():
    """2-problem-framing.md's edge case list: a malformed document
    fetch must be said plainly, never surfaced as an opaque 500 or (worse)
    silently produce a memo from partial content."""
    corrupted = APP_ROOT / "corpus/provider_docs/_test_corrupted.pdf"
    corrupted.write_bytes(b"%PDF-1.4 this is not actually a valid pdf body")
    try:
        response = client.post(
            "/api/runs",
            json={"document_path": str(corrupted.relative_to(APP_ROOT))},
        )
    finally:
        corrupted.unlink()

    assert response.status_code == 422
    assert "corrupted" in response.json()["detail"].lower() or "not a valid" in response.json()["detail"].lower()


def test_document_text_on_corrupted_pdf_returns_clean_422():
    corrupted = APP_ROOT / "corpus/provider_docs/_test_corrupted2.pdf"
    corrupted.write_bytes(b"%PDF-1.4 garbage bytes, no real cross-reference table")
    try:
        response = client.get("/api/documents/text", params={"path": str(corrupted.relative_to(APP_ROOT))})
    finally:
        corrupted.unlink()

    assert response.status_code == 422


def test_decision_before_stream_is_rejected(monkeypatch, tmp_path):
    _force_stub_mode(monkeypatch)
    monkeypatch.setattr(run_store_mod, "HISTORY_PATH", tmp_path / "history.jsonl")

    create_resp = client.post(
        "/api/runs",
        json={"document_path": "corpus/provider_docs/ftse-china-a50-ground-rule-update-2019-02-22.pdf"},
    )
    run_id = create_resp.json()["run_id"]

    # Never streamed, so the run is still "created", not "awaiting_decision".
    decision_resp = client.post(f"/api/runs/{run_id}/decision", json={"decision": "approved"})
    assert decision_resp.status_code == 400
