# Index Methodology Change Copilot

Handoff brief. Written 2026-07-19 so a fresh chat window has full context
without the conversation that produced it. Read this whole file before
writing code.

## What this is, in one paragraph

An agent system that reads index provider publications (ground rules
changes, review notices, consultations) and answers the question an index
operations analyst answers by hand today: *what changed, does it affect us,
and what do we do about it.* Provider-agnostic by design, demonstrated on
public FTSE Russell documents. It is simultaneously the capstone project for
an IIT Madras AI course (graded, **due 2026-08-02**) and will later become
one face of a personal portfolio site (`~/Desktop/Projects/satvik-site`,
see its `/lab` and `/cube` routes for the sibling project's tone: real,
verifiable, no faked numbers).

Two deadlines exist. The capstone is the real one. The portfolio face is
free packaging afterward, not a reason to add scope now.

## Why this project, specifically

Rejected alternatives and why, so this isn't re-litigated:

- **RBI regulatory-change copilot** — same shape, Indian banking domain.
  Good project, but FTSE Russell fits the builder's actual job (LSEG, index
  business adjacent) better and gives sharper interview authority.
- **Card dispute triage, credit memo assistant, AML alert triage** —
  considered and set aside as more demo-crowded fintech-agent genres.
  Notes on all four live only in the source conversation; not reproduced
  here because they're not the path taken.
- **A generic portfolio chatbot over a resume** — explicitly rejected
  earlier in the site's design process as too generic. This project exists
  partly *because* it is not that.

## The employer-adjacency hazard — read this before naming anything

The builder currently works at LSEG, whose group includes FTSE Russell.
Building a project publicly branded around a current employer's product
line is a real hazard: it can look like use of internal knowledge (even if
none is used), invites trademark friction, and raises "why is our engineer
shipping in our product domain" questions while job-hunting elsewhere.

**The fix, and it is mandatory, not optional polish:** frame this as a
**provider-agnostic index methodology change copilot**, architecturally
capable of ingesting any provider's documents (FTSE Russell, MSCI, S&P),
demonstrated on FTSE Russell's public documents as one corpus. The
README, the demo script, and any portfolio page must all say, plainly:

> Built entirely on publicly available documents. Not affiliated with,
> endorsed by, or built using non-public information from FTSE Russell,
> LSEG, or any index provider.

Project name is `index-copilot`, deliberately not FTSE-branded. Keep it
that way in code, repo name, and any public writeup.

## Hard content guardrail

**Ops-flavored, never trading-flavored.** The agent explains what changed
and what operational/procedural actions follow (update SOP X, review
tracked-index membership, flag a deadline). It must never estimate
rebalance flows, suggest positioning, or say anything that reads as
investment advice. This is both a legal/reputational guardrail and a
capstone safety-design requirement. If a feature idea starts to smell like
"what should we buy," cut it.

Second guardrail: **the agent drafts, a human decides.** Nothing it
produces is actionable without a sign-off step. This is not a checkbox,
it's the actual product framing for the target user.

## The user (persona for capstone Phase 1)

An index operations analyst at a fictional mid-size ETF issuer that tracks
a handful of FTSE indices. Today: an index provider notice or methodology
change lands, the analyst reads it, manually judges applicability, updates
internal SOPs / a rebalance checklist / an obligations register by hand,
and hopes nothing was missed before the next audit or client query. Every
step is manual and undocumented once done.

Secondary personas worth naming in the framing doc: benchmark
administration / compliance-adjacent staff at an asset manager, and (as
market context, not the build target) compliance consultancies who
currently hand-write "regulatory update" client notes.

Explicitly **not** the user: a large bank's enterprise regulatory-affairs
team (they buy Bloomberg/Thomson Reuters tooling, not a student project),
and anyone making trading decisions.

## Capstone requirements (source: course PDF, summarized)

Full source: `/Users/satvik/Downloads/FireShot/FireShot Capture 014 -
Capstone Project_ Design, Build, Evaluate an AI Agent_ -
[classroom.emeritus.org].pdf`. Due 2026-08-02, submitted 5:30pm, individual.

**Track choice:** Track A = LangChain or CrewAI framework. Track B =
framework-free / pure Python.

