# Analyst Review — index-copilot

*A fresh-eyes review, written from the chair of the index-operations analyst this tool is
built for. Reviewed 2026-08-01 against the `what-actually-changed` branch. Grounded in two
live end-to-end runs on the real corpus (see "How I checked" at the end), not on the
committed snapshots.*

---

## Update — fixes applied 2026-08-01 (verified: 97 tests pass + live pipeline + live web UI)

**Done and verified:**

- **P0-2 (memo says what to do):** `prompts/memo.py` now has a **"What to do"** part, and
  `impact_mapper.py` (`_QUOTE_CHARS`/`_CANDIDATE_CHARS` → 1200) passes the governing SOP's full
  numbered procedure to the drafter. The flagship memo went from *"these changes impact how
  constituents are evaluated"* to one listing SOP-001 §2.1's four concrete steps. Verified in
  the web UI (renders as its own "What to do" section).
- **P0-3 (readable names):** `tools/vector_store.py` labels documents title-first —
  **"Constituent Eligibility Screening (SOP-001)"** — code kept so the eval still matches
  `"SOP-001"`. Verified grouped under "Internal SOPs" in the web UI.
- **P1-4 (HTML ingestion):** `tools/document_fetcher.py` strips HTML to readable text
  (82,869 → 7,673 chars), so the real `.html` corpus works and the quarterly review now scopes
  correctly to FTSE 100/250.
- **P0-1 (partial) / P1-3 (partial) — simpler categories:** the web memo view's change ledger
  now leads with **two buckets** ("substantive" vs "editorial / housekeeping") instead of the
  material/clarifying/administrative split; the finer grades stay in the data/audit trail.
  Fixed two frontend bugs the rename/new-part introduced (`isInternal`, `SUMMARY_PARTS`).
- **P2 (partial):** `tools/feedback_log.py` now stores a whitespace-collapsed excerpt instead
  of raw PDF `\n \n` noise (length preserved so recall matching is unaffected).

**Still open (larger / need a decision from you):**
- **P0-1 full** — an LLM step that *narrates* what changed for the ledger (the memo already
  does this well now; the deterministic ledger is simplified but still lists rows).
- **P0-4** — rebuild the flagship on a realistic input; needs a fabricated "prior version"
  (no real adjacent version exists), which is a call for you.
- **P1-1 / P1-2** — the `10%→10% (no change)` / `5%→16%` noise in "What changed" and the
  example-as-rule gradings; mostly a job for the P0-1 narration layer.
