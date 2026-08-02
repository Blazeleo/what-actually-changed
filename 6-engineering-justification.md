# Engineering & Product Justification

Required capstone deliverable. Addresses, in order: why LangGraph, why
these four nodes and not more, why MCP, and the Scenario 1 safety/
escalation design — plus the general "why" behind choices that turned out
differently than planned once real data existed.

## Why LangGraph over a simpler chain

The one property this project cannot compromise on is the interrupt: no
memo is ever actionable without an explicit human decision, and that
decision has to survive whatever gap exists between "memo drafted" and "an
analyst gets to it." A plain prompt chain has no first-class way to pause
mid-execution and resume later from the same state — you'd have to build
your own persistence layer for "which memos are pending sign-off" on top of
it, which is exactly the kind of bespoke state-management code LangGraph's
`interrupt()` + checkpointer already solves correctly. Using LangGraph here
isn't reaching for a trendy framework; it's using the one piece of the
framework (durable interrupt/resume) that a from-scratch chain would have
to reinvent, and reinvent worse under a deadline.

The checkpointer (`MemorySaver`) is also the entire Phase 6 memory story —
see `graph/build.py`. No separate memory system was built on top of it,
deliberately: state surviving the interrupt is memory, and adding a second
mechanism would be complexity with no corresponding capability gain.

## Why four nodes, not more

`watcher → applicability_screen → impact_mapper → memo_drafter` maps
one-to-one onto the four judgment calls an analyst actually makes reading a
notice: what changed, does it apply, what does it touch internally, what's
the takeaway. Every node that was tempting to add during the build turned
out to be a sub-step of one of these four, not a fifth judgment:

- A separate "deadline extraction" node was considered and rejected —
  deadline extraction is deterministic (`tools/deadline_extraction.py`) and
  lives inside `memo_drafter`, called before the LLM prompt is built, not
  as its own graph node. Splitting it out would have added graph plumbing
  for a function call, not a new decision.
- A separate "citation validator" node was considered — instead,
  `memo_drafter` anchors the watcher's real diff citations onto the memo
  deterministically (`_anchored_diff_citations`) regardless of what the
  LLM returns, and validates/dedupes the LLM's own citations inline. Same
  reasoning: validation is a property of the drafting step, not an
  independent stage.

Scope discipline mattered more than it might look like on paper: the
eval work in Phase 9 (building 8 real labeled cases, running a genuine
prompt comparison, catching a real regex gap, and — critically — declining
to add a RAG confidence threshold that the data didn't actually support)
took real effort that a fifth pipeline node would have crowded out. That
tradeoff was made deliberately, per `docs/design/brief.md`'s own instruction that
evaluation quality outweighs pipeline complexity for this scenario.

## Why MCP

Three tools were wrapped as an MCP server (`mcp_servers/server.py`):
`fetch_document`, `lookup_index_register`, `search_internal_policies`. The
graph itself doesn't call them through the MCP protocol — the nodes call
the same underlying functions directly and in-process, because there's no
reason to pay IPC/protocol overhead for a call the graph makes on every
run. The MCP server exists so a *different* client — Claude Desktop, a
different agent, a one-off analyst script — can use the exact same index
register lookup or policy search without anyone re-implementing it. This
was verified concretely, not just asserted: `app/tests/test_mcp_server.py`
calls the tools through the real MCP `call_tool` path, and the server
process was confirmed to start and serve over stdio independently of the
graph. The justification only holds if there's genuinely one
implementation shared by both call paths — there is (`tools/`), by
construction.

![Retrieval results ranked by embedding distance, top hit SOP-001 2.1 Free float at 0.8012.](evidence/screens/retrieval.png)

*Raw semantic retrieval over the chunked internal corpus. A hit here means
"nearest", not "governs" — which is exactly why the next section exists.*

## Why an LLM-judged relevance gate, not a distance threshold

`impact_mapper`'s retrieval answers "what are the closest SOP sections to
this change?" — but the question the pipeline actually needs answered is
"does any SOP *govern* this change?", and those are not the same question. A
vector search returns its top-k by embedding distance whether or not any
candidate is truly relevant, so a genuinely uncovered change (a real
coverage gap) came back with a confident-looking SOP citation,
indistinguishable in the output from a true match.

The obvious fix — reject any hit past some distance cutoff — was tried and
rejected on evidence, not taste: the one eval case with a genuinely correct
SOP match sits at cosine distance **0.96**, *worse* than two
wrong-but-confident matches at 0.72 and 0.76. Any threshold tight enough to
cut the false positives also cuts the real match. On this corpus, distance
simply doesn't separate "relevant" from "near", and picking a number that
happened to work on eight cases would be overfitting, not engineering.

So the disambiguation is made a **judgment, not a number**: after retrieval,
a single-purpose LLM gate (`prompts/relevance.py`) reads each candidate
against what changed and rules `governs` / `uncertain` / `unrelated`. Only
`governs` counts as coverage; the rest are kept in `ImpactResult.screened_out`
**with the gate's own reason**, never silently dropped — an analyst (and an
auditor) can see what was considered and why it was rejected. When nothing
survives, the agent reports an honest "this applies, but no SOP covers it"
gap rather than a false-confident citation. It is deliberately a separate
call from the memo drafter: the drafter writes prose for a human; the gate
decides a structural fact (coverage vs gap) that everything downstream
depends on, so it is isolated, independently unit-tested
(`app/tests/test_impact_mapper.py`: governs / uncertain / unrelated / gate-call
failure / missing-assessment), and independently scored in the eval.

