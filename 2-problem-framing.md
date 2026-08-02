# Problem Framing — Index Methodology Change Copilot

Phase 1 deliverable (non-coding). Course: IIT Madras AI capstone, Scenario 1 —
Business Operations: AI Operations Copilot / Decision Support Only.

## 1. Problem statement

Index providers (FTSE Russell, MSCI, S&P) publish ground rules changes,
consultations, and review notices on a rolling basis. For every publication,
an index operations analyst at an ETF issuer must:

1. Determine whether it applies to any index the firm tracks.
2. If so, work out which internal SOPs, index register entries, or ops
   calendar dates it touches.
3. Extract any deadline and update internal documentation before it.
4. Do all of this traceably, so "why did we change SOP X" is answerable at
   audit time.

Today this is manual and undocumented once done. A provider can publish
several notices a week across a book of tracked indices, and a missed one
surfaces at the next audit or client query — not when it happens.

This agent reads a notice and drafts the first pass of that analysis —
applicability, affected SOPs, deadline, citations — for a human to review
and sign off. It decides nothing on its own.

**Inputs:** a provider document already in hand (PDF or text), optionally a
prior version to diff against; the firm's index register, SOPs, and ops
calendar (`app/corpus/internal_ops/`).
**Outputs:** a draft memo — what changed, why it matters operationally,
which funds and SOPs are affected, the extracted deadline, and a citation
for every claim — plus an explicit applicable/not-applicable call with
stated reasoning and confidence.

## 2. Persona

**Primary: index operations analyst at a fictional mid-size ETF issuer.**
Tracks a handful of FTSE indices (`app/corpus/internal_ops/index_register.md`).
Not a developer; consumes output as a memo, not an API response. Success is
fewer missed notices, less time per notice, and a defensible paper trail —
not automation for its own sake.

**Secondary (framing only, not build targets):** benchmark administration
and compliance-adjacent staff at asset managers — same workflow, one layer
removed; compliance consultancies who hand-write regulatory update notes
today, which is market context for why the workflow has value.

**Explicitly not the user:** a large bank's regulatory-affairs team, who buy
Bloomberg-class tooling rather than a capstone project; and anyone making a
trading or positioning decision — the ops-not-trading guardrail is
load-bearing, not incidental.

## 3. Current workflow (as-is)

1. A notice or new ground rules version lands (email, portal, RSS — channel
   is out of scope; ingestion assumes the document is in hand).
2. Analyst reads it in full, including cross-references to companion policy
   documents.
3. Analyst checks its stated scope against the firm's tracked indices.
4. If applicable, analyst searches SOPs, register, and calendar by memory or
   keyword to find what is touched.
5. Analyst extracts the effective date by hand.
6. Analyst updates internal docs, escalates, or files it as
   not-applicable — with no consistent record of the judgment made.

**Failure mode today:** step 3 or 4 gets skipped or done shallowly under
time pressure, and the miss surfaces only when a client or auditor asks.

## 4. Proposed workflow (agent-assisted)

```
watcher → applicability_screen → impact_mapper → memo_drafter → [interrupt: analyst sign-off]
```

Node breakdown is in `docs/design/brief.md` → Architecture. Relative to the as-is list:
the agent drafts steps 1–5 and cites a source for every claim; step 6, the
actual update, stays entirely human behind an explicit interrupt. Nothing
the agent produces is marked actionable without that sign-off. That is the
product framing, not a disclaimer added afterward.

**Worked example (real, not fabricated).** FTSE Russell changed the minimum
free-float requirement for non-UK-incorporated companies from 25% to 10%,
consulted January–March 2026, effective the June 2026 review (rule
citations in `app/corpus/provider_docs/SOURCES.md`). The watcher should diff the
two ground rules versions and surface the 6.4.A language change; the
applicability screen should flag it for any tracked FTSE UK Index Series
fund; the impact mapper should surface the SOP governing free-float
screening; the memo should cite both the rules paragraph and the SOP
section.

