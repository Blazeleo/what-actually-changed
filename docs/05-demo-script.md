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
pipeline against real documents (see `corpus/provider_docs/SOURCES.md`), not
scripted or fabricated output — every command below can be re-run verbatim
and will reproduce (modulo LLM non-determinism in prose wording) the same
applicability call, the same citations, and the same sign-off gate. This
matches the project's own "real, verifiable, no faked numbers" standard.

To satisfy the evidence requirement, capture each interaction's terminal
output and a screenshot of the rendered memo as you run it; the source asks
for "logs/screenshots", not video. Interaction 5 is best captured in the web
UI, whose memo view renders the relevance gate's per-candidate reasoning
directly.

Setup: `pip install -e .`, `cp .env.example .env` and fill in
`OPENAI_API_KEY` (+ `OPENAI_BASE_URL` if applicable). Model: `gpt-4o-mini`.

---

## Interaction 1 — the flagship methodology change, analyst approves

The real, two-version free-float alignment change (see
`corpus/provider_docs/SOURCES.md`). Demonstrates: deterministic diffing
finding the actual rule-text change across three sections of a 36-page
document, correct applicability across all three tracked funds, real RAG
retrieval of the matching SOP section, and a human sign-off gate that
nothing bypasses.

```
index-copilot \
  --document corpus/provider_docs/ftse-uk-index-series-ground-rules-v17.1-2026-04.pdf \
  --prior-document corpus/provider_docs/ftse-uk-index-series-ground-rules-v15.2-2021-12.pdf
```

```
--- DRAFT MEMO (not yet actionable) ---
What changed: The FTSE UK Index Series Ground Rules have been updated to
modify the minimum free float requirements for inclusion in the index,
changing from 25% to 10% for non-UK incorporated companies and clarifying
other eligibility criteria. Why it matters operationally: These changes
directly impact the eligibility of securities for inclusion in the
Fenwick Street Fund Management index register, which could affect the
constituents of the funds tracking these indices. What's affected: The
Fenwick FTSE 100 UCITS ETF, Fenwick FTSE 250 UCITS ETF, and Fenwick FTSE
All-Share UCITS ETF are all affected as they track indices within the
FTSE UK Index Series.

Deadline (extracted, not estimated): For the avoidance of doubt, free
float and shares in issue updates which are due to be implemented on the
review effective date will not be included within the calculation.

Citations:
  - [...ground-rules-v17.1-2026-04.pdf | changed text in 6.4 Investability weightings]
    ...UK Index Series with a free float below [was: the above parameters]
    [now: 10%] (provided it is above 5%*) where the free...
  - [...ground-rules-v17.1-2026-04.pdf | removed text in 5.0 Nationality]
    ...the UK Takeover Code as far as practicable. [removed: The company
    must have a minimum free float of 25%5.] 5.1.4 In circumstances...
  - [SOP-001 | 2.1 Free float] Index Operations confirms each
    constituent's calculated free float meets the minimum required by the
    current FTSE UK Index Series Ground Rules, Section 6.4.A...
----------------------------------------
Approve this memo as actionable? [approved/rejected]: approved

Final state: analyst_decision = approved
```

---

## Interaction 2 — out-of-scope document, correctly declined

A real FTSE China A50 Index update. Fenwick Street tracks no non-UK FTSE
Russell index. Demonstrates the Scenario 1 "decline out-of-scope requests"
requirement concretely: the applicability screen reads the document and
the register, and correctly says no — no wasted analyst time on a memo for
an index the firm doesn't hold.

```
index-copilot --document corpus/provider_docs/ftse-china-a50-ground-rule-update-2019-02-22.pdf
```

```
--- DRAFT MEMO (not yet actionable) ---
Document reviewed: does not apply to any tracked index. No action needed.
----------------------------------------
Approve this memo as actionable? [approved/rejected]: approved

Final state: analyst_decision = approved
```

---

## Interaction 3 — a thin-but-defensible SOP match, honestly hedged, analyst rejects

A real FTSE Russell changelog entry (fast-entry thresholds and trading
currency, March 2025) that applies to tracked funds. The relevance gate
cites SOP-001 §1 Purpose — its stated scope, "how a mid-cycle change to
[the eligibility] screens is actioned," does literally cover a fast-entry
eligibility change (see `docs/03-evaluation-report.md`'s "Fast-entry
re-labeling" for why this is now scored as a correct match, not a gap).
But it's a thin match: no SOP as authored documents fast-entry mechanics
specifically. Run with `--memo-prompt-variant v3_skeptical` — the variant
`docs/02-prompt-engineering.md`'s eval found is the only one that reliably
flags this kind of technically-present-but-thin coverage rather than
writing over it as settled. The analyst reads that hedge and rejects the
memo, exactly the human-judgment escalation path this project exists for
— citation *presence* isn't citation *sufficiency*, and the human is the
one who decides that, not the pipeline.

```
index-copilot --document fast_entry_notice.txt --memo-prompt-variant v3_skeptical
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

---

## Interaction 4 — routine quarterly review, different SOP entirely

A real quarterly review result (constituent moves, March 2026 — see
`corpus/provider_docs/SOURCES.md`). Demonstrates that the pipeline
distinguishes a *methodology change* (Interaction 1, → SOP-001) from a
*routine review outcome* (this one, → SOP-002), and that deterministic
deadline extraction correctly pulls the real effective date rather than
letting the LLM estimate one.

```
index-copilot --document quarterly_review_notice.txt
```

```
--- DRAFT MEMO (not yet actionable) ---
What changed: The provider document introduces changes in the FTSE 100
and FTSE 250 indices, impacting the Fenwick FTSE 100 UCITS ETF and
potentially affecting the other two funds due to index reclassifications...

Deadline (extracted, not estimated): All changes from this review were
implemented at the close of business on Friday, 20 March 2026 and took
effect from the start of trading on Monday, 23 March 2026.

Citations:
  - [SOP-002 | 1. Purpose] Defines the operational steps Fenwick Street
    takes when FTSE Russell publishes quarterly review results...
----------------------------------------
Approve this memo as actionable? [approved/rejected]: approved

Final state: analyst_decision = approved
```

---

## Interaction 5 — the relevance gate: a confident-wrong retrieval turned into an honest gap

The labeled case `foreign_ownership_headroom_2024` (a real January 2024 FTSE
Russell changelog entry — see `evals/test_set/cases.json`, transcribed
verbatim). It genuinely applies to the tracked funds, but the change is about
*foreign-ownership headroom*, a screen none of the authored SOPs cover.
Retrieval still returns its nearest SOP sections (free float, intros) — and
before the relevance gate, one of those was cited as if it governed the
change. Now the gate reads each candidate and rejects it *with a reason*, so
the agent reports a coverage gap instead of a false-confident match.
Reproducible via `python scripts/run_eval.py` (this is one of the nine
scored cases); the per-candidate gate reasoning below is also rendered in the
web UI's memo view (the "Relevance gate" panel).

```
Applicability: APPLIES — Fenwick FTSE 100 / 250 / All-Share UCITS ETF
  (the change concerns the FTSE UK Index Series, which all three track)

Relevance gate — candidates retrieved but NOT counted as coverage:
  - SOP-001 · 2.1 Free float        [unrelated]
      "free float requirements ... not directly related to the changes in
       foreign ownership restrictions and headroom adjustments"
  - SOP-001 · intro                 [unrelated]
      "an introduction ... does not cover any specific procedures related
       to ... foreign ownership restrictions or headroom requirements"
  - SOP-002 · intro                 [unrelated]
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
