# Demo Script

> Built entirely on publicly available documents. Not affiliated with,
> endorsed by, or built using non-public information from FTSE Russell,
> LSEG, or any index provider.

Required capstone deliverable: 3-5 **forced** interactions, plus evidence
(logs/screenshots). *Forced* means each interaction is a predetermined
scenario chosen to drive the agent down a specific path — a decline, an
escalation, a coverage gap — rather than free-form use, because those
behaviours do not surface on their own. That is what the five below are.

What follows are **real, run-it-yourself transcripts** from the actual
pipeline against real documents (see `app/corpus/provider_docs/SOURCES.md`), not
scripted or fabricated output — every command below can be re-run verbatim
and will reproduce (modulo LLM non-determinism in prose wording) the same
applicability call, the same citations, and the same sign-off gate. This
matches the project's own "real, verifiable, no faked numbers" standard.

**The evidence is already captured**, under `evidence/`:

- `evidence/logs/interaction-{1..5}-*.log` — the full terminal output of each
  run below, produced by the commands as written. The transcripts quoted in
  this document are excerpts of those logs, wrapped for width.
- `evidence/screens/interaction-{1,2,3,5}-*.html` — self-contained snapshots
  of the rendered memo view, openable in any browser and printable to PDF.
  Each carries a header block recording the exact inputs, the capture time,
  and what the interaction is meant to show.
- `evidence/screens/interaction-{1,2,3,5}-*.png` — the same four snapshots as
  full-page images, for reading at a glance without opening a browser.
- `evidence/screens/{pipeline-overview,change-ledger,retrieval,run-history}.*` —
  four further pages of the running app, captured 2026-08-02: the four-node
  pipeline paused at sign-off, the interpreted change ledger, raw semantic
  retrieval with distances, and the run history that is the audit trail. These
  are embedded in the documents that make claims about them.
- `evidence/debugged-failure-deadline-extraction.md` — the root-cause and
  before/after write-up for the deadline defect found while capturing this.

Interactions 3 and 5 are best seen in the web UI: 5 because the memo view
renders the relevance gate's per-candidate reasoning directly, and 3 because
it is the only interaction that exercises the **reject** path — the snapshot
carries the Rejected stamp that no log can show.

**All evidence here was recaptured on 2026-08-02 against the submitted code.**
The previous capture (2026-07-27/28) predated three fixes this project now
reports as its main improvements — readable citation labels, the memo's
"What to do" part, and real HTML ingestion — so every log showed
`[SOP-001 | 2.1 Free float]` instead of
`[Constituent Eligibility Screening (SOP-001) | 2.1 Free float]`, none showed
"What to do", and Interaction 4 ran against a hand-cleaned `.txt` copy rather
than the real `.html`. Recapturing found two further real defects in deadline
extraction, both fixed and documented in `5-evaluation-report.md`.

Re-running any of these needs a live `OPENAI_API_KEY`. Prose wording varies
between runs (the LLM is non-deterministic); the applicability call, the
citations, the extracted deadline and the sign-off gate do not.

Setup, from the repository root: `pip install -e app`, then
`cp app/.env.example app/.env` and fill in `OPENAI_API_KEY` (+ `OPENAI_BASE_URL`
if applicable). Model: `gpt-4o-mini`.

---

## Interaction 1 — the flagship methodology change, analyst approves

The real, two-version free-float alignment change (see
`app/corpus/provider_docs/SOURCES.md`). Demonstrates: deterministic diffing
finding the actual rule-text change across three sections of a 36-page
document, correct applicability across all three tracked funds, real RAG
retrieval of the matching SOP section, and a human sign-off gate that
nothing bypasses.

```
index-copilot \
  --document app/corpus/provider_docs/ftse-uk-index-series-ground-rules-v17.1-2026-04.pdf \
  --prior-document app/corpus/provider_docs/ftse-uk-index-series-ground-rules-v15.2-2021-12.pdf
```