Measured effect, headline eval combo, before → after: SOP-match correctness
**4/7 → 5/7**, with the flagship free-float match preserved and citation
integrity held (a provider-document grounding fallback keeps a correctly-
found gap from leaving the memo uncited). One residual case is reported
honestly as a defensible labeling disagreement rather than force-fit — see
`5-evaluation-report.md`. This is the specific, principled alternative
the evaluation report named when it declined the distance threshold; the
gate is that alternative, built and measured.

## Safety and escalation design (Scenario 1: decision support, not action)

Scenario 1 requires: human approval for medium/high-risk actions, explained
confidence and reasoning, declining out-of-scope requests, and clear
escalation paths. Each maps to a concrete, tested mechanism, not a
disclaimer:

- **Human approval** — the `interrupt()` node. `MemoDraft.requires_signoff`
  is always `True` for an applicable document; nothing downstream treats a
  drafted memo as actionable until `analyst_signoff` returns a decision.
  This is a graph-structural guarantee, not a convention a node could
  accidentally skip.
- **Explained confidence and reasoning** — `ApplicabilityResult.reasoning`
  and `.confidence` are populated on every run, LLM-backed or stub. When the
  LLM call itself fails, the result says so explicitly
  (`error` field, `applicability_screen.py`) rather than defaulting to a
  silent "doesn't apply" — a failure is never allowed to look identical to
  a considered negative.
- **Declining out-of-scope requests** — verified with a real case, not a
  hypothetical: `app/evals/test_set/cases.json`'s `china_a50_out_of_scope`
  case (a real FTSE China A50 notice) correctly returns `applies=false`
  and "no action needed," because Fenwick Street's index register genuinely
  doesn't track that index.
- **Escalation paths** — the two "honest gap" eval cases
  (`fast_entry_trading_currency_2025`, `foreign_ownership_headroom_2024`)
  are real, in-scope changes that none of the authored SOPs cover, and
  flagging them as gaps rather than inventing coverage is the escalation
  mechanism. The relevance gate (above) is now the primary structural way
  this happens: on `foreign_ownership_headroom_2024` it judges every
  retrieved SOP `unrelated`, with a stated reason, and reports a clean
  coverage gap. Where the gate leaves a residual (it keeps a broadly-worded
  SOP purpose section on `fast_entry`, a defensible read documented in
  `5-evaluation-report.md`), the `v3_skeptical` memo variant remains
  the prose-layer backstop that surfaces "this situation requires analyst
  judgment" instead of writing over the uncertainty. Two independent layers
  — a structural gate and a conservative prompt — both reported honestly,
  because for Scenario 1 escalation has to actually work, not just be
  claimed.

- **Sensitive data in logs** — Scenario 1 also requires that sensitive
  business data stays out of logs. The largest part of that guarantee is
  scope, and it is worth stating plainly rather than dressing up: this
  system reads public provider methodology documents and Fenwick Street's
  own authored SOPs. No personal data, customer records, or holdings data
  enter it at any point, so there is no PII to redact — a redaction layer
  here would be theatre, and is deliberately not built.

  What the structured logs do contain is metadata only. Every LLM and
  embedding call logs `node`, `variant`, `model`, `latency_ms`, and counts
  (`llm/client.py`) — never the prompt, never the document text, never the
  drafted memo. Two exceptions, named because an unstated exception is the
  part a reviewer should distrust:

  1. `llm_call_unparseable` logs up to 500 characters of the raw model
     response. This is the one path that puts model output in a log, and it
     exists because a malformed-JSON failure is undiagnosable without seeing
     what came back. Bounded deliberately, and it carries model output
     rather than source-document content.
  2. `data/run_history.jsonl` and `data/feedback_log.jsonl` persist run
     state and sign-off decisions to disk, which does include document text.
     These are application state rather than logs, and both are gitignored,
     so run content never enters version control or the submission zip.

  The API key is read from `.env` via `python-dotenv`, is never logged on
  any path including failures, and `.env` is gitignored. Failure logs record
  the API error, which for an auth or budget failure names the condition but
  not the credential.

The ops-not-trading guardrail (`docs/design/brief.md`) is enforced at the prompt level
in both applicability and memo prompts as a hard rule, not left to
instruction-following alone — belt-and-suspenders, since a single
unreinforced instruction is one prompt-injection or edge case away from
failing.

## Where the plan changed once real data existed

Two decisions in this doc are not what was originally designed — they're
what the eval run in Phase 9 actually showed:

1. `applicability_screen`'s default prompt was `v2_reasoned` (chain-of-
   thought) by design; the eval showed `v1_direct` scoring 8/8 vs 6/8 on
   real labeled cases, because the decomposed reasoning induced a stricter
   "must show explicit operational impact" bar that caused false
   negatives — the wrong failure mode for a screening tool. The default
   was changed in the code (`prompts/applicability.py`), not just noted in
   a doc.

   **Updated 2026-08-02: that margin no longer exists, and the decision still
   stands on different evidence.** The applicability fix
   (`5-evaluation-report.md` §3.1, problem 3) went into `_BASE_SYSTEM`,
   which *both* variants share, and lifted `v2_reasoned` to parity — both now
   score 9/9 on applicability across three runs. So the original reading was
   half right: the defect was real, but it lived in the shared prompt rather
   than in the decomposition. `v1_direct` remains the default because across
   those three runs it is the only combination in which every case passes
   `sop_correct` in every run; each `v2_reasoned` combination dropped a case in
   at least one run. The differentiator moved from accuracy to **stability**.
   Full comparison in `4-prompt-comparison.md`, Finding 1.
2. A RAG relevance threshold for `impact_mapper` was deliberately not
   added, even though two eval cases show retrieval confidently returning
   a wrong SOP match. The reason is in `5-evaluation-report.md`: the
   one case with a genuinely correct but weak match sits at a *worse*
   distance than the two wrong-but-confident matches, so a threshold tight
   enough to fix the false positives would also break the true positive.
   Given 8 labeled cases, tuning a number here would be overfitting the
   pipeline to this eval set, not fixing a real problem. Reported as an
   open limitation, with the actual next step named explicitly rather than
   shipping a plausible-looking but unvalidated threshold. **That next step
   was subsequently built** — not the distance threshold, which stays
   rejected, but the LLM-judged relevance gate it named as the principled
   alternative (see "Why an LLM-judged relevance gate" above). The
   distinction is the point: the fix was a judgment the model makes per
   candidate, not a magic constant tuned to eight cases.

Both of these are the kind of finding an evaluation is supposed to produce.
Neither would exist without actually running the pipeline against real,
labeled, sourced documents instead of treating "it looks right on the demo
case" as sufficient.

## Testing the provider-agnostic claim (and partly falsifying it)

The diff layer is described throughout this project as provider-agnostic:
page furniture is detected by repetition rather than per-provider regex,
precisely so it works on a provider nobody wrote a pattern for. That was a
claim, not a result — every document it had ever run on was FTSE.

So it was tested against a provider it had never seen: two editions of
S&P Dow Jones Indices' *S&P U.S. Indices Methodology* (65pp, July 2024 →
85pp, March 2026, both Wayback captures of the same S&P URL). The rubric
was fixed before looking at the output, to avoid grading on whatever came
back. Result — two of four checks pass, one fails:

- **Page furniture: passed.** Zero footer or header text leaked into any
  citation quote. The repetition heuristic generalized to a provider whose
  footer bears no resemblance to FTSE's, which is the specific thing it was
  designed to do.
- **Ranking and theme clustering: passed.** It led with S&P's capping
  thresholds moving `19% / 33% → 18% / 31.5%`, correctly grouped as one
  recurring change across the sections that state it. Finding the load-
  bearing methodology change in an unseen 85-page document, unaided, is the
  capability the whole layer exists for.
- **Severity grading: partial.** 306 of 374 changes graded administrative,
  the right shape. But S&P embeds mathematical notation that FTSE does not,
  and one of the top-ranked citations is unicode formula fragments surfaced
  as a material change. Nothing filters equations.
- **Section labelling: failed.** Sections come back as
  `1 At least one company in the index` and `2 The weight of more than one`
  — these are numbered *steps inside the capping algorithm*, not headings,
  truncated mid-clause. Of 44 detected "sections", one (`Appendix C`) is
  real. `_section_headings` was tuned to FTSE's `6.4 Investability
  weightings` shape, and S&P writes enumerated procedure lists that a regex
  cannot distinguish from it.

The pattern is the finding: **everything rewritten during the diff-coherence
work generalized; the one component carried over untouched did not.**
Section locators had been the earliest piece of that layer and the most
confidently considered correct — correct on FTSE, which is not the same
thing as correct.

It was left unfixed on purpose. The material-change detection the memo
actually rests on works on an unseen provider; the labels are cosmetic in
that context, and rewriting a heading detector under deadline pressure is
how this layer acquired its last regression. The scoped claim is the one
this document makes: *furniture detection, severity grading and theme
clustering are validated against two providers; section labelling is
FTSE-tuned and known not to generalize.* That is weaker than the original
claim and considerably more durable, because it survives the follow-up
question.

Reproducing it needs the two S&P PDFs, which are deliberately not committed
— they are test inputs, not corpus content, and the demo corpus stays
FTSE-only. Provenance and the exact invocation are recorded in
`docs/design/roadmap.md`.
