# Evaluation Report

Phase 9 deliverable. Test set: `evals/test_set/cases.json` (8 cases, all
real public FTSE Russell documents, see `evals/test_set/README.md` for
labeling methodology and `corpus/provider_docs/SOURCES.md` for sourcing).
Runner: `scripts/run_eval.py`. Raw output:
`evals/results/eval_run_1784553525.json`.

## What was scored, and why

Per `docs/01-problem-framing.md`'s success criteria, five metrics, each
checked against a hand-label:

- **applicability_correct** — did the applicability screen's applies/
  doesn't-apply match the label.
- **funds_correct** — did the matched-funds set match exactly (only scored
  where applicability was expected true).
- **sop_correct** — for cases with a specific expected SOP, was it among
  the retrieved citations; for the two deliberate "gap" cases, was the
  system honest that nothing confidently matched (a false SOP citation on
  a gap case is scored as a failure, not the absence of one).
- **deadline_correct** — did the extracted deadline contain the expected
  substring, or (for cases with no deadline language in the source)
  correctly return nothing rather than inventing something.
- **citation_integrity** — structural check that every citation on an
  applicable memo has a non-empty document/locator/quote.

Every one of these directly maps to a documented failure mode this project
exists to prevent (missed applicable notice, false-confidence SOP match,
invented deadline, uncited claim) — none of them are generic NLP quality
metrics.

## Headline results (best combo: applicability=v1_direct, memo=v2_structured)

| Metric | Result |
|---|---|
| Applicability correctness | 8/8 |
| Funds correctness | 5/7 |
| SOP match correctness | 5/7 |
| Deadline correctness | 8/8 |
| Citation integrity | 7/7 |

Full per-combo comparison in `docs/02-prompt-engineering.md`.

## Before/after: a real, verified improvement made during this eval run

Deadline extraction initially scored 7/8, missing
`quarterly_review_march_2026` because its source text uses "took effect
from" ("...took effect from the start of trading on Monday, 23 March
2026") — a phrasing the keyword list in
`src/index_copilot/tools/deadline_extraction.py` didn't cover (it only had
"will/shall take effect"). Added "took effect", "takes effect", "came/comes
into effect". Re-ran the full eval: deadline_correct went to **8/8 across
all four prompt combinations**, with no regression on the other 7 cases.
This is a genuine before/after captured by running the eval, not a
retrofit.

## A second before/after, found while preparing the demo script

