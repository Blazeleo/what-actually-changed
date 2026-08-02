# Problem Framing — Index Methodology Change Copilot

Capstone deliverable ②. Scenario 1 — Business Operations: AI Operations Copilot,
decision support only.

## 1. Problem statement

Index providers (FTSE Russell, MSCI, S&P) publish ground rules changes,
consultations and review notices on a rolling basis. For each one, an index
operations analyst at an ETF issuer must decide whether it applies to an index
the firm tracks, work out which internal SOPs and calendar dates it touches,
extract the deadline, and update documentation before it — traceably, so "why
did we change SOP X" is answerable at audit.

This is manual today and leaves no record once done. A provider can publish
several notices a week, and a missed one surfaces at the next audit or client
query, not when it happens.

This agent drafts the first pass of that analysis for a human to review and sign
off. It decides nothing on its own.

**Inputs:** a provider document already in hand (PDF, HTML or text), optionally
a prior version to diff against; the firm's index register, SOPs and ops
calendar (`app/corpus/internal_ops/`).
**Outputs:** a draft memo — what changed, what to do about it, which funds and
SOPs are affected, the extracted deadline, and a citation for every claim — plus
an explicit applies/doesn't-apply call with stated reasoning and confidence.

**Constraints and assumptions:** documents arrive already fetched (no feed
polling); the corpus is public provider material plus the firm's own SOPs, so no
personal or holdings data enters the system; the firm (Fenwick Street Fund
Management) and its internal documents are fictional, authored for this
project.

## 2. Persona

**Primary: an index operations analyst at a mid-size ETF issuer.** Tracks a
handful of FTSE indices (`app/corpus/internal_ops/index_register.md`). Not a
developer — reads output as a memo, not an API response. Success is fewer missed
notices and a defensible paper trail, not automation for its own sake.

**Secondary (framing only):** benchmark administration and compliance staff
running the same workflow one layer removed. **Explicitly not the user:** anyone
making a trading or positioning decision — the ops-not-trading guardrail is
load-bearing, not incidental.

![Run history: every run, whether it applied, the impact, and the analyst's decision.](evidence/screens/run-history.png)

*The paper trail the current process lacks — including rejections, not just
approvals.*

## 3. Current workflow (as-is)

A notice lands; the analyst reads it in full, checks its stated scope against
the tracked indices, searches SOPs and register by memory or keyword, extracts
the effective date by hand, then updates internal docs, escalates, or files it
as not-applicable — with no consistent record of the judgment made.

**Failure mode today:** the scope check or the SOP search gets skipped or done
shallowly under time pressure, and the miss surfaces only when a client or
auditor asks.

## 4. Proposed workflow (agent-assisted)

```
watcher → applicability_screen → impact_mapper → memo_drafter → [interrupt: analyst sign-off]
```

![The four nodes complete; analyst sign-off paused. Nothing is marked actionable until a human decides.](evidence/screens/pipeline-overview.png)

*The pipeline mid-run: watcher, applicability screen, impact mapper and memo
drafter all complete, and the run stopped at analyst sign-off.*

The agent drafts everything up to the update itself and cites a source for every
claim; the update stays human, behind an explicit interrupt. Nothing the agent
produces is actionable without that sign-off — product framing, not a disclaimer
added afterward.

**Worked example (real, not fabricated).** FTSE Russell changed the minimum
free-float requirement for non-UK-incorporated companies from 25% to 10%,
effective the June 2026 review (sources in
`app/corpus/provider_docs/SOURCES.md`). The watcher diffs the two ground rules
versions and surfaces the §6.4 change; the screen flags all three tracked funds;
the mapper finds the SOP governing free-float screening; the memo cites both.

![Draft impact memo: what changed, what to do, what's affected, with sign-off pending.](evidence/screens/figures/memo-card.png)

*The output the analyst actually reads. "What to do" carries SOP-001 §2.1's four
numbered steps, lifted from the procedure rather than paraphrased.*

Testing against the real text forced one design decision: the ground rules PDF
never states a change-specific effective date, while the separate changelog
does. A rules document states current rules; a notice announces what changed and
when. Deadlines are therefore parsed from whichever document is fed in, never
estimated.

## 5. Success criteria

Kept checkable, since these are what the evaluation scores against.

- **Applicability accuracy** — does the screen match the hand-label on real
  historical FTSE changes?
- **Impact-mapping precision** — is the correct SOP section surfaced, without
  drowning it in noise?
- **Citation integrity and groundedness** — every claim cites a real source, and
  the quote actually appears in the document named. A confident wrong citation
  is worse than an admitted "not found".
- **Deadline extraction** — parsed, not estimated. A wrong or missing deadline
  is a scored failure.
- **Escalation correctness** — out-of-scope or uncovered inputs are declined or
  flagged, never answered with false confidence.
- **Latency** — logged per run and reported; no hard target.
- **Sign-off behaviour** — nothing is actionable pre-interrupt. An architectural
  check, not a scored metric.

## 6. Edge cases to handle explicitly

- **Applies to no tracked index** — say so plainly, cite the scope that excludes
  the firm, stop. A large fraction of real notices land here.
- **Scope is ambiguous** — flag as needing human judgment rather than guessing
  either way.
- **Document fetch fails or the file is malformed** — say so explicitly. Never
  draft a memo from partial content.
- **No SOP covers an applicable change** — surface the gap as the finding. That
  is a real output, not an error state, and is exactly the miss this project
  exists to prevent.
- **Conflicting or superseding notices** — out of scope for the build; recorded
  in the evaluation report rather than silently ignored.
- **Deadline already passed at ingestion** — flag as overdue, not routine.
- **Versions submitted out of order** — the diff assumes chronological input;
  out-of-order input should be flagged, not diffed against the wrong prior.

## 7. Safety requirements (Scenario 1 mapping)

- **Human approval for medium/high-risk actions** → the interrupt node; nothing
  is actionable pre-sign-off.
- **Explain confidence and reasoning** → every memo cites its sources;
  low-confidence calls are flagged, not smoothed over.
- **Decline out-of-scope requests** → the doesn't-apply path, and the agent
  never answers a trading or positioning question by design.
- **Clear escalation paths** → ambiguous scope and no-SOP-match are surfaced as
  flagged items, never resolved by guessing.
- **No sensitive business data in logs** → structured logs carry metadata only
  (node, variant, model, latency). See `6-engineering-justification.md` for the
  two named exceptions and why they are bounded.

## 8. Out of scope (explicit, to prevent scope creep against the deadline)

- Rebalance flow estimation or anything reading as investment advice — a hard
  guardrail, not a deferred feature.
- A fifth agent node. Evaluation quality is worth more than pipeline complexity.
- Multi-provider ingestion at build time. The architecture is provider-agnostic
  by design and this has been partly tested and partly falsified (see
  `6-engineering-justification.md`); the demonstrated corpus stays FTSE only.
- Real-time watching or feed polling. Ingestion assumes a document in hand.