- **P2 (rest)** — compact the bloated eval-result JSON and prune/re-run the drifted committed
  runs (pruning tracked files is a git change I won't make unprompted).
- **Observability** — LangSmith wiring (yours to add; caveat documented below).

---

## Verdict

> **Status note, 2026-08-02.** The verdict below was written on 2026-08-01 and is
> kept verbatim as the record of what the review actually found. Three of its four
> specific complaints have since been fixed and verified against live runs. Read
> the "What has changed since" block underneath before treating any of it as a
> description of the current build.

**The architecture is right; the output is not yet something I'd put in front of my Head of
Index Operations.** The four-node design, the deterministic diff, the LLM relevance gate,
and the human sign-off are all sound and well-reasoned — I designed my own pipeline before
reading yours and landed in the same place. But when I run the flagship and *read the memo
as the analyst*, it tells me almost nothing I can act on: it restates that a change happened,
buries the one real change under 109 "material" ones, quotes SOP text in a way that drops the
actual procedure I'm supposed to follow, and refers to everything by internal codes
(`SOP-001 §2.1`) that mean nothing to me. The good news: the information I need is *already in
the system* — the SOP literally lists the four steps to take — it's just being thrown away
before it reaches me. Most of the fixes are small. The one bigger move — letting the LLM
describe what actually changed, on top of the deterministic evidence — is the thing that
turns this from a demo into a tool.

### What has changed since (verified 2026-08-02)

| The complaint above | Status now |
|---|---|
| "quotes SOP text in a way that drops the actual procedure" | **Fixed.** The memo has a "What to do" part carrying SOP-001 §2.1's four numbered steps. Visible in `evidence/logs/interaction-1-flagship-diff.log` and the rendered snapshot. |
| "refers to everything by internal codes (`SOP-001 §2.1`)" | **Fixed.** Citations read `Constituent Eligibility Screening (SOP-001)`. Zero old-format citations remain in any captured evidence. |
| "buries the one real change under 109 material ones" | **Partly fixed.** The memo leads with the free-float theme; the ledger still lists rows, and the headline counts still read high. |
| "it restates that a change happened… nothing I can act on" | **No longer accurate** as a description of the memo, given the two fixes above. |

**Still open, and worth reading the rest of this document for:** the LLM narration
layer (P0-1), the flagship's `10% → 10% (no change)` and `5% → 16%` prose defects
(P1-1 / P1-2), and observability (P0-4 was superseded — the demo now runs on the
real `.html` press release rather than a hand-cleaned copy). All are tracked in
`5-evaluation-report.md` §7 and `docs/design/roadmap.md`.

The review's central method — *read the output as the analyst, not as the
builder* — is the thing that has caught every real defect on this project since,
including two more on 2026-08-02. That part of the verdict stands.

---

## My pipeline vs. what exists

Before reading the code I wrote down what this should do:

> ingest a notice (or diff two versions) → **judge and describe what actually changed** →
> does it hit our indices? → which of our procedures does it touch (and honestly say "none"
> when none) → what's the deadline → draft a **cited, action-oriented** memo in **plain
> language** → human signs off → log it.

That is, node-for-node, what you built (`watcher → applicability_screen → impact_mapper →
memo_drafter → interrupt`, plus the relevance gate and feedback log). So this review is **not**
about re-architecting. Every finding below is in the **interpretation** and **presentation**
layers — the two places the analyst actually meets the tool.

---

## Findings

Priorities: **P0** = it isn't an analyst tool until these change · **P1** = trust/correctness
· **P2** = storage & housekeeping. `file:line` anchors are to the current branch.

### P0-1 · Let the LLM judge *what actually changed*, and collapse the categories

**What I see.** On the flagship (2021 v15.2 → 2026 v17.1) the tool reports **220 changes:
109 "material", 39 "clarifying", 72 "administrative", across 26 sections** — and shows me 16
of them. The one change that matters (free float: `10% / 25% → 10%`) is in there, correctly,
grouped as a theme — but I have to find it among a hundred others. Every row also carries a
fine-grained label: *threshold moved / requirement added / requirement removed / rewording /
relocation / apparatus* × *material / clarifying / administrative* × a `severity_reason`
sentence. That's a lot of taxonomy for "they reworded a line."

**Why it reads as noise.** The diff engine (`nodes/watcher.py`, `_classify` at
`watcher.py:764`, `_summary` at `watcher.py:1215`) is *correct* — but it's doing two jobs, and
it's only good at one. It is excellent at **finding** what differs (deterministic, verbatim,
auditable — keep this). It is the wrong tool for **interpreting** what differs: regex can't
tell a rule from a worked example, can't tell "this is the same change I already saw" beyond a
shared percentage, and can't say *in a sentence* what an analyst should take away. So it
over-produces and over-labels. Your own instinct — that the regex/logic is manufacturing the
nonsense — is correct.

**Fix (the signature move).** Keep the deterministic word-diff as the **evidence layer** (the
verbatim before/after pairs — the audit trail nothing is allowed to contradict). Add one
**LLM interpretation step** that reads those pairs and writes the analyst-facing account:
*"The free-float minimum was simplified from a split 10% (UK) / 25% (non-UK) to a flat 10% for
all companies; the minimum voting-rights threshold dropped from 20 to 10."* Grounded strictly
in the verbatim evidence, so nothing is invented and the citations stay exact. This is the
"LLM change-description layer" `docs/design/roadmap.md` deliberately deferred pending sign-off — you've
now given it. It resolves the `docs/design/brief.md` "diffing is deterministic" guardrail cleanly:
**evidence stays deterministic; interpretation becomes LLM.**
Collapse the visible taxonomy to something that reads like an analyst wrote it — **Substantive
change** vs **Editorial / housekeeping** (two buckets, maybe three) — and let the LLM's one-line
description carry the detail, grouped by section, instead of 109 rows.

