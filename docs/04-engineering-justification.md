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
tradeoff was made deliberately, per `BRIEF.md`'s own instruction that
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
was verified concretely, not just asserted: `tests/test_mcp_server.py`
calls the tools through the real MCP `call_tool` path, and the server
process was confirmed to start and serve over stdio independently of the
graph. The justification only holds if there's genuinely one
implementation shared by both call paths — there is (`tools/`), by
construction.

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
(`tests/test_impact_mapper.py`: governs / uncertain / unrelated / gate-call
failure / missing-assessment), and independently scored in the eval.

Measured effect, headline eval combo, before → after: SOP-match correctness
**4/7 → 5/7**, with the flagship free-float match preserved and citation
integrity held (a provider-document grounding fallback keeps a correctly-
found gap from leaving the memo uncited). One residual case is reported
honestly as a defensible labeling disagreement rather than force-fit — see
`docs/03-evaluation-report.md`. This is the specific, principled alternative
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
  hypothetical: `evals/test_set/cases.json`'s `china_a50_out_of_scope`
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
  `docs/03-evaluation-report.md`), the `v3_skeptical` memo variant remains
  the prose-layer backstop that surfaces "this situation requires analyst
  judgment" instead of writing over the uncertainty. Two independent layers
  — a structural gate and a conservative prompt — both reported honestly,
  because for Scenario 1 escalation has to actually work, not just be
  claimed.

The ops-not-trading guardrail (`BRIEF.md`) is enforced at the prompt level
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
2. A RAG relevance threshold for `impact_mapper` was deliberately not
   added, even though two eval cases show retrieval confidently returning
   a wrong SOP match. The reason is in `docs/03-evaluation-report.md`: the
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
