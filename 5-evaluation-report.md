# Evaluation Report

Phase 9 deliverable for index-copilot: an agent that reads index-provider
methodology changes and drafts a cited, sign-off-ready impact memo for an
index-operations analyst.

| | |
|---|---|
| **Test set** | `app/evals/test_set/cases.json` — 9 cases, every one a real public FTSE Russell document (sourcing in `app/corpus/provider_docs/SOURCES.md`, labeling method in `app/evals/test_set/README.md`) |
| **Harness** | `app/scripts/run_eval.py` — runs the real pipeline, 4 prompt-variant combinations, 6 scored metrics plus latency |
| **Headline run** | `app/evals/results/eval_run_1785612837.json` (2026-08-02) — the run that matches the submitted code |
| **Reproduce** | `.venv/bin/python app/scripts/run_eval.py` (needs `OPENAI_API_KEY`, ~3 min) |
| **Grounding backfill** | `.venv/bin/python app/scripts/score_grounding.py` (no API key, pure text processing) |

**How to read this report.** Section 3 is the substance. It lists every real
problem this system had, and splits them by a single question: *did any metric
catch it?* Roughly half were caught only by reading the output as the analyst.
That split is the most important finding here, and it is the reason Section 3.4
adds a metric rather than another labeled case.

---

## 1. What was measured, and why

Six scored metrics plus latency, each checked against a hand-label, each mapping
to a documented failure mode this project exists to prevent — none are generic
NLP quality scores.

| Metric | Question it asks | Failure mode it guards |
|---|---|---|
| `applicability_correct` | Did the applies / doesn't-apply call match the label? | A change to a tracked index is missed, or an irrelevant one is actioned |
| `funds_correct` | Did the matched-fund set match exactly? | The memo is routed to the wrong book of funds |
| `sop_correct` | Was the right internal SOP cited — and, on gap cases, was the system honest that nothing matched? | False-confidence SOP match; a fabricated match scores as failure, not the honest absence of one |
| `sop_locator_correct` | Within a correctly matched SOP, was the *governing section* cited? | Citing the right document but the wrong procedure |
| `deadline_correct` | Was the deadline extracted, or correctly reported absent? | An invented effective date |
| `citation_integrity` | Does every citation have a non-empty document, locator and quote? | Structurally malformed evidence |
| `citation_grounded` | Does every citation's quote actually appear in the document it names? | A fabricated-but-well-formed citation (added 2026-08-02 — see §3.4) |
| `latency_ms` | End-to-end wall time per case | Reported, not gated — see §2.3 |

`citation_integrity` and `citation_grounded` look similar and are not. The first
checks that the fields are *filled in*. The second checks that they are *true*.
Section 3.4 is the story of why the difference matters, told with the case that
forced it.

---

## 2. Headline results

### 2.1 Scores — current code

Best combination: `applicability=v1_direct`, `memo=v2_structured`. Run
`eval_run_1785612837.json` (2026-08-02).

| Metric | Result |
|---|---|
| Applicability correctness | **9/9** |
| Funds correctness | 6/8 |
| SOP match correctness | **8/8** |
| SOP locator correctness | **6/6** |
| Deadline correctness | **9/9** |
| Citation integrity | **8/8** |
| Citation grounded | **8/8** |

Per-case, this combination:

| Case | Result | Latency |
|---|---|---|
| `free_float_alignment_diff` (flagship) | PASS | 20.7 s |
| `free_float_market_consultation_notice` | PASS | 14.7 s |
| `fast_entry_trading_currency_2025` | `funds_correct` fail | 12.0 s |
| `nationality_update_2025` | PASS | 12.7 s |
| `free_float_test_clarification_2025` | PASS | 12.9 s |
| `quarterly_review_march_2026` | `funds_correct` fail | 12.6 s |
| `foreign_ownership_headroom_2024` | PASS | 13.9 s |
| `china_a50_out_of_scope` | PASS (correct refusal) | 3.5 s |
| `fast_entry_ground_rules_followup_2025` | PASS | 14.1 s |

**Both `funds_correct` failures are the same known labeling disagreement**, not
two independent errors: the label excludes the FTSE All-Share fund on notices
that only discuss FTSE 100/250 constituent moves, while the model includes it,
reasoning that All-Share is a superset index. That is a defensible reading, and
it is recorded as a discrepancy rather than silently re-labeled to match the
output. See §6.

Full per-combination comparison, and the prompt-variant analysis it supports, is
in `4-prompt-comparison.md`.

### 2.2 Consistency

This report's own guidance (§5) is that a single run is not a precise score. So
the headline was reproduced across **three independent runs**: `eval_run_1785612837`
(01:03), `eval_run_1785666786` (16:03) and `eval_run_1785667259` (16:10), the
last of which scores `citation_grounded` natively.

| Metric | Run A | Run B | Run C | Range |
|---|---|---|---|---|
| Applicability correctness | 9/9 | 9/9 | 9/9 | **0** |
| Funds correctness | 6/8 | 6/8 | 6/8 | **0** |
| SOP match correctness | 8/8 | 8/8 | 8/8 | **0** |
| SOP locator correctness | 6/6 | 6/6 | 6/6 | **0** |
| Deadline correctness | 9/9 | 9/9 | 9/9 | **0** |
| Citation integrity | 8/8 | 8/8 | 8/8 | **0** |
| Citation grounded | 8/8¹ | 8/8¹ | 8/8 | **0** |

¹ backfilled offline by `app/scripts/score_grounding.py`; runs A and B predate the
metric being wired into the harness.

Per-case `sop_correct` was identical in all three runs, case by case — not just
equal in total. On the current code, on the headline combination, the pipeline is
stable.

That is a narrower claim than "the pipeline is deterministic", and the difference
matters. §5 records two consecutive clean runs that *did* disagree, on
`foreign_ownership_headroom_2024`, under earlier code. What changed since is that
the two metrics that used to wobble — applicability on `nationality_update_2025`,
SOP matching on the gap cases — were both given structural fixes (§3.1, problems
2 and 3) rather than left near a decision boundary. Stability here is a
consequence of those fixes, not evidence that variance is gone: a case sitting
close to a boundary can still flip, and the honest guard remains averaging
multiple runs before concluding a change helped.

**And one instability worth reporting rather than burying.** Run C hit a hard
error on a *non-headline* combination: `quarterly_review_march_2026` under
`v2_reasoned`/`v2_structured` failed with `Extra data: line 37 column 1 (char
1814)` — the model returned trailing content after its JSON object, so the
response could not be parsed. The harness recorded it as `ERROR` and continued,
which is why that combination reports 8/8 rather than 9/9: one case is *missing*,
not failed. This did not occur in runs A or B, and did not touch the headline
combination in any run. It is a live reminder that a structured-output pipeline
has a failure mode that isn't a wrong answer — it's no answer — and that a
harness's job is to record that distinctly rather than silently score it as a
miss.

