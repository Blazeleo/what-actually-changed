# FTSE UK Index Series — methodology glossary

Real definitions, not an "expert persona." Every entry is paraphrased from
FTSE Russell's own public documents (see `corpus/provider_docs/SOURCES.md`
for exact URLs), not written from general training-data knowledge — the
same "publicly available documents only" standard the rest of this
project holds to.

This exists to give `applicability_screen` grounded definitions for
jargon that a provider document might use without explaining, on the
theory that some applicability misses in the Phase 9 eval
(`nationality_update_2025`, `foreign_ownership_headroom_2024`) were partly
the model guessing at unfamiliar terms rather than confidently recognizing
them as FTSE UK Index Series eligibility concepts. **Not assumed to help —
see the note at the bottom on how this was actually validated.**

## Free float

The proportion of a company's shares available to ordinary investors
(i.e. not locked up, closely held, or restricted). A security needs a
minimum free float to be eligible for the FTSE UK Index Series at all —
currently 10%, a threshold that used to be split by incorporation (10%
UK / 25% non-UK) before the 2026 alignment change this project's flagship
example is built around.
*Source: Ground Rules v17.1, rule 6.4.A.*

## Nationality (UK vs. non-UK)

FTSE assigns each company a single nationality that determines which
index family it's eligible for. UK incorporation with a sole UK listing
is normally sufficient; a non-UK-incorporated company can still qualify
if it acknowledges the UK Corporate Governance Code, pre-emption rights,
and UK Takeover Code principles, with the assignment otherwise based on
factors like tax domicile, headquarters location, and shareholder base.
*Source: Ground Rules v17.1, rules 5.1.2–5.1.4.*

## Minimum voting rights

Companies with a developed-market nationality need more than 5% of their
voting rights (across all equity securities, listed or not) in the hands
of unrestricted shareholders, or they're ineligible regardless of free
float. Checked quarterly for new constituents, annually (at the June
review) for existing ones.
*Source: Ground Rules v17.1, rule 6.3.1.*

## Fast entry

A mechanism letting a large new listing (e.g. a big IPO) join the FTSE
100 or FTSE 250 immediately, rather than waiting for the next scheduled
quarterly review — provided it clears both a full-market-cap rank
threshold (top ~225 on the FTSE UK Monitored List) and a minimum
investable market cap (currently £1bn). This is a distinct eligibility
path from the routine quarterly review process that SOP-002 in this
project's internal corpus describes.
*Source: Ground Rules v17.1, rules 8.4.1–8.4.4.*

## FTSE UK Monitored List

The provider's internal working list of eligible/near-eligible
securities and their free float/shares-in-issue data, used as the data
snapshot for every quarterly review decision (cut off end-of-day the
Tuesday before the first Friday of the review month). It's the dataset
reviews are actually run against — a notice referencing "the Monitored
List" is talking about routine review mechanics, not a separate product.
*Source: Ground Rules v17.1, Section 8 (Periodic review of constituents).*

## Foreign ownership restrictions & minimum foreign headroom

Where a government/regulator/company charter caps how many shares
foreign (non-UK, for this index series) investors can hold, that Foreign
Ownership Limit (FOL) can override the plain free-float calculation for
weighting purposes. "Foreign headroom" is defined precisely as
(FOL − foreign holdings) / FOL — how much room is left before the limit
binds. A new constituent needs ≥20% headroom to be added; an existing one
needs ≥10% to stay at full weight, or its investability weight is cut by
a flat 10 percentage points at the next quarterly review.
*Source: FTSE UK Index Series Foreign Ownership Restrictions and Minimum
Foreign Headroom Requirement, v2.0 (April 2026), sections B–C.*

## Industry Classification Benchmark (ICB)

The sector/industry taxonomy (industries → supersectors → sectors →
subsectors) FTSE uses to classify every constituent. Index series
migrated to the current ICB structure in March 2021.
*Source: Ground Rules v17.1, Section 11.*

## Review cadence

Quarterly reviews (constituent adds/deletes, weighting updates) happen
in March, June, September, and December. The June review also doubles as
the annual review for the FTSE All-Share, FTSE All-Small, and FTSE 350
Yield indices, and is when the minimum-voting-rights screen (above) gets
re-tested against existing constituents, not just new ones.
*Source: Ground Rules v17.1, Section 8.*

---

## Validation note

Per the same standard this whole project holds prompt changes to: this
glossary should not be assumed to help just because the reasoning behind
it sounds right. Before it's treated as a permanent part of the
applicability prompt, re-run `scripts/run_eval.py` with and without it
included and compare `applicability_correct` on the 8 labeled cases in
`evals/test_set/cases.json` — particularly `nationality_update_2025` and
`foreign_ownership_headroom_2024`, the two cases it's meant to help with.
If it doesn't move the score, it doesn't ship, no matter how reasonable
it looks on paper.
