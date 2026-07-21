# index-copilot web UI (frontend)

React (Vite) app for the index-copilot web UI. Three pages:

- **New Run** — pick a document, watch the four LangGraph nodes execute
  live (via SSE), then approve/reject the drafted memo at the sign-off gate.
- **Documents** — browse and preview the provider documents and internal
  SOPs in `corpus/`.
- **History** — past runs, persisted server-side to `data/run_history.jsonl`.

No server-rendered pages, no separate build tooling beyond Vite - this is
a plain SPA that talks to the FastAPI backend in
`src/index_copilot/webapp/` over `/api/*`.

## Run it (development)

Two processes, both from the project root unless noted:

```
# terminal 1 - backend
source .venv/bin/activate
uvicorn index_copilot.webapp.app:app --reload --port 8000

# terminal 2 - frontend
cd frontend
npm install   # first time only
npm run dev
```

Open http://localhost:5173. Vite proxies `/api/*` to the backend (see
`vite.config.js`) so the app never hardcodes a backend port.

## Notes

- The graph's `interrupt()` sign-off is real, not simulated: the SSE
  stream genuinely ends when the pipeline reaches it, and nothing is
  written to history until `/api/runs/{id}/decision` is called.
- `GraphView` maps LangGraph's `stream_mode="updates"` events directly
  onto the five pipeline nodes; see `src/index_copilot/webapp/app.py`'s
  `_run_generator` for the exact event contract.