### 2.3 Latency

End-to-end per case, headline combination: **p50 12.9 s, range 3.5–20.7 s**
(all 36 case×combination runs: p50 14.0 s, max 31.7 s). Each applicable case is
three sequential LLM round-trips (applicability → relevance gate → memo) plus
embedding calls for retrieval; the deterministic diff is a negligible share.

The fastest case is the most informative one. `china_a50_out_of_scope` completes
in **3.5 s against a 12–21 s norm** because `applies=false` short-circuits the
pipeline — the impact mapper and memo drafter never run. The refusal path isn't
just labelled correctly, it visibly stops downstream work.

Latency is reported, not gated: this is an analyst-in-the-loop drafting tool with
a human sign-off step, so a 20-second draft is not a constraint worth optimizing
against correctness. Every LLM and embedding call logs its own `latency_ms`
(`llm/client.py`), so the breakdown is available per node without re-running.

---

## 3. Problems found, and how they were fixed

Every entry below is a real defect in this system, with its root cause, its fix,
and its before/after. They are grouped by the question that turned out to matter
most.

### 3.1 Caught by the eval — a metric moved

| # | Problem | Root cause | Before → after |
|---|---|---|---|
| 1 | A real deadline was missed on `quarterly_review_march_2026` | The keyword list in `tools/deadline_extraction.py` had "will/shall take effect" but not "took effect from", which is what the source says | `deadline_correct` **7/8 → 8/8**, all 4 combos, no regression |
| 2 | Retrieval confidently returned SOP-001 on two genuine coverage gaps | `impact_mapper` had no concept of relevance — "closest by embedding" was treated as "governs" | `sop_correct` **4/7 → 5/7**; `affected_sops` on true-match cases went from 3 chunks to 1 |
| 3 | `nationality_update_2025` flipped to `applies=false` | A cross-recognition rule naming both a tracked and a non-tracked index series was read as out-of-scope because the non-tracked one was mentioned | applicability **7/8 → 8/8**, `sop_correct` 5/7 → 6/7, `citation_integrity` 6/7 → 7/7 |
| 4 | Two fast-entry cases scored as failures for a *correct* reading | The label demanded the gate reject a defensible literal match on SOP-001 §1 Purpose | `sop_correct` **6/8 → 8/8**, by re-labeling rather than re-prompting |

Fix 2 is the substantive one. Retrieval still returns its closest-k chunks, but
an LLM gate (`prompts/relevance.py`) now judges each candidate `governs` /
`uncertain` / `unrelated` against what actually changed. Only `governs`
candidates become `affected_sops`; the rest move to `ImpactResult.screened_out`
*with the gate's stated reason*, so a rejected match stays visible and auditable
rather than silently dropped. `gap_found` is now driven by "did anything survive
the gate", not "did retrieval return anything".

Fix 4 deserves its own note, because the honest choice was not the flattering
one. The gate consistently read SOP-001 §1 Purpose — whose stated scope is "how
a mid-cycle change to [the eligibility] screens is actioned" — as governing a
fast-entry eligibility change. Read literally, it does. The original label
demanded a gap. A prompt tweak to force "uncertain" was tried first, changed no
outcome across the full case set, and was reverted rather than shipped as
complexity tuned to two cases. The label was changed instead, with the old label
and the reasoning preserved in each case's `note` field rather than overwritten.
The stricter original reading is kept on the record in §7.2 for a reviewer who
prefers it.

### 3.2 Rejected with evidence — changes that were *not* shipped

A negative result that stops a plausible change from shipping is worth as much
as a fix, and both of these are recorded because the evidence against them is
specific.

**A fixed distance threshold for retrieval.** The obvious fix for problem 2:
reject any match beyond some cosine cutoff. The eval killed it. The two false
positives sat at distances **0.72 and 0.76**; the one genuine SOP match buried at
low rank (`quarterly_review_march_2026` → SOP-002) sat at **0.96** — *worse than
both*. Any threshold tight enough to reject the false positives also rejects the
real match. With 9 cases, choosing a cutoff here would be fitting the pipeline to
this exact set. Rejected; the LLM gate was built instead.

**A methodology glossary to help the gate.** Two designs, both reverted.
*Shared top-k* regressed `quarterly_review_march_2026` — the glossary's clean
definitions out-competed the real SOP-002 chunk for the same slots, reproducibly
across two clean runs. *Kind-filtered separate queries* genuinely fixed
`fast_entry_trading_currency_2025` across all four combos — a real win — but
broke the **flagship**: SOP-001 §2.1 was suppressed because the glossary's "Free
float" entry embedded at 0.6967 against the real match's 0.7088, a margin of
**0.012**. A textbook definition and a firm's procedure about the same concept
will always score close, and nothing principled makes "closest wins" the right
tiebreak. One reproducible fix does not outweigh a regression on the project's
own showcase case. Reverted. What was kept: the glossary content itself, exposed
standalone through the MCP `search_internal_policies` tool with an explicit
`kind` label, so an external caller can make the judgment call this pipeline's
distance heuristic proved unfit to automate.

### 3.3 Caught only by reading the output — no metric moved

This is the important half.

| # | Problem | What the metrics said | How it was actually found |
|---|---|---|---|
| 5 | A carve-out clause reported as the extracted deadline | `deadline_correct` **9/9**, before and after | Reading the rendered memo as the analyst |
| 6 | Fabricated citations — `document: "app/corpus/provider_docs/"`, `locator: "N/A"` | `citation_integrity` **passed** (non-empty strings) | Preparing the demo script |
| 7 | Diff output incoherent: mid-clause truncation, page footers quoted as content, an appendix footnote outranking an eligibility threshold | No metric existed | A direct professional review — "as a policy head, could you actually make sense of this?" Answer: no |
| 8 | 82,869 characters of raw HTML handed to the LLM | No metric existed | Running the real `.html` corpus file instead of the hand-cleaned demo `.txt` |
| 9 | The memo never said what to *do* | No metric existed | Reading the flagship memo as the analyst |
| 10 | Deadline missed on the real press release: the keyword list had "will/shall take effect", "took effect", "takes effect" — but not bare **"take effect"** | `deadline_correct` **9/9** | Re-running the demo against the real `.html` |
| 11 | Extracted "deadline" was **531 characters of flattened HTML table** ending in the real date | `deadline_correct` **9/9** | Same run |

**Problems 10 and 11 are the sharpest instance of this whole section**, and
they were found on 2026-08-02 while recapturing demo evidence. The labeled case
for the March 2026 quarterly review carries a hand-transcribed `document_text`.
The transcription says *"…were implemented … and **took** effect"*. The document
it was transcribed from says *"…will be implemented … and **take** effect"*.