**Action item, do this first:** the plan below uses **LangGraph**
(LangChain's orchestration layer). Confirm with course materials/staff
that LangGraph qualifies under Track A before building on it. If it does
not clearly qualify, either get explicit sign-off or fall back to
LangChain proper with a lighter-weight state machine.

**Choose ONE industry scenario** (this project uses **Scenario 1: Business
Operations — AI Operations Copilot / Decision Support Only**). Safety
requirements for this scenario per the brief: must always require human
approval for medium/high risk actions, must explain confidence and
reasoning, must decline out-of-scope requests, and must show clear
escalation paths.

**Nine phases**, each maps to this project as follows:

1. **Understand the Problem & Define Success** (non-coding) — problem
   framing doc, persona (above), workflow mapping, success criteria, edge
   case enumeration. Deliverable, not code.
2. **Build a Basic Working Agent** (coding) — Python, CLI or basic
   frontend, input/output handling, basic conversation flow. → repo
   scaffold + a trivial end-to-end stub before anything smart is added.
3. **Make the Agent Smarter** (coding) — LLM integration, prompt
   engineering, structured comparison of prompt variants, error handling.
   → this is also where the capstone's required prompt-comparison
   deliverable gets produced.
4. **Add Knowledge & Retrieval** (coding) — embeddings, RAG, vector DB
   (Chroma/FAISS/Pinecone), retrieval quality testing. → the impact-mapper
   node, RAG over the internal ops corpus.
5. **Enable Tool Usage** (coding) — tool/function calling, guardrails,
   error handling. → document fetcher, policy search, index register,
   wrapped as MCP servers (see below).
6. **Planning, Memory & Context** (coding) — task decomposition,
   conversation state, short/long-term memory, multi-turn interaction. →
   LangGraph checkpointer; the graph's own state is the memory story.
7. **Adaptive Behavior** (coding) — feedback collection, behavior
   adjustment, explaining adaptation. → analyst sign-off/rejection at the
   interrupt node feeds back into future applicability screening; keep
   this simple and honestly scoped, do not oversell it.
8. **Deployment Readiness** (coding) — packaging, environment management,
   logging, tracing, latency/error capture, graceful failure handling. →
   structured logging on every node, a documented run command, explicit
   failure modes (e.g. document fetch fails → say so, don't hallucinate).
9. **Evaluation & Engineering Review** (coding) — test harness, evaluation
   prompts, quality/consistency metrics, before/after improvement capture.
   → the labeled test set and eval report, see below. **This is worth more
   than a fifth agent node.** Do not shortchange it for extra pipeline
   complexity.

**Required deliverables package:**

1. Working AI Agent
2. Problem Framing Document (1-2 pages)
3. Demo Script — 3-5 **forced** interactions, plus evidence (logs/screenshots)
4. Evaluation Report
5. Engineering & Product Justification

Plus, listed separately in Submission Guidelines and in the "Required
Method (Prompt Comparison Rule)" callout: a **prompt comparison table** —
same test set, 2-3 variants, Prompt → Output → What Improved/Worsened.

**"Forced", not "recorded"** — verified word-for-word against the source
PDF on 2026-07-26. An earlier pass of this file summarized it as "recorded
interactions", which is the conventional phrasing for this deliverable and
so is easy to write by reflex; the source does not use the word anywhere.
The required evidence format is explicitly "logs/screenshots". *Forced*
means the interactions are predetermined scenarios that drive the agent
down specific paths — a refusal, an escalation, a coverage gap — rather
than free-form use, because those behaviours will not show up on their own.
`3-demo-script.md` is built this way already.

**Submission format:** one zip named `Capstone_Project_[Your Name].zip`.
Not a repository link — any git remote is portfolio, not submission.

**What graders are evaluating for:** engineering judgment, reliability,
explainability, safety-first design, and *practical usefulness* — the
brief explicitly warns against "hyped buzzword implementation" with no
real use. Keep every architectural choice defensible in one sentence of
"why," not "because it's the trendy pattern."

## Architecture

Four LangGraph nodes, deliberately not more. Scope discipline matters more
than agent count for both the grade and the portfolio story.

```
watcher → applicability_screen → impact_mapper → memo_drafter → [interrupt: analyst sign-off]
```

1. **Watcher** — ingest a new provider notice or ground-rules version;
   diff against the prior version. **Deterministic text diffing**, not an
   LLM asked to spot changes. LLMs are for judgment steps, not this one.
2. **Applicability screen** — does this notice apply to *our* tracked
   indices? Reads the document's stated scope (e.g. "all FTSE UK Index
   Series constituents") against the fictional firm's index register.
3. **Impact mapper** — RAG over the internal corpus (fictional firm's
   SOPs, index register, ops calendar) to surface affected internal
   procedures. This is Phase 4's RAG requirement.
4. **Memo drafter** — produces an impact memo. **Every claim must cite
   both** the source notice paragraph and the internal SOP section it
   touches. Deadline extraction is parsed from the document, not
   LLM-estimated.

Then a **LangGraph interrupt** node: nothing is marked actionable without
explicit analyst sign-off. The checkpointer persisting state across this
interrupt is the Phase 6 memory story — don't build a separate memory
system on top of it.

## Tooling: MCP

Wrap the watcher's document fetcher, the applicability screen's index
register lookup, and the impact mapper's policy search as **MCP servers**,
not inline functions. Justification for the grader and for real use: the
same tools then work from this agent *and* from any other MCP client
(Claude Desktop, etc.) without rewriting. This is the Phase 5 tool-usage
requirement, done in a way that has a genuine reason beyond "MCP is asked
for in the brief."

## Data sourcing — verify before building

**Action item, do this before writing the ingestion code:** confirm the
specific FTSE Russell documents needed are actually public, not behind a
client login:

- Ground Rules documents for at least one index (e.g. FTSE UK Index
  Series, or FTSE 100) — defines eligibility, free-float, nationality
  rules, corporate-action treatment.
- At least one real, recent **review notice** or **index review result**
  (quarterly reviews are scheduled public events).
- Ideally, **two historical versions** of the same ground rules document,
  far enough apart to contain a real methodology change, to build the
  diff logic and the evaluation test set against a genuine change rather
  than a fabricated one.

If historical versions aren't obtainable, the evaluation set can pair one
real current document against a small number of fabricated "prior version"
diffs — note this compromise explicitly in the evaluation report if it
happens, rather than silently.

The **internal ops corpus** (fictional ETF issuer's SOPs, index register,
ops calendar) is authored, not sourced. Keep it small and specific rather
than broad and generic — a handful of realistic SOP documents beats twenty
thin ones.

## Evaluation plan (Phase 9)

- Build a **labeled test set** from real historical FTSE Russell changes:
  for each, the "correct" answer is which internal SOPs/indices should be
  flagged as affected. Score the pipeline's output against this.
- **Prompt comparison table**: 2-3 prompt variants for the memo drafter
  (and/or applicability screen) run against the same test set, scored on
  the same rubric. This satisfies both the Phase 3 and Phase 9
  requirements and produces the required Prompt Engineering Doc.
- Track: did it correctly identify applicability, did it find the right
  SOP sections, did every claim actually cite a real source (no
  uncited/hallucinated claims — this is checkable by hand), latency,
  failure modes observed.
- The Engineering & Product Justification deliverable should explicitly
  address: why LangGraph over a simpler chain, why these four nodes and
  not more, why MCP, and what the safety/escalation design is for
  Scenario 1's non-transactional requirement.

## Stack

- Python, LangGraph (pending Track A confirmation above)
- Chroma or FAISS for the vector store (either is fine, pick one and move
  on, don't burn time comparing)
- MCP servers for the three tools listed above
- LLM: whatever the course provides access to / the builder already has
  configured elsewhere in these projects
- Structured logging from day one (Phase 8), not retrofitted at the end

## Build order against the 2026-08-02 deadline

**Week 1 (by ~2026-07-26):**
- Confirm LangGraph/Track A eligibility (first thing, blocks nothing else
  but resolve it early)
- Confirm document availability (also first-day)
- Write the Phase 1 problem framing doc (persona, workflow, success
  criteria, edge cases) — this is a non-coding deliverable, do it for real
  rather than as an afterthought, it's graded
- Repo scaffold (this directory), basic agent loop stub (Phase 2)
- Pull first corpus: one ground rules PDF, one real review notice, one
  historical pair if obtainable
- Basic RAG over internal corpus working end to end (Phase 4, minimum
  viable)

**Week 2 (by 2026-08-02):**
- Applicability screen + impact mapper + memo drafter nodes complete
- Interrupt / sign-off node (Phase 6/7)
- MCP wrapping (Phase 5)
- Logging, packaging, failure handling (Phase 8)
- Build the labeled eval set, run the prompt comparison, write the
  evaluation report (Phase 9) — start this with enough runway left, it is
  not a last-day task
- Record the 3-5 demo interactions
- Write Prompt Engineering Doc and Engineering & Product Justification
- Submit

**After submission:** the demo script and evaluation report become the
content for this project's face on the portfolio site. No new scope
should be added to the capstone build in service of the portfolio; the
portfolio adapts to what was actually built and evaluated.

## Repo scaffold (already created)

```
index-copilot/
  docs/design/brief.md                  <- this file
  README.md                 <- short, points here, will get the public
                                disclaimer language once the repo goes public
  app/src/index_copilot/
    graph/                  <- LangGraph graph definition, state schema
    nodes/                  <- watcher, applicability_screen, impact_mapper,
                                memo_drafter, one file each
    tools/                  <- tool implementations before/behind MCP wrapping
    mcp_servers/             <- MCP server definitions for the three tools
  app/corpus/
    provider_docs/          <- FTSE Russell public PDFs (ground rules,
                                review notices) as fetched, plus a
                                SOURCES.md logging exactly where each came
                                from and the date fetched
    internal_ops/           <- authored fictional SOPs, index register,
                                ops calendar
  app/evals/
    test_set/                <- labeled test cases built from historical
                                changes
    results/                 <- eval run outputs, prompt comparison results
  docs/
    01-problem-framing.md    <- Phase 1 deliverable
    02-prompt-engineering.md <- Phase 3/9 deliverable
    03-evaluation-report.md  <- Phase 9 deliverable
    04-engineering-justification.md
  app/scripts/                  <- one-off ingestion / diff / eval-runner scripts
  app/tests/                    <- normal unit tests, separate from app/evals/
```

## First three actions for a fresh session

1. Confirm LangGraph counts under Track A (check course materials/forum;
   if unclear, treat as blocking and ask the course, don't guess).
2. Fetch and verify accessibility of the FTSE Russell documents listed
   under Data sourcing above; log each in
   `app/corpus/provider_docs/SOURCES.md` with URL and fetch date.
3. Write `2-problem-framing.md` using the persona and scenario
   already decided above, then start the Phase 2 basic-agent stub.

Do not re-litigate the scenario choice, the provider-agnostic framing, or
the ops-not-trading guardrail — those were decided deliberately and are
load-bearing for both the grade's safety-design criterion and the
project's real-world defensibility.
