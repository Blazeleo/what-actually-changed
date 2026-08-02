# Prompt Engineering Doc

Covers the required prompt-comparison deliverable (Phase 3 + Phase 9).
Results below are from real runs against the labeled test set in
`app/evals/test_set/cases.json` (9 cases, all sourced from real public FTSE
Russell documents — see `app/corpus/provider_docs/SOURCES.md`), scored by
`app/scripts/run_eval.py`. Model: `gpt-4o-mini` via the course's
Vocareum-proxied OpenAI access, temperature 0.

**Provenance (2026-08-02).** Every number below is averaged over **three
independent runs of the submitted code** — `eval_run_1785612837`,
`eval_run_1785666786`, `eval_run_1785667259` — rather than the single
2026-07-20 run this document originally reported. That change matters: it
falsified this document's own headline finding, which is rewritten below
rather than quietly corrected. See "Finding 1" and
`5-evaluation-report.md` §2.2.

## Variants tested

**Applicability screen** (`app/src/index_copilot/prompts/applicability.py`):
- `v1_direct` — ask directly whether the document applies to any fund in
  the register, no intermediate reasoning steps required.
- `v2_reasoned` — chain-of-thought: explicitly work through (1) what scope
  the document states, (2) whether that scope includes a registered index,
  (3) which funds follow, with the reasoning captured in the output.

**Memo drafter** (`app/src/index_copilot/prompts/memo.py`):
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

## Comparison table — Prompt → Output → What improved / worsened

Same test set (9 labeled cases), same documents, one variable changed at a
time. Outputs are verbatim excerpts from real runs; the full transcripts are in
`app/evals/results/`.

| Prompt | Output on the case that separates it | What improved / worsened |
|---|---|---|
| **`v1_direct`** (applicability, shipped) | `nationality_update_2025`: *"The provider document discusses the determination of nationality for companies within the FTSE UK Index Series, which directly relates to the funds tracked… the document's updates are applicable to them."* | **Improved:** scope-match alone is enough to flag a notice for human review. The only combination where every case passes `sop_correct` in every one of three runs. |
| **`v2_reasoned`** (applicability, chain-of-thought) | Same document: *"…it does not provide any operational guidance or changes that would directly affect the tracked indices… Therefore, it is not applicable."* | **Worsened (originally):** the decomposition demanded an extra showing of "operational impact", producing a false negative — the one failure mode this project exists to prevent. **Now at parity on accuracy** after the shared-prompt fix, but still the less stable variant: it dropped a case in at least one of three runs on every pairing. |
| **`v2_structured`** (memo, shipped) | `fast_entry_trading_currency_2025`: *"These changes necessitate that Index Operations confirm each constituent's compliance with the new requirements before they are added to the tracking baskets…"* | **Improved:** readable three-part memo an analyst can act on. **Worsened:** presents a thin SOP match as settled, with no signal that coverage is uncertain. |
| **`v3_skeptical`** (memo) | Same document: *"…the applicability of existing SOPs to these changes is uncertain. The relevant SOPs outline the verification process for free float and eligibility screens but do not explicitly address the new currency requirements or fast entry thresholds. Therefore, this situation requires analyst judgment…"* | **Improved:** surfaces thin coverage for the human instead of writing over it; now also scores best on `sop_correct` (8/8). **Worsened:** hedged prose is harder to skim, and it composes quotes rather than copying them (§3.4 of the evaluation report). |
| **`v1_concise`** (memo) | Flagship: a citation with `locator` and `quote` both set to the literal string `"none found"` | **Worsened:** shortest output, but the least disciplined about evidence — the only variant that emitted a placeholder citation, caught by `citation_grounded` and invisible to `citation_integrity`. |

**The single most useful line in this table** is the `v1_direct` / `v2_reasoned`
pair: the more sophisticated-sounding prompt was measurably worse, and the only
way to know was to run both against real labeled cases.

## Results

Best score of the three runs, per combination:

| Combo | applicability | funds | sop | sop_locator | deadline | citation_integrity | citation_grounded |
|---|---|---|---|---|---|---|---|
| **v1_direct / v2_structured** (shipped) | **9/9** | 6/8 | **8/8** | **6/6** | **9/9** | **8/8** | **8/8** |
| v2_reasoned / v2_structured | 9/9 | 6/8 | 7/8 | 5/5 | 9/9 | 8/8 | 7/7 |
| v2_reasoned / v1_concise | 9/9 | 6/8 | 7/8 | 5/5 | 9/9 | 8/8 | 7/8 |
| v2_reasoned / v3_skeptical | 9/9 | 6/8 | 8/8 | 6/6 | 9/9 | 8/8 | 7/8 |

Two notes on how to read it, both of which the single-run version of this
table hid:

- **`funds_correct` 6/8 everywhere is one labeling disagreement, not eight
  independent results** — the FTSE All-Share superset question, documented in
  `5-evaluation-report.md` §6. It is identical across every variant
  because it has nothing to do with the prompt.
- **The table above is the best of three runs. Stability is the real
  differentiator** — see Finding 1.

**Stability across the three runs** (per-case `sop_correct`, the metric that
moved at all):

| Combo | runs identical? | what moved |
|---|---|---|
| **v1_direct / v2_structured** | **yes — every case, every run** | nothing |
| v2_reasoned / v2_structured | no | one case lost to an unparseable-JSON error in run C |
| v2_reasoned / v1_concise | no | `foreign_ownership_headroom_2024` True → True → **False** |
| v2_reasoned / v3_skeptical | no | `fast_entry_trading_currency_2025` True → True → **False** |

`citation_grounded` was added to the harness partway through 2026-08-02, so it
is natively scored only in run C; the other two are backfilled offline by
`app/scripts/score_grounding.py`. The 7/8 entries are a live defect described in
`5-evaluation-report.md` §3.4 — the memo drafter composing a quote
rather than copying one, on the two non-default memo variants.

## Finding 1: the original finding was real, then a fix falsified it — and the replacement is better

This section originally reported that the chain-of-thought applicability prompt
"did worse": **6/8 vs 8/8**, missing two real in-scope changes
(`nationality_update_2025`, `foreign_ownership_headroom_2024`) that `v1_direct`
got right. The reasoning text showed exactly why:

> `v1_direct` on `nationality_update_2025`: *"The provider document
> discusses the determination of nationality for companies within the FTSE
> UK Index Series, which directly relates to the funds tracked... the
> document's updates are applicable to them."*

> `v2_reasoned` on the same document: *"...it does not provide any
> operational guidance or changes that would directly affect the tracked
> indices... Therefore, it is not applicable."*

The decomposition step pushed the model toward demanding an explicit showing of
"operational impact" beyond scope match alone — a stricter bar than the
applicability question requires, and the wrong direction to be strict in when a
**false negative is the failure mode the whole project exists to prevent**.

**That gap is now gone. Both variants score 9/9 on applicability, in all three
runs.**

The cause is worth stating because it changes the lesson. The applicability fix
(`5-evaluation-report.md` §3.1, problem 3) added a rule about
cross-recognition between tracked and non-tracked index series to `_BASE_SYSTEM`
in `prompts/applicability.py` — the block **both variants share**. Fixing the
shared instructions lifted `v2_reasoned` to parity. So the original diagnosis was
half right: the failure was real, but it lived in the *shared* prompt rather than
in the decomposition, and the chain-of-thought structure was being blamed for a
defect it merely exposed first.

**`v1_direct` remains the default, on stronger evidence than before.** Across
three runs it is the **only combination in which every case passes `sop_correct`
in every run** — zero flips. Each `v2_reasoned` combination lost a case in at
least one run: `foreign_ownership_headroom_2024` on `v1_concise`,
`fast_entry_trading_currency_2025` on `v3_skeptical`, and one case to an
unparseable-JSON response on `v2_structured`.

**The real difference between these variants is not accuracy any more — it is
stability.** At their best they are near-identical; under repetition the direct
prompt holds and the decomposed one wobbles. That is the more useful finding, and
it is only visible because the comparison was re-run three times instead of once.
A single run would have shown four combinations within one point of each other
and concluded the choice barely mattered.