That one tense shift is the difference between a keyword hit and a miss. The
eval scored `deadline_correct` 9/9 on every run — against a transcription that
was kinder to the extractor than its own source. Separately, HTML table cells
carry no sentence-ending punctuation, so collapsing whitespace glued the
constituent tables onto the following sentence.

Both are fixed with regression tests (`app/tests/test_deadline_extraction.py`):
bare `"take effect"` added to `_KEYWORD_PATTERNS`, and blank lines now treated
as block boundaries while single newlines (PDF line wraps) still collapse.
Verified: the real `.html` now yields the clean 165-character sentence, and the
transcribed case is unchanged.

**The generalisable point is not about deadlines.** It is that *the eval set's
own transcription* was doing what the demo's `.txt` inputs did in problem 8 —
presenting a cleaner world than the one the tool runs in. A labeled case
transcribed by hand from a source is a second place for reality to leak out,
and nothing in this eval checks a case's text against the document it claims to
come from.

**#5 — the debugged failure case.** Full root-cause writeup, with three verbatim
CLI runs, is `evidence/debugged-failure-deadline-extraction.md`. Summary: the
flagship memo printed *"For the avoidance of doubt, free float and shares in
issue updates which are due to be implemented on the review effective date will
not be included within the calculation"* under the heading "Deadline (extracted,
not estimated)". That is a carve-out clause stating what is *excluded from a
calculation*. It scored a pass because the flagship's label is
`deadline_keyword: null, deadline_topic_keyword: "free float"`, which the scorer
reads as *pass if nothing is returned, or if what is returned mentions free
float*. The wrong sentence mentioned free float. Three distinct root causes
(keyword presence treated as sufficient; relevance scored on undifferentiated
vocabulary; the relevance check skipped entirely when only one candidate
survived — i.e. weakest exactly when evidence was weakest), three fixes, and an
admitted residual limitation recorded in the module docstring rather than papered
over.

**#7 — diff coherence.** `watcher.py` built citations straight from word-level
`difflib` opcodes, which have no concept of a sentence, no move detection, and no
way to tell rule text from a page footnote. On the flagship pair this produced
220 changes across 26 sections, with the one change that mattered buried among
them. Now two explicit layers: find the differing words (unchanged, still
deterministic), then interpret them — statement-level alignment, page furniture
detected by *repetition* rather than by provider-specific regex, structural
regions (footnotes, appendices, front matter) tagged and graded administrative,
severity graded by an ordered rule set that records *why* each grade was assigned,
and themes grouping changes touching the same stated percentage. On the flagship
that yields exactly one theme — "free float (10%)" across §6.4, §5 Nationality
and §4.1 — which is the real verified methodology change from `SOURCES.md`.
26 tests in `app/tests/test_watcher.py`, each named for the specific misreading it
prevents. **Evidence stays deterministic; interpretation became a layer above
it** — resolving the "diffing is deterministic, not LLM-estimated" guardrail
without breaking it.

![Change ledger: the free-float theme recognised as one change across three sections, redlined, severity graded.](evidence/screens/change-ledger.png)

*The interpretation layer on the flagship pair. One theme — free float (10%) —
spanning §6.4, §5 Nationality and §4.1, rather than three unrelated edits; each
change redlined verbatim and graded with its reason.*

**#8 — HTML ingestion.** `document_fetcher.py` decoded anything non-PDF as plain
text, so the real quarterly-review press release reached the model as 82,869
characters of markup. The cascade: the memo went *more* vacuous, the deadline was
lost entirely (`None`, despite a real 23 March 2026 date in the document), and
the relevance gate admitted two boilerplate SOP `intro` sections as "governing".
The demo used a hand-cleaned `.txt` version of the same document, which is
exactly why this never surfaced. Fixed with real HTML→text extraction:
**82,869 → 7,673 characters**, and the case now scopes correctly to FTSE 100/250.
The lesson generalises past the bug: *the demo inputs were cleaner than reality,
and that difference was hiding a defect.*

**#9 — the memo didn't say what to do.** The flagship memo said the changes
"impact how index constituents are evaluated for inclusion" — true, and useless.
Meanwhile SOP-001 §2.1 *already contains* the four numbered steps the analyst
should take. The pipeline retrieved that section and threw the steps away:
`_QUOTE_CHARS = 400` in `impact_mapper.py` clipped the chunk to its opening
sentence, so the procedure never reached the drafter. Fixed by adding a
**"What to do"** part to the memo prompt and raising the quote window to 1200
characters. Same inputs, same retrieval — the memo now lists SOP-001 §2.1's
actual four steps. Related, same review: `tools/vector_store.py` read the heading
`# SOP-001: Constituent Eligibility Screening` and then did
`heading_text.split(":")[0]`, keeping the internal code and discarding the
readable title, so every citation addressed the analyst in codes they don't think
in. Now labelled title-first.

### 3.4 The metric gap this exposed — and the metric that closes it

Problems 5 and 6 share a shape, and it is the most generalisable thing in this
report:

> **A structural check is not a correctness check.** `deadline_correct` asked
> "is a deadline present and topically related", never "is this sentence a
> deadline". `citation_integrity` asked "are the fields non-empty", never "is
> this quote real".

Earlier versions of this report named that gap and left it as a proposal. It is
now implemented. **`citation_grounded`** (`app/src/index_copilot/tools/citation_grounding.py`)
resolves each citation's named document to real text and checks that the quote
actually reconstructs against it. It is pure text processing — no API calls — so
it could be **backfilled across every eval run ever recorded**, including runs
from code versions that no longer exist.

Two design points, because the metric is only worth as much as its honesty:

- **Redline halves are checked against the right version.** The watcher writes
  changes as `[was: …] [now: …]`; the "was" text is by definition absent from the
  current document. Checking it against the current version would fail every
  correct diff citation.
- **Legacy formats resolve.** Older runs labelled documents as a bare `SOP-001`
  (before the readable-names fix) and marked elisions with `...` rather than `…`.
  Scoring those correct citations as fabricated *because a format changed* would
  have manufactured a before/after improvement that never happened. Each legacy
  shape has a test pinning it as resolvable (`app/tests/test_citation_grounding.py`).

**Backfilled result, headline combination, oldest tracked run → current:**

| Run | Date | `citation_grounded` |
|---|---|---|
| `eval_run_1784553525` | 2026-07-20 | **5/7** |
| `eval_run_1784768112` | 2026-07-23 | 6/6 |
| `eval_run_1784768713` | 2026-07-23 | 6/6 |
| `eval_run_1784902971` … `…904088` | 2026-07-24 | 7/7 |
| `eval_run_1784911346` | 2026-07-24 | 8/8 |
| `eval_run_1785612837` | 2026-08-02 | **8/8** |

