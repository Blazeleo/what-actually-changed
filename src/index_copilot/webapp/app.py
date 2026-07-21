"""FastAPI backend for the web UI. Pure JSON + SSE API - the React app in
frontend/ is the only consumer, no server-rendered templates.

Reuses build_graph() directly rather than re-implementing pipeline logic:
the whole point of the graph/node split is that a new caller (this API,
same as the CLI and the eval runner before it) doesn't need to know how
the nodes work internally.
"""

from __future__ import annotations

import json
import mimetypes
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from langgraph.types import Command
from pydantic import BaseModel

from index_copilot.graph.build import build_graph
from index_copilot.tools.document_fetcher import fetch_document
from index_copilot.webapp.run_store import RunRecord, read_history, read_history_entry, store

ROOT = Path(__file__).resolve().parents[3]
CORPUS_DIR = ROOT / "corpus"

app = FastAPI(title="index-copilot")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

graph = build_graph()


# ---------------------------------------------------------------- documents

def _doc_kind(path: Path) -> str:
    suffix = path.suffix.lower()
    return {"pdf": "pdf", "html": "html", "md": "md"}.get(suffix.lstrip("."), "text")


def _list_dir(subdir: str) -> list[dict]:
    directory = CORPUS_DIR / subdir
    if not directory.exists():
        return []
    return [
        {
            "path": str(path.relative_to(ROOT)),
            "label": path.name,
            "kind": _doc_kind(path),
            "size": path.stat().st_size,
        }
        for path in sorted(directory.iterdir())
        if path.is_file() and not path.name.startswith(".")
    ]


@app.get("/api/documents")
def list_documents():
    return {
        "provider_docs": _list_dir("provider_docs"),
        "internal_ops": _list_dir("internal_ops"),
    }


def _safe_resolve(relative_path: str) -> Path:
    """Only ever serve files inside corpus/ - this is a path parameter
    coming from the browser, so it gets the same treatment as any other
    untrusted input regardless of "it's just running on my laptop"."""
    candidate = (ROOT / relative_path).resolve()
    if not candidate.is_relative_to(CORPUS_DIR) or not candidate.is_file():
        raise HTTPException(404, "Not found")
    return candidate


@app.get("/api/documents/raw")
def get_document_raw(path: str):
    resolved = _safe_resolve(path)
    media_type = mimetypes.guess_type(str(resolved))[0] or "application/octet-stream"
    return FileResponse(resolved, media_type=media_type)


@app.get("/api/documents/text")
def get_document_text(path: str):
    resolved = _safe_resolve(path)
    return {"text": fetch_document(str(resolved))}


# --------------------------------------------------------------------- runs

class CreateRunRequest(BaseModel):
    document_path: str
    prior_document_path: str | None = None
    applicability_variant: str | None = None
    memo_variant: str | None = None


@app.post("/api/runs")
def create_run(req: CreateRunRequest):
    document_path = _safe_resolve(req.document_path)
    document_text = fetch_document(str(document_path))
    prior_text = None
    prior_label = None
    if req.prior_document_path:
        prior_path = _safe_resolve(req.prior_document_path)
        prior_text = fetch_document(str(prior_path))
        prior_label = prior_path.name

    initial_state: dict = {
        "document_path": req.document_path,
        "document_text": document_text,
        "prior_document_text": prior_text,
    }
    if req.applicability_variant:
        initial_state["applicability_prompt_variant"] = req.applicability_variant
    if req.memo_variant:
        initial_state["memo_prompt_variant"] = req.memo_variant

    run_id = str(uuid4())
    store.create(
        RunRecord(
            run_id=run_id,
            document_label=document_path.name,
            prior_document_label=prior_label,
            applicability_variant=req.applicability_variant,
            memo_variant=req.memo_variant,
            initial_state=initial_state,
        )
    )
    return {"run_id": run_id}


_NODE_STATE_KEY = {
    "watcher": "diff_result",
    "applicability_screen": "applicability_result",
    "impact_mapper": "impact_result",
    "memo_drafter": "memo",
}


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


def _run_generator(run_id: str):
    record = store.get(run_id)
    if not record:
        yield _sse("error", {"message": "unknown run_id"})
        return

    store.set_status(run_id, "running")
    config = {"configurable": {"thread_id": run_id}}

    for chunk in graph.stream(record.initial_state, config, stream_mode="updates"):
        if "__interrupt__" in chunk:
            memo = chunk["__interrupt__"][0].value["memo"]
            store.set_memo(run_id, memo)
            store.set_status(run_id, "awaiting_decision")
            yield _sse("interrupt", {"memo": memo})
            return

        node_name, node_state = next(iter(chunk.items()))
        key = _NODE_STATE_KEY.get(node_name)
        yield _sse("node", {"node": node_name, "state": node_state.get(key) if key else None})

    # analyst_signoff always calls interrupt() - see graph/build.py - so the
    # loop above always returns via the __interrupt__ branch; there is no
    # path that falls through to here in the current graph design.


@app.get("/api/runs/{run_id}/stream")
def stream_run(run_id: str):
    return StreamingResponse(_run_generator(run_id), media_type="text/event-stream")


class DecisionRequest(BaseModel):
    decision: str


@app.post("/api/runs/{run_id}/decision")
def decide_run(run_id: str, req: DecisionRequest):
    record = store.get(run_id)
    if not record or record.status != "awaiting_decision":
        raise HTTPException(400, "Run is not awaiting a decision")

    config = {"configurable": {"thread_id": run_id}}
    final_state = None
    for chunk in graph.stream(Command(resume=req.decision), config, stream_mode="updates"):
        _node_name, node_state = next(iter(chunk.items()))
        final_state = node_state

    completed = store.complete(run_id, final_state or {})
    return {
        "run_id": run_id,
        "decision": req.decision,
        "final_state": final_state,
        "document_label": completed.document_label if completed else None,
    }


@app.get("/api/runs")
def list_runs():
    return read_history()


@app.get("/api/runs/{run_id}")
def get_run(run_id: str):
    entry = read_history_entry(run_id)
    if not entry:
        raise HTTPException(404, "Run not found")
    return entry


def main() -> None:
    import uvicorn

    uvicorn.run("index_copilot.webapp.app:app", host="127.0.0.1", port=8000, reload=False)


if __name__ == "__main__":
    main()