## Finding 2: the memo variants differ qualitatively — and now, slightly, quantitatively

This section originally reported the three memo variants as scoring
*identically* on every quantitative metric, with the difference visible only on
reading the prose. On the current 9-case set that is no longer quite true, and
the direction of the change is worth noting: `v3_skeptical` now scores **8/8 on
`sop_correct`** against `v1_concise`'s 7/8 and `v2_structured`'s 7/8 — its
instruction to flag rather than resolve uncertainty has started showing up in
the numbers, not just the tone.

![v3_skeptical reporting a coverage gap and asking for analyst judgment, memo rejected.](evidence/screens/interaction-3-analyst-rejects.png)

*`v3_skeptical` on a thin match: it reports the coverage gap outright rather than
writing over it, and the analyst rejected the draft.*

The qualitative difference remains the more important one, and the clearest
example is still `fast_entry_trading_currency_2025` — a case where retrieval
returned SOP-001 (free float) for a document genuinely about fast-entry
thresholds:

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
behaviour and surfaced it for the human, instead of writing over it with
confident-sounding prose. This is a genuine safety property that
`citation_integrity` doesn't capture (it checks that citations are structurally
present, not that the memo is honest about whether they're actually relevant).

**Two corrections to the framing above, both dated after it was written.** The
excerpts call the SOP-001 match "wrong"; that case was subsequently
**re-labeled**, and SOP-001 §1 Purpose is now scored as a defensible, correct
match — its stated scope genuinely covers a mid-cycle eligibility change
(`5-evaluation-report.md` §3.1, problem 4). What `v3_skeptical` was
flagging was therefore *thinness of coverage*, not a retrieval error, which is
still the useful behaviour but not the one originally claimed. And the structural
gap this finding pointed at — nothing distinguishing citation *presence* from
citation *relevance* — has since been closed by the LLM relevance gate
(`prompts/relevance.py`), which screens candidates before they reach the memo at
all. The prose-level backstop kept its value; it is no longer the only layer.

**Decision: `v2_structured` remains the default** for readability, but this
finding is exactly why the project's core guardrail — *the agent drafts, a
human decides* — is load-bearing rather than a formality. It also motivates
future work: prompt the memo drafter to explicitly assess whether the
retrieved SOP content actually addresses the document's content, not just
whether something was retrieved (see `5-evaluation-report.md`,
Limitations).

## Finding 3: latency

End-to-end per case (watcher + applicability_screen + impact_mapper +
memo_drafter), measured across all three runs:

| Combo | p50 | range |
|---|---|---|
| v1_direct / v2_structured | **12.9 s** | 3.3 – 22.9 s |
| v2_reasoned / v2_structured | 13.3 s | 3.5 – 20.9 s |
| v2_reasoned / v1_concise | 13.9 s | 3.5 – 23.2 s |
| v2_reasoned / v3_skeptical | 14.1 s | 2.9 – 31.7 s |

The shipped default is also the fastest, but the spread between variants
(~1.2 s at p50) is well inside run-to-run noise and is **not** a reason to
prefer it — the stability argument in Finding 1 is. Dominated by the three
sequential LLM round-trips; the deterministic diff is negligible.

The bottom of each range is the informative part: it is
`china_a50_out_of_scope`, the correct-refusal case, which finishes in ~3 s
because `applies=false` short-circuits the impact mapper and memo drafter
entirely. Reported per docs/design/brief.md's Phase 8 requirement to surface latency
rather than hide it; no optimization was attempted, since nothing here
approaches an operational SLA problem for a human-reviewed draft tool.

## Why these prompts and not others

Both applicability variants and all three memo variants share a hard-coded
guardrail block (never comment on trading/positioning, cite only text
actually shown, never invent a deadline) baked into the system prompt
itself rather than left to instruction-following alone — this is
deliberate belt-and-suspenders for the ops-not-trading guardrail in
`docs/design/brief.md`, since a single point of prompt-level safety instruction is one
misinterpretation away from failing silently.