The two failures in the oldest run are both genuine fabrications: a citation to
`app/corpus/provider_docs/` (a directory, naming no document) and one to
`DIFF EXCERPT` (a section header from the prompt, not a document at all). Both
passed `citation_integrity` at the time. They were closed by the
`_known_documents` validation in `memo_drafter.py` — a fix that, when it was
made, **had no metric to prove it worked**. This metric now confirms it
retrospectively, with a number.

**And it immediately found two live ones**, both on real 2026-08-02 output, both
scored `PASS` by every pre-existing metric.

*First — a placeholder.* The `v1_concise` variant returned a flagship citation
with `locator` and `quote` both set to the literal string `"none found"`.
Non-empty on both counts, so `citation_integrity` scored it `True` and the case
status read `PASS`. The placeholder list in `memo_drafter.py` was extended in
response, with a comment stating plainly that a fixed list of literals will
always miss the next phrasing the model invents, and that the grounding check —
not the list — is the actual guarantee. Confirmed fixed: no `"none found"`
citation survives in the run taken after the change.

*Second, and more interesting — the system quoting itself.* On the flagship, both
`v1_concise` and `v3_skeptical` produced a citation attributed to the ground
rules PDF whose quote reads:

> "a stated figure changed: 10% / 25% → 10%; 6.3 Minimum voting rights…"

That sentence is **not in the provider document**. It is not in the prior version
either — verified directly against both PDFs. It is the *watcher's own summary
language* about the change, handed back as though it were text lifted from the
source. Every structural guard passes it: the document is real, the locator is
real, all three fields are non-empty, and the document is one the model was
genuinely shown, so `_known_documents` admits it too. Only checking the quote
against the document catches it.

This is the failure mode the whole citation apparatus exists to prevent — a memo
presenting the system's own inference as provider evidence — and it survived
every metric this project had until today. Two notes on scope, because the
finding should not be overstated: it appears on the `v1_concise` and
`v3_skeptical` memo variants and **not** on the shipped default
(`v2_structured`, 8/8 grounded across all three runs), and it is recorded here as
a live open defect rather than a fixed one. The fix belongs in the memo prompt —
requiring that a quote be copied, never composed — and prompt changes on this
project are not shipped without an eval run beside them (§3.1, problem 4). It is
listed in §7.

---
## 4. Safety, refusal and escalation

Scenario 1 (decision support, not action) requires that the agent decline
out-of-scope requests, escalate rather than guess, and keep sensitive business
data out of logs. Each is demonstrated against a real case rather than asserted.
Design rationale lives in `6-engineering-justification.md`; this section is
the evidence that it works.

**Refusal — verified, not hypothetical.** `china_a50_out_of_scope` is a real FTSE
China A50 ground-rule notice. Fenwick Street genuinely doesn't track that index,
and the pipeline returns `applies=false` with "no action needed". It is scored
like every other case (`applicability_correct`, passing) and, as §2.3 notes, the
refusal is structural rather than cosmetic: the case completes in 3.5 s against a
12–21 s norm because the downstream nodes never run.
Evidence: `evidence/logs/interaction-2-out-of-scope.log`, and:

![Memo reads: does not apply to any tracked index. No action needed.](evidence/screens/interaction-2-out-of-scope.png)

**Escalation — a coverage gap reported as a gap.**
`foreign_ownership_headroom_2024` is a genuine, in-scope change that none of the
three authored SOPs cover. The correct behavior is an honest gap, and the
relevance gate produces one: it judges all three retrieved candidates
`unrelated`, each with a stated reason preserved in `screened_out`, and reports
`gap_found`. This is the case that used to draw a false-confidence SOP-001
citation (§3.1, problem 2). Two independent layers back this up — the structural
gate, and the `v3_skeptical` memo variant as a prose-level backstop that surfaces
"this situation requires analyst judgment" rather than writing over uncertainty.
Evidence: `evidence/logs/interaction-5-relevance-gate.log`, and:

![Relevance gate: three retrieved candidates, each judged unrelated with a stated reason, reported as a coverage gap.](evidence/screens/interaction-5-relevance-gate.png)

*A rejected match stays visible with its reason. The gap is the finding, not an
error state.*

**Human sign-off is structural.** `MemoDraft.requires_signoff` is always `True`
for an applicable document, and the graph's `analyst_signoff` interrupt means
nothing downstream treats a draft as actionable until a human decides. This is a
graph-level guarantee, not a convention a node could skip.

![Draft memo stamped Rejected after analyst sign-off.](evidence/screens/interaction-3-analyst-rejects.png)

*The interrupt exercised in the negative. No log can show this — the stamp only
exists in the rendered view.*

**PII-safe logging.** The honest version, stated in full in
`6-engineering-justification.md`: the largest part of this guarantee is
scope. The system reads public provider methodology documents and Fenwick
Street's own authored SOPs. No personal data, customer records or holdings data
enter it at any point, so there is no PII to redact and a redaction layer would
be theatre. What the structured logs contain is metadata only — `node`,
`variant`, `model`, `latency_ms`, counts — never the prompt, the document text,
or the drafted memo. Two exceptions are named rather than glossed:
`llm_call_unparseable` logs up to 500 characters of raw model output (a
malformed-JSON failure is undiagnosable otherwise, and it carries model output
rather than source content), and `data/run_history.jsonl` /
`data/feedback_log.jsonl` persist run state and sign-off decisions including
document text — application state rather than logs, both gitignored, so run
content never enters version control or the submission package. The API key is
read from `.env`, never logged on any path including failures.

**A logging bug found and fixed, because it is the kind that matters.**
`app/tests/test_webapp.py` drove the real graph through `analyst_signoff`, which
calls `record_decision()`. The test isolated `run_store.HISTORY_PATH` but not
`feedback_log.LOG_PATH`, so **every `pytest` run silently appended a stub-mode
entry to the real `data/feedback_log.jsonl`**. That entry was later surfaced as
"recent analyst decision" context in an unrelated eval run and looked exactly
like a genuine regression until traced back. Fixed by isolating the feedback log
in that test too. Worth recording because it is a test writing to production
state — a category of bug that erodes the trustworthiness of every number
produced beside it.

---

## 5. What this evaluation does not cover

Stated plainly, per `docs/design/brief.md`'s instruction not to hide compromises.

- **Sample size is the binding constraint.** n=9 is small by design — real,
  hand-verified documents take time to source and label. Every qualitative
  finding above is directional, not statistically definitive. A larger labeled
  set is worth more than any further tuning against these nine.
- **A permissive label eventually accepts a wrong answer.** Demonstrated, not
  theorised: see §3.3 problem 5. `deadline_correct` scored 9/9 throughout while
  the flagship reported a carve-out clause as its deadline. Nothing in the metric
  was broken; it was measuring presence and topicality, not whether the sentence
  was a deadline at all.