### P0-2 · The memo must tell me what to DO — and the answer is already in the corpus

**What I see (live flagship memo, run 1):**
> *What changed:* The FTSE UK Index Series ground rules have been updated, notably altering
> free float requirements and voting rights for index eligibility.
> *Why it matters operationally:* These changes impact how index constituents are evaluated
> for inclusion in the Fenwick Street funds, specifically regarding free float and voting
> rights criteria.
> *What's affected:* [all three funds].

Nowhere does it say what I should do. And here's the frustrating part: **`SOP-001 §2.1`
already lists exactly what to do** (`app/corpus/internal_ops/sop_001_constituent_eligibility_screening.md:26-34`):

> *If FTSE Russell changes this threshold, Index Operations must: (1) confirm the effective
> date, (2) re-run the free-float check for any constituent within 3 percentage points of the
> boundary, (3) update this SOP with the new threshold and version, (4) flag any constituent
> that newly fails or newly qualifies to the Head of Index Operations before the next
> quarterly basket is finalized.*

That is the memo I want. The tool retrieves §2.1 and then throws the steps away.

**Why.** Two causes: (a) the memo prompts ask only for *What changed / Why it matters / What's
affected* (`prompts/memo.py:46-99`) — there is **no "Required actions" field**, and "Why it
matters" is structurally doomed to restate the change (it *is* the fluff); (b) the governing
section is quoted at only its opening sentence — `impact_mapper.py:81` caps the quote at
`_QUOTE_CHARS = 400` and the retrieved chunk shown to the drafter is §2.1's intro, so the
numbered steps never even reach the model.

**Fix (low-risk).** Add a **"What to do next"** part to the memo that lifts the SOP's own
numbered procedure, cited; replace the redundant "Why it matters" with it; make sure the
governing section's *actionable* text reaches the drafter (raise the quote window, or chunk so
the "must do" list stays attached to its section).

### P0-3 · Name documents like a human, not like a code

**What I see.** Citations read `SOP-001 · 2.1 Free float` and
`app/corpus/provider_docs/ftse-uk-index-series-ground-rules-v17.1-2026-04.pdf`. As the analyst I
don't think in "SOP-001"; I think in "the eligibility-screening procedure."

**Why.** `tools/vector_store.py:86` reads the heading `# SOP-001: Constituent Eligibility
Screening`, then does `heading_text.split(":")[0]` — which **keeps the code `SOP-001` and
discards the readable title** `Constituent Eligibility Screening`. The comment beside it even
says "prefer it as the document label (more readable than the raw filename)" — but it kept the
*less* readable half.

**Fix (one line, then propagate).** Use the title (`.split(":", 1)[1]`, or the whole heading),
so a citation reads **"Constituent Eligibility Screening — Free float"**. Do the same for
provider docs (filename → **"FTSE UK Index Series Ground Rules v17.1 (Apr 2026)"**).

### P0-4 · Build the demo on a real change the way it actually arrives — a notice, not a 4-year diff

**What I see.** The flagship diffs versions **4.3 years apart**. No analyst does that — I react
to a *notice* ("FTSE Russell would like to inform clients of the following update… effective
immediately"), or I diff **adjacent** versions. Diffing 2021 vs 2026 is what manufactures the
220-change wall; ~108 of those "material" changes are just five years of accumulated drift, not
the thing I'm being asked about.

**Grounding.** Real FTSE notices (I read the China A50 and 2026-Review-FAQ PDFs) are
self-contained: they state their own **scope**, their own **change**, and their own **effective
date** — one clean document. The real free-float change *is* dated in your own sources
(`app/corpus/provider_docs/SOURCES.md`: consultation Jan 2026 → confirmed Mar 2026 → **effective the
June 2026 quarterly review**) — which the ground-rules diff can't surface (deadline came back
`None` in run 1) but a notice/changelog *would*.