```
--- DRAFT MEMO (not yet actionable) ---
What changed: The minimum free float requirement for UK-incorporated companies has
    changed from 10% to 10% (no change), and for non-UK incorporated companies from
    25% to 10%. The minimum voting rights have changed from 20 votes to 10 votes.
    The minimum investability weightings have changed from 5% to 16%.
What to do: 1. Confirm the effective date of the changes. 2. Re-run the free-float
    check against the new threshold for any constituent currently near the boundary
    (within 3 percentage points). 3. Update the SOP section with the new threshold
    and the ground rules version/date that introduced it. 4. Flag any constituent
    that newly fails or newly qualifies to the Head of Index Operations before the
    next quarterly review's basket is finalized.
What's affected: The changes apply to all three funds: Fenwick FTSE 100 UCITS ETF,
    Fenwick FTSE 250 UCITS ETF, and Fenwick FTSE All-Share UCITS ETF.

Deadline: no change-specific date stated in this document.

Considered and not cited (relevance gate):
  - [Index Register — Fenwick Street Fund Management (fictional) | Notes for the
    applicability screen] unrelated - This section discusses the applicability of
    ground rules changes to the funds but does not cover specific procedural changes
    regarding free float requirements.
  - [Quarterly Index Review Processing (SOP-002) | intro] unrelated - This section
    pertains to the processing of quarterly index reviews and does not address the
    specific changes to free float requirements.

Citations:
  - [app/corpus/provider_docs/ftse-uk-index-series-ground-rules-v17.1-2026-04.pdf | changed
    text in 6.4 Investability weightings] … UK Index Series, a security must have a
    minimum free float of [was: 10% if the issuing company is UK incorporated and a
    minimum free float of 25% if it is non-UK incorporated.] [now: 10%.]
  - [app/corpus/provider_docs/ftse-uk-index-series-ground-rules-v17.1-2026-04.pdf | changed
    text in 6.3 Minimum voting rights] It also has 25m unlisted [was: Specified
    Weighted Voting Rights Shares each conferring one vote (except in specific
    circumstances where each share confers 20 votes).] [now: specified weighted voting
    rights shares each conferring 10 votes in shareholder votes for items that the
    enhanced voting power applies.]
  - [app/corpus/provider_docs/ftse-uk-index-series-ground-rules-v17.1-2026-04.pdf | changed
    text in 6.4 Investability weightings] [was: However, a new company may be initially
    included in the FTSE UK Index Series with a free float below the above parameters
    (provided it is above 5%*) where the free float is expected to meet the minimum
    requirements within 12 months of the company’s first day of trading (refer to Rules
    5.1.2 and 5.1.3).] [now: For the purposes of index eligibility, the minimum
    criteria are deemed to have been met as the free float rises to 16% on expiry of
    the lock-ins (within 12 months from first day of trading).]
  - [Constituent Eligibility Screening (SOP-001) | 2.1 Free float] Index Operations
    confirms each constituent's calculated
    free float meets the minimum required by the current FTSE UK Index Series Ground
    Rules, Section 6.4.A, before the constituent is added to any Fenwick Street fund's
    tracking basket.
----------------------------------------
Approve this memo as actionable? [approved/rejected]: approved

Final state: analyst_decision = approved
```

**Two defects are visible in that memo, quoted here rather than cleaned up.**
Both are known, documented and open:

- *"changed from 10% to 10% (no change)"* — UK-incorporated free float did not
  move; only the non-UK figure did (25% → 10%). The diff layer has this right
  — its citation reads `[was: 10% if the issuing company is UK incorporated
  and a minimum free float of 25% if it is non-UK incorporated.] [now: 10%.]`
  — so this is the **prose layer garbling correct input**, not a diff error.
  `5-evaluation-report.md` §7 item 3 is the fix: extend grounding from
  citations to narrative, which no current metric covers.
- *"minimum investability weightings have changed from 5% to 16%"* — those
  figures come from the document's **worked example** about lock-in expiry,
  not from a rule. Graded as a material change and then narrated as one.
  `docs/design/analyst-review.md` P1-2 and `5-evaluation-report.md` §7 item 6.

They are left in because the demo is meant to show what the tool actually
does on a real 4.3-year diff, and because a reader who spots them and finds
them undocumented would be right not to trust the rest.