- **Two defects of that shape were found, and both were caught by reading the
  output, not by a metric.** The honest conclusion is that this eval set measures
  whether the pipeline produces *well-formed* answers, not whether a practitioner
  would *accept* them. `citation_grounded` (§3.4) closes one instance of that gap.
  It does not close the general case.
- **Run-to-run variance is real and was under-acknowledged in earlier versions of
  this report.** Two consecutive clean runs, same code, same cases, once produced
  different `applicability_correct` and `sop_correct` scores on
  `foreign_ownership_headroom_2024`. OpenAI's API is not perfectly deterministic
  at temperature 0, and embedding variance can flip a ranking when two candidates
  are close. Practical consequence, now applied throughout: a single run is not a
  precise score, and comparisons average multiple runs.
- **Retrieval conclusions are scale-specific.** One embedding model, one small
  (~20-chunk) internal corpus. They would need re-validation at larger scale.
- **The provider-agnostic claim is partly falsified, deliberately unfixed.**
  Tested against two real S&P methodology PDFs: furniture detection and
  theme/severity ranking generalised to an unseen provider; `_section_headings`
  did not, and equations leak through as material changes. Left unfixed before
  the deadline because the material-change path the memo rests on works, the
  labels are cosmetic, and a heading detector rewritten under deadline pressure
  is how this layer earned its last regression. Full result in
  `6-engineering-justification.md`.
- **Not in the labeled set:** corrupted/malformed document fetch (unit-tested in
  `app/tests/test_webapp.py`, but a failed fetch never reaches the scored nodes);
  true supersession handling (out of scope per `2-problem-framing.md` —
  case 9 tests *current behavior* against a superseding-adjacent real notice, it
  does not add supersession awareness); out-of-order version submission (the
  watcher's diff assumes chronological input).

---

## 6. Labeling caveats

- **`funds_correct` (6/8).** Both failures are one disagreement: the label
  excludes the FTSE All-Share fund on notices discussing only FTSE 100/250
  constituent moves; the model includes it, reasoning that All-Share is a
  superset index. Defensible on both sides. Recorded as a discrepancy rather
  than re-labeled to match the output — unlike the fast-entry case (§3.1,
  problem 4), this one was never put to an explicit leave-vs-relabel decision,
  and it remains open.
- **The flagship carries no exact deadline label.** The ground rules document
  itself never states a change-specific effective date — verified directly; that
  framing lives only in the separate changelog, which the pipeline *does* extract
  "June 2026" from in a different case. So the flagship is scored for topical
  relevance only. §3.3 problem 5 is the story of how that permissiveness was
  eventually exploited by a wrong answer.

---

## 7. Next-step improvements

In priority order, with the reasoning for the ranking.

1. **Grow the labeled set.** n=9 is the binding constraint on every conclusion
   here — more than variance, more than any individual metric. Directly targets
   §5's first two bullets.
2. **Stop the memo drafter composing quotes** (open defect, found today — §3.4).
   On the `v1_concise` and `v3_skeptical` variants the drafter cites the
   watcher's own summary language as though it were verbatim provider text. The
   fix is a memo-prompt rule that a quote must be copied, never composed, plus
   `citation_grounded` as the check that it held. Not shipped here because prompt
   changes on this project go with an eval run beside them, and the defect does
   not affect the shipped default variant.
3. **Extend grounding from citations to prose.** `citation_grounded` checks that
   quoted evidence is real. It does not check that the memo's *narrative* is
   consistent with that evidence. The known instance: the flagship memo once said
   free float moved "from 10% to 10%" for UK companies while its own citation
   correctly showed 25% → 10% for non-UK. The diff layer had it right and the
   prose layer garbled it, and no metric covers that path.
4. **A relevance-vs-presence metric for SOP citations.** The gate decides
   `governs` / `unrelated`, but nothing scores whether the *cited section* is the
   one an analyst would have reached for. This is the §3.1 problem-2 distinction
   applied one level deeper.
5. **Fix `_section_headings` for non-FTSE providers**, closing the falsified half
   of the provider-agnostic claim (§5).
6. **Drop worked examples from the material-change path.** Still live in today's
   run: the flagship cites *"It also has 25m unlisted [was: Specified Weighted
   Voting Rights Shares…]"* as a material change. It is the document's worked
   example, not a rule. Inflates counts and misleads.
7. **Real tracing.** Structured logging exists (`node`, `variant`, `model`,
   `latency_ms`, success/failure per call) and satisfies the letter of the
   deployment requirement, but there is no trace backend or run-tree view. Note
   for whoever wires LangSmith: `llm/client.py` deliberately uses the raw OpenAI
   SDK rather than LangChain chat models, so zero-config callback tracing will
   *not* capture the LLM calls — wrap the client with
   `langsmith.wrappers.wrap_openai()` or decorate `call_structured` with
   `@traceable`.

---

## Appendix — chronological improvement log

The working record this report was built from: every eval run, fix, experiment
and reversal in the order it happened, 2026-07-20 to 2026-07-27. Sections 1-7
above are the analysed version; nothing here is deleted, and where the two
disagree the sections above are current.

Two notes for reading it. Its "latest run" references point at
`eval_run_1784911346` (2026-07-24), which predates the diff-interpretation
layer, the HTML fetcher fix and the deadline-extraction fix - the current run is
`eval_run_1785612837`, scored in section 2. And its closing note that "the
coherence metric proposed below is worth more than another labeled case" refers
to what is now section 3.4, where that metric is built rather than proposed.

---

Phase 9 deliverable. Test set: `app/evals/test_set/cases.json` (9 cases, all
real public FTSE Russell documents, see `app/evals/test_set/README.md` for
labeling methodology and `app/corpus/provider_docs/SOURCES.md` for sourcing).
Runner: `app/scripts/run_eval.py`. Raw output:
`app/evals/results/eval_run_1784553525.json`; latest (post applicability-prompt
fix and the adversarial case added below):
`app/evals/results/eval_run_1784911346.json`.

### What was scored, and why

Per `2-problem-framing.md`'s success criteria, five metrics, each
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

### Headline results (best combo: applicability=v1_direct, memo=v2_structured)

| Metric | Result |
|---|---|
| Applicability correctness | 9/9 |
| Funds correctness | 6/8 |
| SOP match correctness | **8/8** |
| Deadline correctness | 9/9 |
| Citation integrity | 8/8 |

