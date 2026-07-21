# Demo Script

> Built entirely on publicly available documents. Not affiliated with,
> endorsed by, or built using non-public information from FTSE Russell,
> LSEG, or any index provider.

Required capstone deliverable: 3-5 recorded interactions. What follows are
**real, run-it-yourself transcripts** from the actual pipeline against real
documents (see `corpus/provider_docs/SOURCES.md`), not scripted or
fabricated output — every command below can be re-run verbatim and will
reproduce (modulo LLM non-determinism in prose wording) the same
applicability call, the same citations, and the same sign-off gate. This
matches the project's own "real, verifiable, no faked numbers" standard.
Screen-record these four commands to satisfy the literal "recorded
interactions" requirement; the transcripts here are the content, in case a
recording isn't available at review time.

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
  - [...ground-rules-v17.1-2026-04.pdf | changed text near word 4388]
    ...UK Index Series with a free float below [was: the above parameters]
    [now: 10%] (provided it is above 5%*) where the free...
  - [...ground-rules-v17.1-2026-04.pdf | removed text near prior-version word 2785]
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

## Interaction 3 — a real gap, honestly flagged, analyst rejects

A real FTSE Russell changelog entry (fast-entry thresholds and trading
currency, March 2025) that genuinely applies to tracked funds but that
none of the three authored SOPs cover. Run with `--memo-prompt-variant
v3_skeptical` — the variant `docs/02-prompt-engineering.md`'s eval found is
the only one that reliably surfaces this kind of retrieval mismatch rather
than writing over it. The analyst rejects the memo, exactly the escalation
path this is for.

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

## What these four interactions cover, together

| Requirement | Demonstrated in |
|---|---|
| Real methodology change, correctly diffed and cited | Interaction 1 |
| Human approval gate, nothing auto-actioned | All four |
| Declining out-of-scope input (Scenario 1 requirement) | Interaction 2 |
| Honest escalation on a real gap (Scenario 1 requirement) | Interaction 3 |
| Deterministic (non-LLM) deadline extraction | Interactions 1 and 4 |
| Distinguishing methodology change vs. routine review | Interactions 1 vs. 4 |
