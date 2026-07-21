# Eval test set — methodology

8 labeled cases in `cases.json`, all sourced from real, public FTSE Russell
publications (exact URLs and fetch dates in
`corpus/provider_docs/SOURCES.md`). No fabricated documents. This satisfies
`BRIEF.md`'s data-sourcing goal directly — a real historical ground-rules
pair, several real notice-form changelog entries, a real quarterly review
result, and a real out-of-scope document for the negative case.

## Case mix, deliberately not all "easy positives"

- 1 diff-based case (the flagship free-float change, two real historical
  ground rules PDF versions)
- 4 notice-form positive cases mapping to SOP-001 (free float, nationality)
- 1 notice-form positive case mapping to SOP-002 (quarterly review
  processing)
- 2 honest-gap cases: real changes that are in-scope (apply to a tracked
  index) but that the authored internal SOPs genuinely do not cover. These
  exist specifically to test that the system reports a gap rather than
  forcing a false-confidence SOP match — see docs/01-problem-framing.md's
  edge case list, "no internal SOP matches an applicable change."
- 1 negative case: a real, dated FTSE China A50 Index update. Fenwick
  Street tracks no non-UK FTSE Russell index, so the correct answer is
  applies=false.

## Labeling method

Each `expected` block was hand-labeled by reading the source document
against `corpus/internal_ops/index_register.md` and the three SOPs, the
same way the persona in `docs/01-problem-framing.md` would. Where a field
genuinely isn't determinable from the source text (e.g. no explicit
effective-date language in a clarification notice), the label is `null`
and the scorer checks for *absence* of a fabricated answer, not presence
of a specific one — an admitted "not found" is scored as correct, not as
missing data.

## Known compromise

The flagship diff case (`free_float_alignment_diff`) does not carry an
exact `deadline_keyword` label, because the ground rules document itself
never states "effective June 2026" anywhere in its text (verified by
direct search — see the `note` field on that case and
`corpus/provider_docs/SOURCES.md`). That specific deadline framing exists
only in the separate change-history document, which is used instead for
the `free_float_market_consultation_notice` case's deadline label. Noting
this explicitly per `BRIEF.md`'s instruction to document evaluation
compromises rather than let them pass silently.