SOP match correctness moved from 5/7 to 6/7 (of the original 8) after the
applicability-prompt fix described below (`nationality_update_2025` now
passes end to end; see "Applicability screen fix"), then to **8/8** after
the Tier 2 #4 re-labeling described in "Fast-entry re-labeling" below,
which resolved the one remaining disagreement on both `fast_entry_*` cases
rather than leaving it open. `funds_correct` (6/8) is untouched by that
decision — it's a separate, unrelated disagreement about whether the FTSE
All-Share fund is in scope for an FTSE 100/250-only notice (see "Labeling
caveats").

Full per-combo comparison in `4-prompt-comparison.md`.

### Before/after: a real, verified improvement made during this eval run

Deadline extraction initially scored 7/8, missing
`quarterly_review_march_2026` because its source text uses "took effect
from" ("...took effect from the start of trading on Monday, 23 March
2026") — a phrasing the keyword list in
`app/src/index_copilot/tools/deadline_extraction.py` didn't cover (it only had
"will/shall take effect"). Added "took effect", "takes effect", "came/comes
into effect". Re-ran the full eval: deadline_correct went to **8/8 across
all four prompt combinations**, with no regression on the other 7 cases.
This is a genuine before/after captured by running the eval, not a
retrofit.

**Follow-up hardening (docs/design/roadmap.md Tier 2 #2).** The 8-case set already
scores 8/8 on `deadline_correct`, so this round added phrasings the set
doesn't happen to exercise but real provider documents do: "with immediate
effect" (previously unmatched — it contains "effect" but not "effective"
and no prior pattern covers a bare "effect" noun), "no later than",
"commencing", "applicable from". Added 12 unit tests in
`app/tests/test_deadline_extraction.py` (this module had none before —
covering the keyword patterns, the negative "ineffective" word-boundary
case, hint-based disambiguation, and the newline-collapsing behavior)
since the module is deterministic and cheap to pin down directly, without
needing the live eval. Re-ran the full eval after the change:
`deadline_correct` held at 8/8 across all four combos — no regression from
the wider keyword list. The module's docstring now names its remaining
brittleness explicitly (a fixed keyword list will miss any real phrasing
not in `_KEYWORD_PATTERNS`, e.g. a bare "as of \<date\>" with no
accompanying effective/deadline word) rather than implying the list is
exhaustive.

### A second before/after, found while preparing the demo script

Running the pipeline live for `3-demo-script.md` surfaced a citation-
integrity bug the eval's own `citation_integrity` metric didn't catch: the
memo drafter's LLM occasionally returned citations with `document:
"app/corpus/provider_docs/"` (a directory, not a real file) or `locator:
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

### Failure analysis: two real, unresolved limitations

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
settled. See `4-prompt-comparison.md`, Finding 2, for the full
comparison. This is scored as `sop_correct: false` in this report, but the
deeper point is that citation *presence* and citation *relevance* are
different things the current pipeline doesn't distinguish — a direction for
future prompt work on the memo drafter (explicitly ask it to assess fit,
not just cite).

### A tried-and-reverted experiment: a methodology glossary for impact_mapper

Prompted by a real question about whether a grounded reference document
(not a vague "you are an expert" persona - actual cited FTSE definitions,
see `app/corpus/reference/methodology_glossary.md`) could fix the two false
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

**A real bug found and fixed along the way:** `app/tests/test_webapp.py`'s
full-flow test drives the actual graph through `analyst_signoff`, which
calls `record_decision()` - and the test isolated the run-history file but
not the feedback log, so every `pytest` run was silently appending a
stub-mode entry to the real `data/feedback_log.jsonl`. That leftover entry
was then surfaced as misleading "recent analyst decision" context in an
unrelated eval run and looked exactly like a real regression until traced
back to its source. Fixed by isolating `feedback_log.LOG_PATH` in that
test too, same as `run_store.HISTORY_PATH` already was.

### The relevance gate: the LLM-judged fix Limitation 1 pointed to

The glossary experiment above closed by naming the principled alternative to
a raw-distance heuristic: "an LLM-judged relevance check rather than raw
distance." That check is now built (`app/src/index_copilot/prompts/relevance.py`,
wired into `nodes/impact_mapper.py`) and this section is its before/after.

**What it does.** Retrieval still returns its closest-k SOP chunks, but
"closest" was never "governs" - that was the whole of Limitation 1. After
retrieval, an LLM gate reads each candidate against what changed and rules
`governs` / `uncertain` / `unrelated`. Only `governs` candidates become
`affected_sops`; the rest move to a new `ImpactResult.screened_out` field
with the gate's one-line reason, so a rejected match is visible and
auditable, never silently dropped. `gap_found` is now driven by "did any
candidate survive the gate", not "did retrieval return anything". This is
exactly the citation-presence-vs-relevance distinction Limitation 2 said the
pipeline wasn't making.

**Before/after, headline combo (applicability=v1_direct, memo=v2_structured),
same 8 cases.** Raw runs: `app/evals/results/eval_run_1784768112.json` (before)
and `eval_run_1784768713.json` (after).

| Metric | Before | After |
|---|---|---|
| Applicability correctness | 7/8 | 7/8 |
| Funds correctness | 4/7 | 4/7 |
| **SOP match correctness** | **4/7** | **5/7** |
| Deadline correctness | 8/8 | 8/8 |
| Citation integrity | 6/7 | 6/7 |

Per-case, what the gate did to `sop_correct`:

- `foreign_ownership_headroom_2024` (a genuine gap): **False → True.** The
  gate judged all three retrieved candidates (SOP-001 §2.1 free float,
  SOP-001 intro, SOP-002 intro) `unrelated` and returned a clean gap -
  precisely the false positive Limitation 1 was about.
- `free_float_alignment_diff` (flagship, real SOP-001 match): **True → True,
  not regressed** - the outcome the reverted glossary experiment broke. The
  gate kept SOP-001 §2.1 and screened out the Index Register chunk and a
  stray SOP-002 chunk that retrieval had also returned.
- `quarterly_review_march_2026` (real SOP-002 match): **True → True.** Kept
  SOP-002 §1 (which is specifically about processing quarterly review
  results) and screened the SOP-001 free-float chunk retrieval also
  surfaced.
- `free_float_market_consultation_notice`, `free_float_test_clarification_2025`:
  both stayed True.

A precision gain the single `sop_correct` bit doesn't capture: on the true-
match cases, `affected_sops` went from 3 chunks (real SOP + an Index Register
chunk + a cross-SOP chunk) down to just the genuinely governing section. The
memo now cites the one section that matters instead of three, the register
among them.

