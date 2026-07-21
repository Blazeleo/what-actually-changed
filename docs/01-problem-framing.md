# Problem Framing — Index Methodology Change Copilot

Phase 1 deliverable (non-coding). Course: IIT Madras AI capstone, Scenario 1 —
Business Operations: AI Operations Copilot / Decision Support Only.

## 1. Problem statement

Index providers (FTSE Russell, MSCI, S&P, and others) publish ground rules
changes, consultations, and review notices on a rolling basis. An index
operations analyst at an ETF issuer or asset manager that tracks a provider's
indices must, for every publication:

1. Read it and determine whether it applies to any index the firm tracks.
2. If it applies, work out which internal SOPs, the index register, or the
   ops calendar it touches.
3. Extract any deadline and update internal documentation before that
   deadline.
4. Do all of this traceably, so the answer to "why did we change SOP X" is
   answerable at audit time.

Today this is manual, undocumented once done, and easy to get wrong under
volume — a provider can publish several notices a week across a book of
tracked indices, and a missed one is discovered only at the next audit or
client query, not when it happens.

This project builds an agent that reads a provider notice and drafts the
first pass of that analysis — applicability, affected SOPs, deadline,
citations — for a human analyst to review and sign off. It does not decide
anything on its own.

## 2. Persona

**Primary: index operations analyst, fictional mid-size ETF issuer.**
Tracks a handful of FTSE indices (see `corpus/internal_ops/index_register.md`
once authored). Not a developer; consumes the agent's output as a memo, not
as code or an API response. Success for this person is: fewer missed
notices, less time per notice, and a defensible paper trail — not
"automation" for its own sake.

**Secondary (named for framing, not the primary build target):**
- Benchmark administration / compliance-adjacent staff at an asset manager —
  same workflow, one layer removed from the ETF issuer itself.
- Compliance consultancies who hand-write "regulatory update" client notes
  today — market context for why this workflow is valuable, not a target
  user for this build.

**Explicitly not the user:**
- A large bank's enterprise regulatory-affairs team — they buy
  Bloomberg/Thomson Reuters-class tooling, not a capstone project.
- Anyone making a trading or positioning decision. See the ops-not-trading
  guardrail below — this is load-bearing, not incidental.

## 3. Current workflow (as-is)

1. Provider notice or ground rules version lands (email, portal, RSS —
   channel doesn't matter for this project; ingestion assumes the document
   is already in hand as a PDF/text).
2. Analyst reads the full document, including cross-references to companion
   policy documents.
3. Analyst manually checks the document's stated scope against the firm's
   list of tracked indices.
4. If applicable, analyst searches internal SOPs, the index register, and
   the ops calendar by memory or keyword search to find what's touched.
5. Analyst extracts any effective date / deadline by hand.
6. Analyst updates internal docs, or escalates, or files it as
   not-applicable — with no consistent record of the judgment call made.

Failure mode today: step 3 or 4 gets skipped or done shallowly under time
pressure, and the miss surfaces only when a client or auditor asks.

## 4. Proposed workflow (agent-assisted)

```
watcher → applicability_screen → impact_mapper → memo_drafter → [interrupt: analyst sign-off]
```

See `BRIEF.md` → Architecture for the full node breakdown. In workflow
terms, relative to the as-is list above: the agent performs steps 1–5 as a
draft, cites its source for every claim, and step 6 (the actual update)
stays entirely human, gated by an explicit interrupt. Nothing the agent
produces is marked actionable without that sign-off — this is the second
hard guardrail from `BRIEF.md` and it's the actual product framing, not a
disclaimer bolted on afterward.

### Worked example (real, not fabricated)

FTSE Russell's FTSE UK Index Series ground rules changed the minimum
free-float requirement for non-UK-incorporated companies from 25% to 10%
(aligning it with the UK-incorporated requirement), consulted on
January–March 2026, effective the June 2026 quarterly review. Source
documents and the exact rule citations are logged in
`corpus/provider_docs/SOURCES.md`. This is the first walkthrough case: the
watcher should diff the two ground rules versions and surface the rule 6.4.A
free-float language change; the applicability screen should flag it as
relevant to any tracked FTSE UK Index Series index; the impact mapper should
surface whichever internal SOP governs free-float eligibility screening; the
memo drafter should cite both the ground rules paragraph and the SOP
section. Deadline extraction is parsed from whatever document is actually
fed in — not estimated — but the two source documents differ in what they
contain: the ground rules PDF itself never states a change-specific
effective date (verified directly against the real text, see
`evals/test_set/README.md`), while the separate provider notice/changelog
entry confirming the change does say "Starting from the June 2026 index
review...". This distinction — a rules document states current rules, a
notice announces what changed and when — turned out to matter once tested
against real documents, and is exactly the kind of thing Phase 9's eval
work is for. See `docs/03-evaluation-report.md` for the verified result.

