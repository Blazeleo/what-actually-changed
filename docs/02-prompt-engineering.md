# Prompt Engineering Doc

Covers the required prompt-comparison deliverable (Phase 3 + Phase 9).
Results below are from a real run against the labeled test set in
`evals/test_set/cases.json` (8 cases, all sourced from real public FTSE
Russell documents — see `corpus/provider_docs/SOURCES.md`), scored by
`scripts/run_eval.py`, output at `evals/results/eval_run_1784553525.json`.
Model: `gpt-4o-mini` via the course's Vocareum-proxied OpenAI access,
temperature 0.

## Variants tested

**Applicability screen** (`src/index_copilot/prompts/applicability.py`):
- `v1_direct` — ask directly whether the document applies to any fund in
  the register, no intermediate reasoning steps required.
- `v2_reasoned` — chain-of-thought: explicitly work through (1) what scope
  the document states, (2) whether that scope includes a registered index,
  (3) which funds follow, with the reasoning captured in the output.

**Memo drafter** (`src/index_copilot/prompts/memo.py`):
- `v1_concise` — plain 2-4 sentence summary.
- `v2_structured` — three labeled parts: what changed / why it matters
  operationally / what's affected.
- `v3_skeptical` — explicitly instructed to flag uncertainty rather than
  resolve it when SOP context or applicability reasoning is anything less
  than fully confident.

Four combinations were run, each isolating one variable against a shared
default (`v2_reasoned` / `v2_structured`), rather than a full cross-product:

| Applicability | Memo | Purpose |
|---|---|---|
| v1_direct | v2_structured | applicability comparison, arm 1 |
| v2_reasoned | v2_structured | shared default |
| v2_reasoned | v1_concise | memo comparison, arm 1 |
| v2_reasoned | v3_skeptical | memo comparison, arm 2 |

## Results

| Combo | applicability_correct | funds_correct | sop_correct | deadline_correct | citation_integrity |
|---|---|---|---|---|---|
| v1_direct / v2_structured | **8/8** | 5/7 | 5/7 | 8/8 | **7/7** |
| v2_reasoned / v2_structured | 6/8 | 3/7 | 5/7 | 8/8 | 5/7 |
| v2_reasoned / v1_concise | 6/8 | 3/7 | 5/7 | 8/8 | 5/7 |
| v2_reasoned / v3_skeptical | 6/8 | 3/7 | 5/7 | 8/8 | 5/7 |

(`deadline_correct` is 8/8 across the board after a keyword-coverage fix
made during this eval run — see `docs/03-evaluation-report.md`'s
before/after section. `sop_correct` and memo-variant metrics are identical
across the three memo variants because none of those two failing cases
reach the memo LLM call differently — see below.)

## Finding 1: the "smarter" applicability prompt did worse

Going in, `v2_reasoned`'s chain-of-thought design looked like the obvious
default — the whole point of decomposing "what's the scope / does it match
/ which funds" is to make the model's judgment more careful. It scored
*worse*: 6/8 vs 8/8 on applicability correctness, missing two real,
in-scope changes (`nationality_update_2025`, `foreign_ownership_headroom_2024`)
that `v1_direct` got right.

Reading the actual reasoning text explains why:

> `v1_direct` on `nationality_update_2025`: *"The provider document
> discusses the determination of nationality for companies within the FTSE
> UK Index Series, which directly relates to the funds tracked... the
> document's updates are applicable to them."*

> `v2_reasoned` on the same document: *"...it does not provide any
> operational guidance or changes that would directly affect the tracked
> indices... Therefore, it is not applicable."*

The decomposition step ("does the scope include a registered index, then
which funds follow") pushed the model toward demanding an explicit,
narrow, additional showing of "operational impact" beyond scope match
alone — a stricter bar than the actual applicability question requires. For
a screening task where a **false negative (missing an applicable notice)
is the failure mode the whole project exists to prevent**, and a false
positive just costs an analyst two minutes reading a memo that says
"doesn't apply," this is the wrong direction to be strict in.

**Decision: `v1_direct` is promoted to default for applicability_screen**,
overriding the original design assumption. This is exactly the kind of
result the comparison exercise is supposed to surface — the more
sophisticated-sounding prompt is not automatically the better one, and the
only way to know is to run it against real cases.

## Finding 2: the memo variants are quantitatively indistinguishable but qualitatively different

All three memo variants score identically on every quantitative metric,
because the metrics test facts (applicability, SOP citation presence,
deadline, citation structure), not tone or epistemic honesty. But reading
the actual output for `fast_entry_trading_currency_2025` — a case where
`impact_mapper`'s retrieval confidently returned SOP-001 (free float) even
though the document is genuinely about fast-entry thresholds, not free
float — shows a real difference:

> `v2_structured`: *"These changes necessitate that Index Operations
> confirm each constituent's compliance with the new requirements before
> they are added to the tracking baskets..."* — presents the (wrong) SOP-001
> match as settled.

> `v3_skeptical`: *"...the applicability of existing SOPs to these changes
> is uncertain. The relevant SOPs outline the verification process for
> free float and eligibility screens but do not explicitly address the new
> currency requirements or fast entry thresholds. Therefore, this
> situation requires analyst judgment..."*

`v3_skeptical` is the only variant that caught `impact_mapper`'s retrieval
error and surfaced it for the human, instead of writing over it with
confident-sounding prose. This is a genuine safety property that the
citation-integrity metric doesn't capture (it checks that citations are
structurally present, not that the memo is honest about whether they're
actually relevant).

**Decision: `v2_structured` remains the default** for readability, but this
finding is exactly why the project's core guardrail — *the agent drafts, a
human decides* — is load-bearing rather than a formality. It also motivates
future work: prompt the memo drafter to explicitly assess whether the
retrieved SOP content actually addresses the document's content, not just
whether something was retrieved (see `docs/03-evaluation-report.md`,
Limitations).

## Finding 3: latency

Average end-to-end latency (watcher + applicability_screen + impact_mapper
+ memo_drafter) across the 8 cases: **~9.3–11.5 seconds**, dominated by the
memo_drafter call (5-13s) and, on a cold index, the one-time embedding
batch (~2.5s, not repeated on subsequent runs). Reported per BRIEF.md's
Phase 8 requirement to surface latency rather than hide it — no
optimization was attempted since nothing here approaches a real
operational SLA problem for a first-pass draft tool.

## Why these prompts and not others

Both applicability variants and all three memo variants share a hard-coded
guardrail block (never comment on trading/positioning, cite only text
actually shown, never invent a deadline) baked into the system prompt
itself rather than left to instruction-following alone — this is
deliberate belt-and-suspenders for the ops-not-trading guardrail in
`BRIEF.md`, since a single point of prompt-level safety instruction is one
misinterpretation away from failing silently.