**The honest residual (historical - resolved 2026-07-24, see "Fast-entry
re-labeling" below): `fast_entry_trading_currency_2025` stayed False.** The
gate correctly screened out SOP-001 §2.1 (free float) as unrelated, but kept
SOP-001 §1 Purpose as `governs`. Read the section: its stated purpose is
"how a mid-cycle change to [the eligibility] screens is actioned", and
fast-entry/trading-currency rules *are* index-inclusion eligibility. So
treating §1 Purpose as governing this change is a defensible reading, not a
clear gate error - the label wants the stricter "no SOP documents fast-entry
*specifically*" answer, and the eval note for this case explicitly allowed
"a weak/irrelevant match the memo should flag as uncertain" as acceptable.
This is the same species of defensible labeling disagreement already recorded
below for `funds_correct` and the FTSE All-Share superset, not a
false-confidence failure. A prompt refinement (a "specific coverage vs broad
umbrella" rule) was tried to push §1 Purpose to `uncertain`; it changed no
eval outcome and no true match, so it was reverted rather than shipped as
unverified complexity tuned to one case in an 8-case set - the same
discipline the glossary reversion applied.

**Citation integrity held at 6/7, by design.** Correctly finding a gap
empties `affected_sops`, and a notice with no prior version has no diff
citations either - so `foreign_ownership_headroom_2024` would have dropped to
zero citations (a `citation_integrity` failure) the moment its false SOP
citation was correctly removed. To prevent the fix from regressing another
metric, an applicable memo now always anchors the provider document itself as
its grounding citation when it has nothing else (`_provider_fallback_citation`
in `nodes/memo_drafter.py`). Verified live: that case now reports the gap
*and* cites `notice:foreign_ownership_headroom_2024` as its source. The one
remaining `citation_integrity` miss is `nationality_update_2025`, unrelated to
the gate - see the noise note next.

**Run-to-run noise, again.** These two runs put `applicability_correct` at
7/8, not the 8/8 the headline table near the top of this report recorded on
an earlier run: `nationality_update_2025` flipped to `applies=false` in both
of these runs (wrong), which empties its memo and cascades into its
`funds_correct`, `sop_correct`, and `citation_integrity` all reading False.
That flip is upstream of the impact mapper - the gate never runs on a
document screened out as inapplicable - and is exactly the boundary-case
instability this report already warned about ("a single eval run should not
be treated as a precise score"). The gate's own contribution -
`foreign_ownership_headroom_2024` False → True with the flagship preserved -
was stable and reproducible across the targeted re-checks; the applicability
noise sits beside it, not within it.

**Multi-run stability (averaged, per this report's own guidance).** The
single-run 4/7 → 5/7 was confirmed by averaging **three fresh runs of the
current code** on the headline combo. Every metric came back *identical*
across all three — applicability 7/8, funds 4/7, sop_correct 5/7, deadline
8/8, citation_integrity 6/7, **range zero on each** — and per-case
`sop_correct` was the same in every run, including the gate's win on
`foreign_ownership_headroom_2024` (True in all three) and the flagship
preserved (True in all three). So *within* a code version the gate's
contribution is stable, not a lucky single run. The run-to-run wobble this
report flagged earlier shows up *between* versions/days rather than within
these three: this combo reads applicability 7/8 here versus the 8/8 recorded
on an earlier run, driven entirely by `nationality_update_2025`'s
applicability call flipping upstream of the impact mapper — not by the gate.

**The honest remaining caveat is sample size, not variance.** n=8 is small;
the next real step is a larger labeled set, not more repeats of these eight.
The gate's logic is independently pinned by unit tests
(`app/tests/test_impact_mapper.py`: governs / uncertain / unrelated /
gate-call-failure / missing-assessment) that don't touch a live API, so it is
verified separately from this small live score.

### Feedback log: surfacing corrections ahead of routine approvals

Small, scoped follow-up to the Phase 7 adaptive-behavior feature
(`app/src/index_copilot/tools/feedback_log.py`), not a change to what the
feature is (still: log decisions, surface past ones as LLM context, never
mutate a rule automatically — see that module's docstring and
`docs/design/brief.md`'s explicit "keep this simple, do not oversell it" instruction,
which this change does not cross).

**What changed.** `relevant_past_decisions` ranked candidates purely by
keyword overlap with the current document. At equal overlap, a rejected/
corrected past decision now sorts ahead of a routine approval — a
correction is the rarer, higher-signal case (it means the model's default
reasoning was wrong on a topically similar document before), so with
`limit=3` truncating results it shouldn't get crowded out by more numerous
ordinary approvals of the same topic. Relevance (keyword overlap) still
decides the ranking; this only breaks ties, and a low-overlap rejection
still cannot outrank a more topically relevant approval. Covered by a new
test in `app/tests/test_feedback_log.py`
(`test_rejected_decision_breaks_tie_over_approved_at_equal_overlap`).

Not exercised by `app/scripts/run_eval.py` — the eval harness doesn't drive the
`analyst_signoff` interrupt or populate a live feedback log, so this has no
eval-score before/after; it's verified by the unit test above.

### Applicability screen fix: stabilizing `nationality_update_2025`

The run-to-run noise section above flagged `nationality_update_2025`
flipping to `applies=false` as the single biggest correctness lever left
(also tracked in `docs/design/roadmap.md` Tier 2 #1). Root cause, found by reading
the case against `app/corpus/internal_ops/index_register.md`: the register
tells the screen "a notice scoped to ... FTSE Global Equity Index Series ...
is out of scope" (correctly, for register-non-tracked notices), but this
document's actual scope is a *cross-recognition* rule between FTSE UK Index
Series and FTSE Global Equity Index Series — it changes nationality
outcomes for the UK series (which Fenwick tracks) via a rule that also
names the Global series in the same sentence. The model was reading "Global
Equity Index Series is mentioned" as the out-of-scope trigger and missing
that the UK series side of the same rule is in scope.

**Fix.** Added one rule to `_BASE_SYSTEM` in
`app/src/index_copilot/prompts/applicability.py`: judge applicability per index
series named in the document, not per document as a whole — a cross-
recognition or comparison rule between a tracked and a non-tracked series
still applies wherever it changes an outcome for the tracked side, and a
document should not be marked out of scope merely because a non-tracked
series is mentioned alongside a tracked one. This affects both prompt
variants (`v1_direct`, `v2_reasoned`), since both share `_BASE_SYSTEM`.

**Before/after, headline combo (applicability=v1_direct, memo=v2_structured).**

| Metric | Before | After |
|---|---|---|
| Applicability correctness | 7/8 | **8/8** |
| Funds correctness | 5/7 | 5/7 |
| SOP match correctness | 5/7 | **6/7** |
| Deadline correctness | 8/8 | 8/8 |
| Citation integrity | 6/7 | **7/7** |

`nationality_update_2025` now passes `applicability_correct`,
`funds_correct`, `sop_correct`, `sop_locator_correct`, and
`citation_integrity` — going from failing four metrics to passing all five.
No other case changed. `fast_entry_trading_currency_2025` remained the one
documented labeling disagreement at this point (unchanged, untouched by
this fix, per the "don't overfit to n=8" guardrail) — later resolved by
re-labeling rather than re-prompting; see "Fast-entry re-labeling" below.

**Multi-run stability.** Confirmed across three fresh runs
(`eval_run_1784902971.json`, `eval_run_1784903545.json`,
`eval_run_1784904088.json`): applicability 8/8 and sop_correct 6/7 held
identically in all three on the headline combo, with zero range on every
metric across all four prompt combinations tested. This is a genuine,
reproducible fix, not a lucky single run.

### Fast-entry re-labeling (Tier 2 #4, 2026-07-24)

`docs/design/roadmap.md` left this as an explicit judgment call rather than a code
fix: the relevance gate consistently, across every run, kept SOP-001 §1
Purpose as `governs` on both `fast_entry_trading_currency_2025` and its
sibling `fast_entry_ground_rules_followup_2025`. Section 1's stated scope
is "how a mid-cycle change to [the eligibility] screens is actioned", and
fast-entry/trading-currency rules are index-inclusion eligibility rules —
read literally, that section does cover the change. The original labels on
both cases expected a gap (or a flagged-uncertain outcome), which meant a
*correct, literal reading of the SOP text* was being scored as a failure.
A prompt tweak to push the gate toward "uncertain" here was tried earlier
and reverted — it changed no outcome across the full case set, i.e. it
would have been complexity tuned to these two cases specifically.

**Decision: re-label, not re-prompt.** Both cases' `primary_sop_contains`
changed from `null` to `"SOP-001"` with `sop_locator_keyword: "purpose"`,
with each case's `note` field rewritten to record the old label and the
reasoning for the change (not silently overwritten — see `app/evals/test_set
/cases.json`). This is scored the same way every other case is; nothing in
`app/scripts/run_eval.py` changed to accommodate it.

**Before/after, headline combo, confirmed across 2 fresh runs (identical
both times):**

| Metric | Before | After |
|---|---|---|
| SOP match correctness | 6/8 | **8/8** |
| Applicability, funds, deadline, citation integrity | unchanged | unchanged |

The alternative — leaving both cases as documented, unresolved
disagreements rather than re-labeling — is preserved on the record above
("The honest residual") and in `docs/design/roadmap.md`'s Tier 2 #4 history, in
case a future reviewer prefers the stricter original label.

### Labeling caveats (documented per docs/design/brief.md's instruction not to hide compromises)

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
  `app/evals/test_set/README.md`). Scored only for topical relevance
  (`deadline_topic_keyword`), not an exact date match.

### A new adversarial case: a real notice that references what it doesn't restate

Added `fast_entry_ground_rules_followup_2025` (2026-07-24) to test
`2-problem-framing.md`'s "conflicting or superseding notices" edge
case against a real example, without building supersession-handling logic
(that stays out of scope, per that doc — this only tests current behavior
against a real instance of it). Source: the same already-logged
`ftse-uk-index-series-history-of-ground-rule-updates.pdf` changelog used
for `fast_entry_trading_currency_2025`, a different (August 2025) entry in
it: "Further to the notice published on 3 March 2025, FTSE Russell updated
the following Ground Rules: [document titles, no rule detail]." No new
document fetch or sourcing needed — same PDF, already in
`app/corpus/provider_docs/SOURCES.md`.

This is deliberately thin: it names documents that were updated but states
neither what changed in them nor a date of its own, so a system that leans
on inferred context rather than what it was actually shown has two ways to
fail — inventing the March notice's September 2025 deadline, or inheriting
its FTSE 100/250-only fund scope even though this entry, phrased as a
Ground-Rules-wide update, should span all three funds per the register's
own rule.

**Result, confirmed across 2 fresh runs (identical both times), headline
combo (as originally labeled, before the Tier 2 #4 re-label below):**

- `applicability_correct`: **True.**
- `funds_correct`: **True** — correctly returned all three funds, not a
  copy-paste of the related March case's two-fund scope. This is the
  positive finding: the model is reading this notice's own scope language,
  not pattern-matching on the shared "Fast Entry and Trading Currency"
  title.
- `deadline_correct`: **True** — returned no deadline, did not invent
  September 2025 from the referenced prior notice.
- `citation_integrity`: **True.**
- `sop_correct`: **False as originally labeled.** The gate matched SOP-001
  §1 Purpose ("how a mid-cycle change to [eligibility] screens is
  actioned") as `governs`, the same section and the same reasoning already
  documented as a defensible-but-thin match on
  `fast_entry_trading_currency_2025` — except here there is even less to
  ground it on (no rule detail at all, only a document list). This
  confirmed the SOP-001 §1 Purpose match pattern is reproducible across two
  independently-sourced real documents sharing a topic, not a one-off
  artifact of the first case's specific wording — which is exactly why
  "Fast-entry re-labeling" below treats both cases the same way rather than
  just the first one. **After that re-label, this case's `sop_correct` is
  True.**

Net: this case is real, honest evidence for the reliability story in both
directions — it shows the fund-scope and deadline-grounding behavior holds
up under a genuinely adversarial, referential real document, and it
independently reproduces the one known SOP-matching limitation rather than
inventing a new one.

### What this eval does not cover

- **A permissive label eventually accepts a wrong answer.** `deadline_correct`
  scored 9/9 on every run while the flagship interaction reported a carve-out
  clause — "...will not be included within the calculation" — under the
  heading "Deadline (extracted, not estimated)". The flagship case sets
  `deadline_keyword: null` with `deadline_topic_keyword: "free float"`, which
  the scorer reads as *pass if nothing is returned, or if what is returned
  mentions free float*. The wrong sentence mentioned free float. Nothing in
  the metric was broken; it was measuring presence and topicality, not
  whether the sentence is a deadline at all. Root cause, fix and before/after
  are in `evidence/debugged-failure-deadline-extraction.md`.

  This is the second defect of this shape, after the diff-coherence failure.
  Both were caught by reading the rendered output as the operations analyst,
  and neither moved any number. **A structural check is not a correctness
  check**, and the honest conclusion is that this eval set measures whether
  the pipeline produces well-formed answers, not whether a practitioner would
  accept them. The coherence metric proposed below is worth more than another
  labeled case.
- Only one embedding model and one small (20-chunk) internal corpus were
  tested — retrieval-quality conclusions above are specific to this scale
  and would need re-validation on a larger corpus.
- Corrupted/malformed document fetch has unit-test coverage
  (`app/tests/test_webapp.py`) but is not in this labeled eval set — it isn't
  something `applicability`/`funds`/`sop`/`deadline`/`citation_integrity`
  can meaningfully score (a failed fetch never reaches those nodes).
- True supersession/correction handling (detecting that a new notice
  amends a specific prior one and updating an existing memo rather than
  drafting an unrelated new one) remains explicitly out of scope for the
  capstone build, per `2-problem-framing.md` — the case above tests
  current behavior against a real instance of a superseding-adjacent
  notice, it does not add supersession-awareness to the pipeline.
- Out-of-order document version submission (watcher's diff step assumes
  chronological input) is not covered by a labeled case — noted here,
  per `2-problem-framing.md`'s own instruction, as left unhandled rather than silently
  ignored.
- Sample size (n=9) is small by design (real, hand-verified documents take
  time to source and label) — the qualitative findings above are treated
  as directional, not statistically definitive.
