# index-copilot

An agent that reads index provider methodology documents (ground rules
changes, review notices) and drafts an impact memo for an index operations
team: what changed, does it affect us, what SOPs does it touch, what's the
deadline. Every claim is cited back to its source document and section.
A human always signs off before anything is marked actionable.

Provider-agnostic by design. Demonstrated on public FTSE Russell documents.

> Built entirely on publicly available documents. Not affiliated with,
> endorsed by, or built using non-public information from FTSE Russell,
> LSEG, or any index provider.

See `app/corpus/provider_docs/SOURCES.md` for exactly what was used and where
it came from.

Full project brief, architecture, capstone requirements mapping, and build
plan: see [`docs/design/brief.md`](./docs/design/brief.md). Remaining work and
the improvement backlog (Tier 2 correctness, Tier 3 portfolio): see
[`docs/design/roadmap.md`](./docs/design/roadmap.md).

## Status

All coding phases (2–5, 7, 9) and the required deliverable docs are done:

- **Phase 2** — four-node LangGraph pipeline (`watcher` → `applicability_screen`
  → `impact_mapper` → `memo_drafter`) with a real `interrupt`/sign-off node
  and a `MemorySaver` checkpointer.
- **Phase 3** — real LLM calls (OpenAI, via the course's Vocareum proxy) in
  `applicability_screen` and `memo_drafter`, with 2–3 selectable prompt
  variants each and graceful no-key/failure fallbacks.
- **Phase 4** — RAG over the internal SOP corpus (Chroma + OpenAI
  embeddings) in `impact_mapper`, with a self-reconciling index and an
  LLM-judged relevance gate: a retrieved SOP only counts as coverage if the
  gate judges it actually governs the change, and rejected candidates are
  kept and explained (not silently dropped) so an honest "no SOP covers
  this" gap is distinguishable from a real match. See
  [`5-evaluation-report.md`](5-evaluation-report.md) for the
  before/after this produced.
- **Phase 5** — the document fetcher, index register lookup, and internal
  policy search wrapped as a real MCP server (`mcp_servers/server.py`),
  usable from this agent or any other MCP client without duplicating logic.
- **Phase 7** — a minimal, deliberately-not-oversold feedback loop
  (`tools/feedback_log.py`): every analyst approve/reject decision is
  logged, and topically similar past decisions are surfaced as extra
  context (not a rule to follow) to `applicability_screen` on future runs.
  Plain keyword overlap, no embeddings, no trained weights.
- **Phase 9** — a labeled eval set of 9 real cases, a runner
  (`app/scripts/run_eval.py`), and a genuine prompt comparison that changed
  the shipped default (see `4-prompt-comparison.md`). Six scored
  metrics, including `citation_grounded`, which checks that a citation's
  quote actually appears in the document it names — not just that the
  fields are filled in.

Beyond the graded phases: a web UI (FastAPI + React) that streams each
node's execution live as it runs, lets you browse the corpus documents,
and keeps a persistent history of past runs. See "Web UI" below.

Deliverable docs: [`2-problem-framing.md`](2-problem-framing.md),
[`4-prompt-comparison.md`](4-prompt-comparison.md),
[`5-evaluation-report.md`](5-evaluation-report.md),
[`6-engineering-justification.md`](6-engineering-justification.md),
[`3-demo-script.md`](3-demo-script.md).

## Setup

All code lives in `app/`; everything at the top level is a submission
document. Run these from the repository root:

```
python3.11 -m venv .venv
source .venv/bin/activate
pip install -e app                    # pyproject.toml lives in app/
cp app/.env.example app/.env          # then fill in OPENAI_API_KEY (and
                                      # OPENAI_BASE_URL if your key is issued
                                      # through a proxy, e.g. Vocareum)
```

Without a key, every LLM/RAG-backed node falls back to a deterministic
stub — the pipeline, CLI, and test suite all still run.

## Run it

```
index-copilot --document path/to/notice.pdf --prior-document path/to/prior-version.pdf
```

Or try it against the real worked example already in the repo:

```
index-copilot \
  --document app/corpus/provider_docs/ftse-uk-index-series-ground-rules-v17.1-2026-04.pdf \
  --prior-document app/corpus/provider_docs/ftse-uk-index-series-ground-rules-v15.2-2021-12.pdf
```

`--applicability-prompt-variant` / `--memo-prompt-variant` select among the
variants defined in `app/src/index_copilot/prompts/`. See
[`3-demo-script.md`](3-demo-script.md) for real, run-it-yourself
transcripts covering the positive, negative, and honest-gap cases.

## Tests and eval

```
pytest app/tests/                  # fast, deterministic, no API key needed
python app/scripts/run_eval.py     # real pipeline against the labeled test set,
                               # requires OPENAI_API_KEY - see 5-evaluation-report.md
python app/scripts/score_grounding.py   # scores citation_grounded over runs already
                               # on disk - pure text processing, no API key
```

## Web UI

```
# terminal 1
uvicorn index_copilot.webapp.app:app --reload --port 8000
# terminal 2
cd app/frontend && npm install && npm run dev
```

Open http://localhost:5173. See
[`app/frontend/README.md`](app/frontend/README.md) for what each page does; the
backend is `app/src/index_copilot/webapp/app.py`, which calls the same
`build_graph()` the CLI and eval runner use - no separate implementation.

## MCP server

```
python -m index_copilot.mcp_servers.server
```

See [`app/src/index_copilot/mcp_servers/README.md`](app/src/index_copilot/mcp_servers/README.md)
for connecting it to Claude Desktop or another MCP client.
