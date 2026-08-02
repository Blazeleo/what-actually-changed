# Debugged failure case: an unrelated clause reported as the extracted deadline

Capstone evidence for the "debugged failure case with root cause + fix +
before/after proof" requirement. All three outputs below are verbatim excerpts
from real CLI runs on 2026-07-26 against the flagship document pair
(`ftse-uk-index-series-ground-rules` v15.2 → v17.1). Recorded as excerpts
rather than as three saved log files because the first two runs were
overwritten in place before their significance was understood — the full log
of the final state is `evidence/logs/interaction-1-flagship-diff.log`.

## How it was found

Not by a test. `deadline_correct` scored **9/9 across every eval run**, before
and after this bug existed. The flagship case label reads:

```json
"deadline_keyword": null,
"deadline_topic_keyword": "free float"
```

which the scorer evaluates as *"pass if no deadline is returned, OR if the one
returned mentions free float"* (`app/scripts/run_eval.py:123`). The wrong sentence
mentioned free float. The metric was satisfied by an output no analyst could
defend.

It was found by reading the rendered memo as the operations analyst persona —
the same check that caught the earlier diff-coherence failure, and again the
only thing that caught it.

## Before — run 1 (17:34)

```
Deadline (extracted, not estimated): For the avoidance of doubt, free float
and shares in issue updates which are due to be implemented on the review
effective date will not be included within the calculation.
```

This is a carve-out clause stating what is *excluded from a calculation*. It
is not a deadline. It won because it matches the keyword `effective` and shares
most of its vocabulary with the free-float change being evaluated.

Two further defects visible in the same run:

```
- [SOP-001 | 2.1 Free float] Index Operations confirms each constituent's
  calculated free float meets
the minimum required by the current FTSE UK Index Series Ground Rules,
Section 6.4.A, **before** the constituent is added to any Fenwick Street
fund's tracking basket. As of the last SOP review (2025-11-03), the
in-force requirement was: **10% minimum free float for UK-incorporated
companies, 25% minimum free float for non-UK
```

— raw Markdown emphasis (`**before**`) shown to a reviewer, and a hard
`chunk.text[:400]` cut ending mid-sentence at "for non-UK", which reads as
though the SOP itself were truncated.

And the memo's headline sentence contradicted itself:

> "adjusting the minimum free float requirement for UK-incorporated companies
> **from 10% to 10%** and for non-UK incorporated companies from 25% to 10%"

Non-UK moved 25% → 10%; UK was already 10% and did not change. The diff layer
had this right — its citation reads
`[was: 10% if the issuing company is UK incorporated and a minimum free float of 25% if it is non-UK incorporated.] [now: 10%.]`
— so this was the memo prose layer garbling correct input, not a diff error.

## Intermediate — run 2 (17:44), after the first filter

Requiring a candidate to state a date removed the carve-out, and a different
unrelated sentence won:

```
Deadline (extracted, not estimated): Any changes to the trading venues will be
announced and reflected in the FTSE UK Index Series Ground Rules following the
March quarterly review and will become effective from the June annual review.
```

A *trading venues* clause, for a *free float* change. Measured overlap with the
change hint was exactly `{annual, ground, review, trading}` — four words of
methodology-document boilerplate, none of them the subject.

This run is the useful one: it shows the first fix was incomplete and why.

## Root cause

Three distinct causes, not one:

1. **Keyword presence was treated as sufficient.** `effective` appears in
   standing procedural clauses throughout a 36-page rules document. A deadline
   has to say *when*; these did not.
2. **Relevance was scored on undifferentiated vocabulary.** `STOPWORDS` in
   `tools/text_relevance.py` already removes the worst commonplaces
   (`index`, `ftse`, `series`) but cannot enumerate every one — `annual`,
   `ground`, `review`, `trading` all survived.
3. **The relevance check was skipped when only one candidate survived**
   (`len(candidates) == 1 or not context_hint`), returning an unrelated
   sentence as authoritative precisely when evidence was weakest — which
   contradicted the module docstring's own promise.

## Fix

`app/src/index_copilot/tools/deadline_extraction.py`:

- A candidate must state a date, a relative duration ("no later than 5 business
  days"), or an immediate-effect phrase.
- Exclusion wording ("for the avoidance of doubt", "shall not apply") is
  rejected even when it cites a date.
- Hint overlap counts only on words that are **rare in the document being
  read** (≤2% of its sentences), derived per-document rather than from a fixed
  list.
- The hint check now applies regardless of how many candidates survive.

A measured limitation is recorded in the code rather than papered over: on a
free-float-heavy rules document, `float` appears in **7.9%** of sentences and
`annual` in **5.5%**, so document frequency *cannot* rank subject above
boilerplate. It is therefore used only as a floor on what counts as evidence at
all, never to choose between candidates. The design degrades toward an admitted
"not found" rather than toward a confident wrong answer.

`app/src/index_copilot/nodes/impact_mapper.py` — `_display_quote()`: strips Markdown
emphasis, collapses whitespace, cuts at a sentence or word boundary.

`cli.py` and `MemoView.jsx`: a missing deadline is now *stated* rather than
rendered as an absent block. Scenario 1 requires explaining uncertainty instead
of guessing, and silence reads as "not checked" rather than "checked, none
there".

## After — run 3 (17:50)

```
Deadline: no change-specific date stated in this document.
```

```
- [SOP-001 | 2.1 Free float] Index Operations confirms each constituent's
  calculated free float meets the minimum required by the current FTSE UK Index
  Series Ground Rules, Section 6.4.A, before the constituent is added to any
  Fenwick Street fund's tracking basket.
```

Reporting no deadline is the **correct** answer here, not a degradation:
`2-problem-framing.md` records that the ground rules PDF never states a
change-specific effective date — that framing lives only in the separate
changelog document, which the pipeline does extract "June 2026" from
(eval case `free_float_market_consultation_notice`, still passing).

## Verification

- 93 unit tests pass, including six new regression tests named for the
  specific misreading each prevents.
- All nine eval cases' deadline outcomes re-verified deterministically, with no
  API spend, since extraction is pure text processing. The three cases that
  expect a date still return it; the six that expect none still return none.

## What this failure says about the evaluation

`deadline_correct` was 9/9 before and after. Both this and the earlier
diff-coherence failure were invisible to the metrics and caught only by reading
the output as the end user. The generalisable lesson is recorded in
`5-evaluation-report.md` under "What this eval does not cover": a label
permissive enough to accept several outputs will eventually accept a wrong one,
and a structural check ("is a deadline present, is it topically related") is not
a correctness check ("is this sentence a deadline").
