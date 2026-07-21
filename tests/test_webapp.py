"""Tests for the FastAPI web UI backend. Forces the no-LLM stub fallback
(same pattern as test_graph_stub.py) so this suite stays fast and doesn't
need an API key - the real LLM-backed flow was verified manually end to
end through an actual browser (SSE stream, interrupt, decision, history,
document preview) rather than re-asserted here.
"""

from __future__ import annotations

from fastapi.testclient import TestClient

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

    detail_resp = client.get(f"/api/runs/{run_id}")
    assert detail_resp.status_code == 200
    assert detail_resp.json()["run_id"] == run_id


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
