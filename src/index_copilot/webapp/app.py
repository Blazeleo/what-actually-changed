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
from index_copilot.llm.client import LLMError, is_configured
from index_copilot.tools.document_fetcher import fetch_document
from index_copilot.tools.vector_store import retrieve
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
    # demo_inputs are the notice texts the documented demo interactions run
    # on, exported from the labeled eval cases. They were CLI-only, so
    # interactions 3-5 could not be reproduced in the UI at all - and
    # interaction 5's relevance gate is the one the demo script explicitly
    # says is best seen there.
    return {
        "provider_docs": _list_dir("provider_docs") + _list_dir("demo_inputs"),
        "internal_ops": _list_dir("internal_ops"),
    }


@app.get("/api/register")
def get_register():
    """Structured view of corpus/internal_ops/index_register.md's fund
    table, for the Documents page and as a fund list the Applicability
    stage page can render before any run has produced fund_screening data.
    Parses the markdown table rather than duplicating the data in code, so
    the register file stays the single source of truth."""
    from index_copilot.tools.index_register import load_index_register

    funds = []
    for line in load_index_register().splitlines():
        line = line.strip()
        if not line.startswith("|") or line.startswith("|---"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) != 5 or cells[0] in ("Fund", ""):
            continue
        fund, index, isin, aum, inception = cells
        funds.append(
            {"fund": fund, "index": index, "isin": isin, "aum": aum, "inception": inception}
        )
    return {"funds": funds}


@app.get("/api/config")
def get_config():
    """Whether an LLM key is configured at all. Every LLM-backed node
    (applicability_screen, impact_mapper, memo_drafter) already degrades to
    a deterministic stub/fallback rather than crashing when it isn't -
    correct, but it used to fail silent-ish: the fallback reasoning text
    was only ever visible buried in a node's own state, never surfaced as
    a plain "you are not looking at real analysis right now" warning
    up front. The frontend polls this once to show that banner."""
    return {"llm_configured": is_configured()}


def _safe_resolve(relative_path: str) -> Path:
    """Only ever serve files inside corpus/ - this is a path parameter
    coming from the browser, so it gets the same treatment as any other
    untrusted input regardless of "it's just running on my laptop"."""
    candidate = (ROOT / relative_path).resolve()
    if not candidate.is_relative_to(CORPUS_DIR) or not candidate.is_file():
        # Now that the frontend surfaces `detail` verbatim, "Not found" on its
        # own tells the reader nothing about what was not found. Names the file
        # without confirming whether an out-of-corpus path exists on disk.
        raise HTTPException(
            404, f"No document named {Path(relative_path).name} in the corpus."
        )
    return candidate


@app.get("/api/documents/raw")
def get_document_raw(path: str):
    resolved = _safe_resolve(path)
    media_type = mimetypes.guess_type(str(resolved))[0] or "application/octet-stream"
    return FileResponse(resolved, media_type=media_type)


@app.get("/api/documents/text")
def get_document_text(path: str):
    resolved = _safe_resolve(path)
    return {"text": _fetch_or_422(resolved)}


# ---------------------------------------------------------------- retrieval

@app.get("/api/retrieve")
def retrieve_corpus(query: str, top_k: int = 4):
    """Direct similarity search over the internal SOP corpus + methodology
    glossary - the same retrieval the impact mapper runs, exposed on its own
    so an analyst can explore what the corpus holds without kicking off a
    full pipeline run.

    This is raw similarity search (lower distance = closer). It deliberately
    does NOT apply the impact mapper's relevance gate, so a hit here means
    "semantically nearest", not "confirmed to govern a change". The `kind`
    field ("sop" vs "glossary") travels with every hit for the same reason
    it does everywhere else: a glossary definition explains a term, it is
    never evidence an internal SOP covers something.
    """
    q = query.strip()
    if not q:
        raise HTTPException(400, "query must not be empty")
    top_k = max(1, min(top_k, 10))
    try:
        hits = retrieve(q, k=top_k, glossary_k=top_k)
    except LLMError as exc:
        # No API key configured, or an embedding outage - surface it as an
        # explicit "retrieval unavailable", never a faked empty result.
        raise HTTPException(503, f"Retrieval unavailable: {exc}")
    return {
        "query": q,
        "results": [
            {
                "document": h.document,
                "locator": h.locator,
                "text": h.text,
                "distance": round(h.distance, 4),
                "kind": h.kind,
            }
            for h in hits
        ],
    }


# --------------------------------------------------------------------- runs

class CreateRunRequest(BaseModel):
    document_path: str
    prior_document_path: str | None = None
    applicability_variant: str | None = None
    memo_variant: str | None = None


def _fetch_or_422(path: Path) -> str:
    """fetch_document, but a malformed/corrupted file becomes a clean 422
    for the analyst rather than an unhandled 500. This is a system
    boundary - the file on disk isn't guaranteed to be a well-formed PDF -
    and docs/01-problem-framing.md's edge case list is explicit that a
    failed document fetch must be said plainly, never surfaced as a
    silent or opaque failure."""
    try:
        return fetch_document(str(path))
    except FileNotFoundError:
        raise HTTPException(404, f"Document not found: {path.name}")
    except Exception as exc:  # noqa: BLE001 - any parse failure is the same analyst-facing case
        raise HTTPException(
            422,
            f"Could not read {path.name} - the file may be corrupted or not a valid document ({exc}).",
        )


@app.post("/api/runs")
def create_run(req: CreateRunRequest):
    document_path = _safe_resolve(req.document_path)
    document_text = _fetch_or_422(document_path)
    prior_text = None
    prior_label = None
    if req.prior_document_path:
        prior_path = _safe_resolve(req.prior_document_path)
        prior_text = _fetch_or_422(prior_path)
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