Running the pipeline live for `docs/05-demo-script.md` surfaced a citation-
integrity bug the eval's own `citation_integrity` metric didn't catch: the
memo drafter's LLM occasionally returned citations with `document:
"corpus/provider_docs/"` (a directory, not a real file) or `locator:
"N/A"` — plausible-looking but fabricated, in direct violation of the
system prompt's "never cite a document or section you were not shown"
rule. The metric missed this because it only checked that citation fields
were non-empty strings, and `"N/A"` passes that check. Fixed by validating
each LLM-returned citation's `document` against the actual set of
documents the model was shown (`_known_documents` in
`nodes/memo_drafter.py`), plus rejecting known placeholder values
regardless. This is a real gap in the eval's own coverage, not just in the
pipeline: **a metric that checks structure but not grounding will pass a
hallucinated-but-well-formed citation** — worth widening
`citation_integrity` to check groundedness, not just non-emptiness, in any
future iteration of this eval set.

## Failure analysis: two real, unresolved limitations

**1. `impact_mapper` retrieval has no relevance threshold, and this eval
proves a naive fixed threshold isn't the fix.** Two cases
(`fast_entry_trading_currency_2025`, `foreign_ownership_headroom_2024`)
are genuinely in-scope changes that none of the three authored SOPs cover
— correct behavior is an honest gap. Instead, retrieval confidently
returned SOP-001 (free float) both times, at cosine distances 0.72 and
0.76. Tempting fix: reject any match above some distance cutoff. But the
one case that *does* have a correct SOP match buried at low rank
(`quarterly_review_march_2026`'s SOP-002 hit) sits at distance **0.96** —
worse than the two false positives. A threshold tight enough to reject the
false positives would also reject the genuine match. With only 8 cases,
picking a magic number here would be overfitting the pipeline to this
exact eval set, not fixing a real problem. **Left as an open limitation**;
the honest next step is a larger eval set before recalibrating anything,
not a plausible-looking threshold now.

**2. The memo drafter doesn't consistently flag when retrieved SOP content
doesn't actually address the document's topic.** Same two cases: only the
`v3_skeptical` memo variant caught and surfaced the SOP-001 mismatch
("the applicability of existing SOPs to these changes is uncertain...
this situation requires analyst judgment"); `v1_concise` and
`v2_structured` both presented the same wrong retrieval as if it were
settled. See `docs/02-prompt-engineering.md`, Finding 2, for the full
comparison. This is scored as `sop_correct: false` in this report, but the
deeper point is that citation *presence* and citation *relevance* are
different things the current pipeline doesn't distinguish — a direction for
future prompt work on the memo drafter (explicitly ask it to assess fit,
not just cite).

## A tried-and-reverted experiment: a methodology glossary for impact_mapper

Prompted by a real question about whether a grounded reference document
(not a vague "you are an expert" persona - actual cited FTSE definitions,
see `corpus/reference/methodology_glossary.md`) could fix the two false
positives in Limitation 1 above. Two designs were built and tested against
this eval set; both were reverted.

**Attempt 1 - shared top-k.** Indexed the glossary in the same Chroma
collection `impact_mapper` searches. Result: no reliable fix for the two
target gap cases, and a new, *reproducible* regression - `quarterly_review
_march_2026` lost its correct (if weak, distance 0.96) SOP-002 match,
because the glossary's well-written definitions out-competed it for the
same top-3 slots. Confirmed across two separate clean eval runs.

**Attempt 2 - kind-filtered separate queries.** Queried the SOP corpus and
the glossary independently (Chroma `where={"kind": ...}`), then compared
each side's best distance: if the closest glossary definition beat the
closest SOP hit, treat it as a gap rather than trust an SOP hit that only
appeared because the SOP-side query always returns its top-k regardless of
relevance. This genuinely fixed `fast_entry_trading_currency_2025`
(consistently, across all 4 prompt combinations) - a real, reproducible
win. But it broke the **flagship free-float case**:
`free_float_alignment_diff`'s citation to SOP-001 §2.1 was suppressed
because the glossary's "Free float" entry embedded at distance 0.6967
against the real SOP-001 match's 0.7088 - a margin of 0.012, purely
because a clean textbook definition and a firm's procedural prose about
the *same concept* will often score similarly, and there's no principled
reason "closest wins" should favor one over the other when they're not
actually in conflict.

**Verdict: reverted.** One reproducible fix does not outweigh a regression
on the project's own showcase example. `impact_mapper` now calls
`retrieve(query, k=3, glossary_k=0)` - the glossary plays no role in
automated gap-detection. What's kept: the glossary content itself (real,
cited, and independently useful - exposed standalone via the MCP
`search_internal_policies` tool with an explicit `kind` label so an
external caller can make their own judgment call about a topically-
overlapping match, which is a decision this pipeline's simple distance
heuristic proved unfit to automate), and the `kind`-tagging infrastructure
in `tools/vector_store.py`, tested and ready if a better disambiguation
approach (e.g. an LLM-judged relevance check rather than raw distance)
is worth trying later.

**A second finding from this exercise, arguably more important than the
glossary result itself: this eval set has more run-to-run noise than
the earlier reports acknowledged.** Two consecutive "clean" eval runs
(same code, same cases, feedback-log contamination ruled out and fixed -
see below) produced different `applicability_correct` and `sop_correct`
scores on `foreign_ownership_headroom_2024` with no code change between
them. Some of this is real: OpenAI's API isn't perfectly deterministic at
temperature 0, and embedding calls have their own floating-point variance
that can flip a ranking when two candidates are this close. Practical
consequence: a single eval run should not be treated as a precise score -
future prompt/retrieval comparisons on this project should average
multiple runs before concluding a change helped or hurt, especially for
metrics already close to a decision boundary.

**A real bug found and fixed along the way:** `tests/test_webapp.py`'s
full-flow test drives the actual graph through `analyst_signoff`, which
calls `record_decision()` - and the test isolated the run-history file but
not the feedback log, so every `pytest` run was silently appending a
stub-mode entry to the real `data/feedback_log.jsonl`. That leftover entry
was then surfaced as misleading "recent analyst decision" context in an
unrelated eval run and looked exactly like a real regression until traced
back to its source. Fixed by isolating `feedback_log.LOG_PATH` in that
test too, same as `run_store.HISTORY_PATH` already was.

## Labeling caveats (documented per BRIEF.md's instruction not to hide compromises)

- `funds_correct` failed on `fast_entry_trading_currency_2025` and
  `quarterly_review_march_2026` because the label excludes the FTSE
  All-Share fund (the source text only discusses FTSE 100/250 constituent
  moves) while the model included it, reasoning that All-Share is a
  superset index. This is a defensible disagreement about scope, not a
  clear model error — recorded as a discrepancy rather than silently
  re-labeled to match the output.
- The flagship diff case (`free_float_alignment_diff`) does not carry an
  exact deadline label because the ground rules document itself never
  states a change-specific effective date (verified directly — see
  `evals/test_set/README.md`). Scored only for topical relevance
  (`deadline_topic_keyword`), not an exact date match.

## What this eval does not cover

- Only one embedding model and one small (20-chunk) internal corpus were
  tested — retrieval-quality conclusions above are specific to this scale
  and would need re-validation on a larger corpus.
- No adversarial or malformed-input cases (corrupted PDF, contradictory
  notices) are in the labeled set yet; `docs/01-problem-framing.md`'s edge
  case list names several of these as explicitly out of scope for the
  capstone build.
- Sample size (n=8) is small by design (real, hand-verified documents take
  time to source and label) — the qualitative findings above are treated
  as directional, not statistically definitive.