One distinction emerged from testing this against the real text: the ground
rules PDF never states a change-specific effective date, while the separate
provider changelog does ("Starting from the June 2026 index review..."). A
rules document states current rules; a notice announces what changed and
when. Deadlines are therefore parsed from whichever document is fed in,
never estimated. See `5-evaluation-report.md` for the verified result.

## 5. Success criteria

Kept checkable, since Phase 9 scores against them:

- **Applicability accuracy** — against a labeled set of real historical FTSE
  changes, does the screen match the hand-labeled answer?
- **Impact-mapping precision/recall** — for applicable changes, does the
  mapper surface the correct SOP section(s) without drowning them in noise?
- **Citation integrity** — every factual claim cites a real source paragraph
  and a real SOP section. Zero tolerance for uncited claims; this is the
  most important metric for a decision-support tool, since a
  wrong-but-confident citation is worse than an admitted "not found."
- **Deadline extraction correctness** — parsed, not estimated. A wrong or
  missing deadline is a scored failure, not a rounding error.
- **Latency** — end-to-end time logged per run. No hard target, but it must
  be reported rather than hidden.
- **Escalation correctness** — out-of-scope or low-confidence inputs are
  declined or flagged, never answered with false confidence.
- **Sign-off behavior** — nothing is marked actionable pre-interrupt. A
  binary architectural check, not a scored metric.

## 6. Edge cases to handle explicitly

- **Applies to no tracked index.** Say so plainly, cite the stated scope
  that excludes the firm's indices, stop. Not a failure — a large fraction
  of real notices land here.
- **Scope is ambiguous** (references a security class or index family not
  clearly matched to the register). Flag as needs-human-judgment rather than
  guessing either direction.
- **Document fetch fails** (bad URL, malformed PDF, network error). Say so
  explicitly in the log and to the analyst. Never produce a memo from
  partial content; never hallucinate what wasn't retrieved.
- **No SOP matches an applicable change.** Surface the gap as the finding —
  "this applies, but no SOP covers it." That is a real output, not an error
  state, and is exactly the miss this project exists to prevent.
- **Conflicting or superseding notices** (a correction to an
  already-processed notice). Out of scope for the build; noted in the
  evaluation report rather than silently ignored.
- **Deadline already passed at ingestion.** Flag as overdue, not routine.
- **Versions submitted out of order.** The diff assumes chronological input;
  out-of-order input should be flagged, not silently diffed against the
  wrong prior version.

## 7. Safety requirements (Scenario 1 mapping)

- **Human approval for medium/high-risk actions** → the interrupt node;
  nothing is actionable pre-sign-off (§4).
- **Explain confidence and reasoning** → every memo cites its sources;
  low-confidence calls are flagged, not smoothed over.
- **Decline out-of-scope requests** → the "doesn't apply" path (§6), and the
  agent never answers a trading or positioning question by design.
- **Clear escalation paths** → ambiguous-scope and no-SOP-match cases are
  surfaced as flagged items, never resolved by guessing.
- **No sensitive business data in logs** → structured logs carry metadata
  only (node, variant, model, latency). See
  `6-engineering-justification.md` for what the two exceptions are and
  why they are bounded.

## 8. Out of scope (explicit, to prevent scope creep against the deadline)

- Rebalance flow estimation, positioning suggestions, or anything reading as
  investment advice — hard guardrail, not a deferred feature.
- A fifth agent node. Evaluation quality is worth more than pipeline
  complexity; four is the deliberate ceiling.
- Multi-provider ingestion at build time. The architecture is
  provider-agnostic by design and this has now been partly tested (see
  `6-engineering-justification.md`, "Testing the provider-agnostic claim"), but the demonstrated
  corpus stays FTSE Russell only.
- Real-time watching or feed polling. Ingestion assumes a document in hand.