## 5. Success criteria

Kept checkable, since the evaluation report (Phase 9) has to score against
these:

- **Applicability accuracy**: given a labeled test set of real historical
  FTSE Russell changes, does the applicability screen correctly say
  applies/doesn't-apply against the hand-labeled answer?
- **Impact-mapping precision/recall**: for applicable changes, does the
  impact mapper surface the correct internal SOP section(s), without
  drowning them in irrelevant matches?
- **Citation integrity**: every factual claim in a drafted memo must cite a
  real source paragraph and a real internal SOP section. Zero tolerance for
  uncited or hallucinated claims — this is hand-checkable per memo and is
  the single most important metric for a Scenario 1 decision-support tool,
  since a wrong-but-confident citation is worse than an admitted "not
  found."
- **Deadline extraction correctness**: deadlines are parsed from document
  text, not estimated; wrong or missing deadline extraction is a scored
  failure, not a rounding error.
- **Latency**: end-to-end time from document in to draft memo out, logged
  per run (Phase 8 structured logging) — no hard target, but it must be
  reported, not hidden.
- **Escalation correctness**: out-of-scope or low-confidence inputs must be
  declined or flagged for escalation, not answered with false confidence.
- **Sign-off behavior**: nothing is ever marked actionable pre-interrupt;
  this is a binary pass/fail architectural check, not a scored metric.

## 6. Edge cases to handle explicitly

- **Document doesn't apply to any tracked index.** Correct behavior: say so
  plainly, cite the stated scope that excludes the firm's indices, stop.
  Not a failure mode — a large fraction of real notices will land here.
- **Document is ambiguous about scope** (e.g., references a security class
  or index family not clearly matched to the register). Correct behavior:
  flag as needs-human-judgment rather than guessing either direction.
- **Document fetch fails** (bad URL, malformed PDF, network error). Correct
  behavior: say so explicitly in the run log and to the analyst; never
  silently produce a memo from partial or absent content.
  Never hallucinate content that wasn't actually retrieved.
- **No internal SOP matches an applicable change.** Correct behavior:
  surface the gap itself as the finding ("this applies, but no SOP
  currently covers it") — that is a real and useful output, not an error
  state.
  This is exactly the kind of miss the whole project exists to prevent.
- **Conflicting or superseding notices** (a provider issues a correction to
  a notice already processed). Out of scope for the capstone build unless
  time allows after the core path works; note explicitly in the evaluation
  report if left unhandled rather than silently ignoring it.
  See `BRIEF.md`'s scope-discipline guidance — four nodes, not more.
- **Deadline already passed by the time the document is ingested.** Correct
  behavior: flag as urgent/overdue rather than presenting it as routine.
- **Multiple provider document versions submitted out of order.** The
  watcher's diff step assumes chronological input; out-of-order input should
  be detected and flagged, not silently diffed against the wrong prior
  version.

## 7. Safety requirements (Scenario 1 mapping)

Per the capstone brief's Scenario 1 requirements, mapped concretely to this
project:

- **Human approval required for medium/high-risk actions** → the interrupt
  node; nothing is actionable pre-sign-off (§4 above).
- **Explain confidence and reasoning** → every memo cites its sources;
  low-confidence applicability or mapping calls are flagged as such, not
  smoothed over.
- **Decline out-of-scope requests** → applicability screen's "doesn't
  apply" path (§6), and the agent never answers a trading/positioning
  question by design (see the ops-not-trading guardrail in `BRIEF.md`).
- **Clear escalation paths** → ambiguous-scope and no-SOP-match cases are
  surfaced to the analyst as flagged items, not resolved by the agent
  guessing.

## 8. Out of scope (explicit, to prevent scope creep against the deadline)

- Rebalance flow estimation, positioning suggestions, or anything that
  reads as investment advice — hard guardrail, not a feature to add later.
- A fifth agent node. Per `BRIEF.md`, evaluation quality is worth more than
  pipeline complexity; four nodes is the deliberate ceiling.
- Multi-provider ingestion at build time. Architecture is provider-agnostic
  by design, but the demonstrated corpus is FTSE Russell only — see the
  employer-adjacency framing in `BRIEF.md`.
- Real-time document watching / polling a live feed. Ingestion assumes a
  document is already fetched and in hand.