![Draft impact memo: what changed, what to do, what's affected, sign-off pending.](evidence/screens/figures/memo-card.png)

*Rendered memo view. Full page, including the change ledger and the verbatim
evidence list: `evidence/screens/interaction-1-flagship-memo.html` (`.png`).*

---

## Interaction 2 — out-of-scope document, correctly declined

A real FTSE China A50 Index update. Fenwick Street tracks no non-UK FTSE
Russell index. Demonstrates the Scenario 1 "decline out-of-scope requests"
requirement concretely: the applicability screen reads the document and
the register, and correctly says no — no wasted analyst time on a memo for
an index the firm doesn't hold.

```
index-copilot --document app/corpus/provider_docs/ftse-china-a50-ground-rule-update-2019-02-22.pdf
```

```
--- DRAFT MEMO (not yet actionable) ---
Document reviewed: does not apply to any tracked index. No action needed.
----------------------------------------
Approve this memo as actionable? [approved/rejected]: approved

Final state: analyst_decision = approved
```

![Memo reads: does not apply to any tracked index. No action needed.](evidence/screens/interaction-2-out-of-scope.png)

*The refusal as the analyst sees it — the applicability screen says "Does not
apply · high", and the impact mapper and memo drafter never ran.*

---

## Interaction 3 — a thin-but-defensible SOP match, honestly hedged, analyst rejects

A real FTSE Russell changelog entry (fast-entry thresholds and trading
currency, March 2025) that applies to tracked funds. The relevance gate
cites SOP-001 §1 Purpose — its stated scope, "how a mid-cycle change to
[the eligibility] screens is actioned," does literally cover a fast-entry
eligibility change (see `5-evaluation-report.md`'s "Fast-entry
re-labeling" for why this is now scored as a correct match, not a gap).
But it's a thin match: no SOP as authored documents fast-entry mechanics
specifically. Run with `--memo-prompt-variant v3_skeptical` — the variant
`4-prompt-comparison.md`'s eval found is the only one that reliably
flags this kind of technically-present-but-thin coverage rather than
writing over it as settled. The analyst reads that hedge and rejects the
memo, exactly the human-judgment escalation path this project exists for
— citation *presence* isn't citation *sufficiency*, and the human is the
one who decides that, not the pipeline.

```
index-copilot --document app/corpus/demo_inputs/fast_entry_notice.txt --memo-prompt-variant v3_skeptical
```

```
--- DRAFT MEMO (not yet actionable) ---
The changes to the FTSE UK Index Series apply to all funds in the Fenwick
Street Fund Management index register... However, the specific changes to
the FTSE UK Index Series are not detailed in the provided information,
and the applicability of the current SOP to these changes is not fully
clear. The deadline for implementation of the changes is noted as March
2025, effective from the September 2025 Index Review.
----------------------------------------
Approve this memo as actionable? [approved/rejected]: rejected

Final state: analyst_decision = rejected
```

![Draft memo stamped Rejected, with a coverage gap reported by the relevance gate.](evidence/screens/interaction-3-analyst-rejects.png)

*The only artifact showing the reject path: no log can render the Rejected stamp.
The gate judged all three retrieved candidates unrelated, each with its reason.*

---

## Interaction 4 — routine quarterly review, different SOP entirely

A real quarterly review result (constituent moves, March 2026 — see
`app/corpus/provider_docs/SOURCES.md`). Demonstrates that the pipeline
distinguishes a *methodology change* (Interaction 1, → SOP-001) from a
*routine review outcome* (this one, → SOP-002), and that deterministic
deadline extraction correctly pulls the real effective date rather than
letting the LLM estimate one.

**Run against the real `.html` press release, not a cleaned copy.** Until
2026-08-02 this interaction used `app/corpus/demo_inputs/quarterly_review_notice.txt`,
a hand-transcribed version. That copy was easier than the source in two ways
that mattered, and switching to the real file exposed both — see the note
below the transcript.

```
index-copilot --document app/corpus/provider_docs/quarterly-review-march-2026-press-release.html
```

```
--- DRAFT MEMO (not yet actionable) ---
What changed: Changes to the FTSE 100 Index and FTSE 250 Index have been
outlined, affecting all funds in the register...
What to do: As per the Quarterly Index Review Processing (SOP-002), the
changes must be implemented at the close of business on Friday, 20 March
2026, and will take effect from the start of trading on Monday, 23 March 2026.
What's affected: Fenwick FTSE 100 / 250 / All-Share UCITS ETF.

Deadline (extracted, not estimated): All changes from this review will be
implemented at the close of business on Friday, 20 March 2026 and take
effect from the start of trading on Monday, 23 March 2026.

Considered and not cited (relevance gate):
  - [Constituent Eligibility Screening (SOP-001) | 2.1 Free float] unrelated -
    focuses on free float eligibility criteria, which does not govern the
    specific changes to index constituents described here.

Citations:
  - [Quarterly Index Review Processing (SOP-002) | implementation date] All
    changes from this review will be implemented at the close of business on
    Friday, 20 March 2026 and take effect from the start of trading on
    Monday, 23 March 2026.
----------------------------------------
Approve this memo as actionable? [approved/rejected]: approved

Final state: analyst_decision = approved
```

**What the cleaned copy was hiding.** The transcription reads "…were
implemented … and *took* effect"; the real document reads "…will be
implemented … and *take* effect". Two defects followed, both found only by
running the real file, both now fixed with regression tests
(`app/tests/test_deadline_extraction.py`):

1. **The keyword list had no bare "take effect"** — only "will/shall take
   effect", "took effect", "takes effect". The real phrasing matched nothing,
   so the deadline came back absent while the transcription passed cleanly.
2. **HTML table cells carry no sentence punctuation**, so the constituent
   tables merged into the sentence that followed them and the extracted
   "deadline" was 531 characters of flattened table ending in the real date.
   Blank lines are now treated as block boundaries; single newlines (PDF line
   wraps) still collapse as before.

This is the same lesson as the earlier HTML-ingestion defect, one level in:
*the demo input was cleaner than reality, and the difference was hiding a
bug.* Here it was the **eval set's own transcription** doing the hiding,
which is why `deadline_correct` scored 9/9 throughout.

---

## Interaction 5 — the relevance gate: a confident-wrong retrieval turned into an honest gap

The labeled case `foreign_ownership_headroom_2024` (a real January 2024 FTSE
Russell changelog entry — see `app/evals/test_set/cases.json`, transcribed
verbatim). It genuinely applies to the tracked funds, but the change is about
*foreign-ownership headroom*, a screen none of the authored SOPs cover.
Retrieval still returns its nearest SOP sections (free float, intros) — and
before the relevance gate, one of those was cited as if it governed the
change. Now the gate reads each candidate and rejects it *with a reason*, so
the agent reports a coverage gap instead of a false-confident match.
Reproducible via `python app/scripts/run_eval.py` (this is one of the nine
scored cases); the per-candidate gate reasoning below is also rendered in the
web UI's memo view (the "Relevance gate" panel).

```
Applicability: APPLIES — Fenwick FTSE 100 / 250 / All-Share UCITS ETF
  (the change concerns the FTSE UK Index Series, which all three track)

Relevance gate — candidates retrieved but NOT counted as coverage:
  - Constituent Eligibility Screening (SOP-001) · 2.1 Free float   [unrelated]
      "free float requirements ... not directly related to the changes in
       foreign ownership restrictions and headroom adjustments"
  - Constituent Eligibility Screening (SOP-001) · intro            [unrelated]
      "an introduction ... does not cover any specific procedures related
       to ... foreign ownership restrictions or headroom requirements"
  - Quarterly Index Review Processing (SOP-002) · intro            [unrelated]
      "an introduction ... does not address the specific changes regarding
       foreign ownership restrictions and headroom adjustments"

--- DRAFT MEMO (not yet actionable) ---
What changed: New content regarding foreign ownership restrictions and
headroom requirements relevant to the FTSE UK Index Series. Why it matters
operationally: These changes affect the indices and, consequently, all funds
in the register. What's affected: The Fenwick FTSE 100 / 250 / All-Share
UCITS ETFs are impacted.

[coverage gap] No internal SOP was confirmed to govern this change.

Citations:
  - [notice:foreign_ownership_headroom_2024 | provider document]
    January 2024: Foreign Ownership Restrictions and Foreign Headroom
    Requirement. FTSE Russell updated the rules...
----------------------------------------
Approve this memo as actionable? [approved/rejected]: rejected

Final state: analyst_decision = rejected
```

Why this is the strongest single demonstration of the design: the agent is
*confidently uncertain*. It doesn't hide that it looked at SOP-001 — it shows
exactly what it considered and why it rejected it — and it grounds the memo
on the provider notice rather than inventing SOP coverage to look complete.
A wrong-but-confident citation is worse than an admitted "not found"; this is
that principle, working, and visible.

![Relevance gate: three candidates retrieved, each judged unrelated with a stated reason.](evidence/screens/interaction-5-relevance-gate.png)

*Retrieval still returns its nearest matches; the gate rules on each one and the
rejected ones stay visible with their reasons, rather than being dropped.*

---

## What these five interactions cover, together

| Requirement | Demonstrated in |
|---|---|
| Real methodology change, correctly diffed and cited | Interaction 1 |
| Human approval gate, nothing auto-actioned | All five |
| Declining out-of-scope input (Scenario 1 requirement) | Interaction 2 |
| Honest escalation on a real coverage gap (Scenario 1 requirement) | Interaction 5 |
| Honest escalation on a thin-but-present SOP match (Scenario 1 requirement) | Interaction 3 |
| Relevance gate: rejecting a near-but-non-governing SOP, with reasons | Interaction 5 |
| Deterministic (non-LLM) deadline extraction | Interactions 1 and 4 |
| Distinguishing methodology change vs. routine review | Interactions 1 vs. 4 |