**Fix.** Rebuild the flagship around the real free-float change as a **notice/changelog-driven
scenario** (one change, real June-2026 date, all three funds, SOP-001 §2.1's steps), or a
**synthetic adjacent prior** (v17.0→v17.1) isolating just that delta (the brief permits a
fabricated prior if noted). Keep the 4-year diff only as an optional labelled *stress test*.
Drive it from the **real PDFs**, not the hand-authored `app/corpus/demo_inputs/*.txt` — which, as
P1-4 shows, were masking a real ingestion weakness.

### P1-1 · PDF-extraction artifacts leak into "verbatim" citations

Under *"Evidence — verbatim from the provider document"* I see `10%5` (a footnote marker `5`
fused onto `10%`), `co mpanies`, and garbled multi-bullet runs. I confirmed these live —
"5 Nationality" cites `…minimum free float of 10%5 5.1.3 If a company…`. Root cause:
`document_fetcher.py:21-23` uses raw `pypdf` `extract_text()` with no cleanup. A citation whose
whole job is to be checkable against the source can't contain text the source doesn't contain.
**Fix:** a light normalization pass (de-hyphenate split words, split fused footnote markers)
before diffing, and/or drop any citation whose quote can't be reconstructed from the source.

### P1-2 · Worked examples graded as rule changes

Two of the flagship's top "material" changes are illustrative examples, not rules:
`…the 7% holding is thereafter considered within the free float` and `It also has 25m unlisted
Specified Weighted Voting Rights Shares each conferring…`. These are the document's worked
examples; grading them "material requirement added/changed" inflates the count and misleads.
The LLM interpretation layer (P0-1) mostly dissolves this — but it's a defect today and a
must-pass check for the new layer.

### P1-3 · The headline numbers don't reconcile

The memo view shows **"26 sections materially changed"** (top strip), **"109 material"**
(ledger), and **"220 changes"** (summary) — three big numbers for one document. Each is a
different correct measure, but presented together they read as chaos. **Fix:** lead with the
one figure that scopes my work (sections carrying a substantive change, or number of distinct
changes), and demote the raw totals to a detail line.

### P1-4 · Real HTML ingestion is broken — and the demo's `.txt` files hid it (new, found live)

Feeding the **real** quarterly-review press release
(`app/corpus/provider_docs/quarterly-review-march-2026-press-release.html`) through the pipeline
(run 2), I got **82,869 characters of raw HTML** (`<!DOCTYPE HTML>…<meta content="width=devi…`)
handed straight to the LLM — `document_fetcher.py:38` decodes anything non-PDF as plain text
with no HTML stripping. The cascade:
- the memo went *more* vacuous — *"The document outlines changes to the FTSE UK Index Series
  affecting specific Fenwick ETFs… these changes require operational adjustments… as they are
  part of the index series"* — because the actual content (which constituents moved) is buried
  in markup;
- **the deadline was lost** (`None`), though this review had a real effective date (23 Mar 2026);
- the relevance gate admitted **two boilerplate `intro` sections** (SOP-001 intro, SOP-002
  intro) as "governing."

The demo used a hand-cleaned `app/corpus/demo_inputs/quarterly_review_notice.txt` instead, which is
why this never showed. **Fix:** give the fetcher real HTML→text extraction (readability/boilerplate
strip) so the corpus's own `.html` document works; and tighten the gate so a section's `intro`
can't count as coverage.

### Observability · No monitoring/tracing tool yet — Phase 8

You're right that this isn't done. What exists is **structured logging**: every LLM/embedding
call logs `node`/`variant`/`model`/`latency_ms`/success-or-failure (`llm/client.py:143`),
configured once at `cli.py:22`, failures raised as `LLMError` and never swallowed. That satisfies
Phase 8's *logging + latency + error* letter — but there is **no trace backend, run-tree view,
or dashboard**, so "tracing" in the observability sense is genuinely absent. LangSmith is a good,
not-yet-done addition. **One caveat:** `llm/client.py` deliberately uses the **raw OpenAI SDK,
not LangChain chat models**, so LangSmith's zero-config (LangChain-callback) tracing won't
capture the LLM calls automatically. The LangGraph graph itself will trace with
`LANGCHAIN_TRACING_V2=true` + `LANGCHAIN_API_KEY`; for per-call prompt/token/latency detail, wrap
the client with `langsmith.wrappers.wrap_openai()` or decorate `call_structured` with
`@traceable`. (Aside: `.codemeter/` is committed — that's the Claude-Code *coding-assistant* cost
meter, not app monitoring, and probably shouldn't be in the repo.)

### P2 · Storage / "right format"

- **Eval results are bloated and drifted.** 21 files at ~150 KB each (2,000–2,800 lines),
  every run re-dumping every case's full result. The 7 *tracked* ones all predate the current
  watcher — they still show the old `near word 4388` / `[was:][now:]` diff, so the committed
  "before/after proof" **no longer matches what the tool outputs**. Store a compact per-run
  summary (scores matrix + metadata + case ids); keep raw outputs out of git or compressed;
  re-run once on the current code so the tracked evidence matches; prune the near-duplicates
  down to the runs that back a documented before/after.
- **`data/feedback_log.jsonl` stores 800+ char raw PDF excerpts** with extraction noise
  (`\n \n`). Store a short normalized excerpt or a doc label + hash. (Also closes the
  outstanding "PII-safe logging" rubric row.)
- **Minor:** the internal docs are long and self-referential — impressive to a grader, but a
  lighter "pretentious" surface than the tool output itself.

---

## What the flagship memo should look like

Same inputs, same real data — this is the target the fixes above add up to:

> **What changed.** The free-float minimum for FTSE UK Index Series eligibility is now a flat
> **10%** for all companies, replacing the previous split of **10% (UK-incorporated) / 25%
> (non-UK)**. Separately, the minimum voting-rights threshold fell from **20 to 10**.
> *[Evidence: Ground Rules v17.1 §6.4 Investability weightings; §6.3 Minimum voting rights.]*
>
> **What to do (per Constituent Eligibility Screening — Free float):**
> 1. Confirm the effective date — this applies from the **June 2026 quarterly review**.
> 2. Re-run the free-float check for any constituent within 3pp of the boundary.
> 3. Update the SOP with the new 10% threshold and the v17.1 version reference.
> 4. Flag any constituent that newly fails or newly qualifies to the Head of Index Operations
>    before the June basket is finalized.
>
> **What's affected.** All three funds (Fenwick FTSE 100 / 250 / All-Share UCITS ETF).
> **Deadline.** Effective from the June 2026 quarterly review. **Sign-off required.**

Three sentences of substance, the actual procedure, a real date, plain names. That's the tool.

---

## What's genuinely good (keep it)

- Keeping the **diff deterministic** as the evidence layer — the right call; the fix builds on
  it, not against it.
- The **LLM relevance gate** with visible `screened_out` reasons — an honest, auditable answer
  to "closest-by-embedding isn't governing." (It over-admits `intro` sections on the HTML case;
  tighten, don't remove.)
- **Gap-vs-match honesty**, **deadline parsed not estimated**, and the eval report's own candour
  ("this eval measures well-formed answers, not whether a practitioner would accept them") — that
  self-awareness is exactly right; this review is that principle applied to the output.

---

## Suggested order of work (low-risk first)

1. **P0-3** (readable names — one line) and **P1-3** (lead with one number) — cheap, immediate.
2. **P0-2** (memo "What to do" + surface the SOP steps) — the biggest usefulness jump for the
   least code.
3. **P1-1 / P1-2 / P1-4** (clean PDF/HTML text; drop examples) — restores trust in the evidence.
4. **P0-4** (rebuild the flagship on the real dated change).
5. **P0-1** (LLM interpretation layer + simpler categories) — the signature change; do it with
   an eval run beside it.
6. **P2 / Observability** — storage cleanup and LangSmith when you wire it.

---

## How I checked (2 of the 3 runs you allowed; 1 held in reserve)

- **Deterministic watcher** on the flagship pair (no API key) → confirmed 220 / 109 / 39 / 72 /
  26 and the `10%5` fused-marker and worked-example defects firsthand.
- **Run 1 — live full pipeline** on the flagship → the generic memo, the dropped SOP steps, the
  code-style references, `deadline = None`, all quoted above verbatim.
- **Run 2 — live full pipeline** on the real quarterly-review `.html` → the raw-HTML ingestion
  failure, vacuous memo, lost deadline, and `intro`-section gate admissions (P1-4).

Everything above is from those runs and the current source, not the committed `evidence/`
snapshots.
