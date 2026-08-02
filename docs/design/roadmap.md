# Next Steps / Roadmap

Handoff doc for a fresh chat. Updated 2026-07-25 (second pass), after the
diff-coherence problem that was this file's top priority was addressed —
see "Diff interpretation layer" below for what changed and what it means
for the rest of the plan. Read this together with `docs/design/brief.md` (the original
project brief — scope, persona, guardrails, architecture) and
`5-evaluation-report.md` (eval state). The load-bearing guardrails in
`docs/design/brief.md` still hold and are not to be re-litigated: four nodes not more,
ops-not-trading, provider-agnostic framing, human sign-off, and "don't
overfit the pipeline to the 8-case eval set."

Capstone deadline: **2026-08-02**.

---

## Open defects as of 2026-08-02 (read this first)

Three real, verified, *unfixed* problems. Each is documented where it was
found; none is a mystery to re-diagnose.

1. **The memo drafter composes quotes instead of copying them.** On the
   `v1_concise` and `v3_skeptical` memo variants, the flagship produces a
   citation attributed to the ground rules PDF whose quote is the *watcher's
   own summary language* — "a stated figure changed: 10% / 25% → 10%" —
   text that appears in neither the current nor the prior document. Every
   structural guard passes it, including `_known_documents`, because the
   document is real and was genuinely shown. Caught by the new
   `citation_grounded` metric. **Not on the shipped default**
   (`v2_structured`, 8/8 grounded across three runs). Fix is a memo-prompt
   rule that a quote must be copied, never composed — needs an eval run
   beside it, per this project's own discipline. `5-evaluation-report.md` §3.4.
2. **The memo prose garbles correct diff input.** The flagship memo says
   free float "changed from 10% to 10% (no change)" for UK-incorporated
   companies while its own citation correctly shows the 25% → 10% non-UK
   move. Diff layer right, prose layer wrong, no metric covers the path.
   `5-evaluation-report.md` §7 item 3; visible verbatim in `3-demo-script.md` Interaction 1.
3. **Worked examples still graded as rule changes.** The same memo reports
   "minimum investability weightings have changed from 5% to 16%" — figures
   from the document's lock-in-expiry worked example, not from a rule.
   `docs/design/analyst-review.md` P1-2, `5-evaluation-report.md` §7 item 6.

**New since the last handoff:** `citation_grounded`
(`app/src/index_copilot/tools/citation_grounding.py`, wired into
`app/scripts/run_eval.py`, backfillable over old runs with
`app/scripts/score_grounding.py` at zero API cost). It checks that a citation's
quote actually appears in the document it names — `citation_integrity` only
checked the fields were non-empty, and passed `locator: "N/A"` and
`locator: "none found"`.

---

## Diff interpretation layer (2026-07-25) — done, read before touching `watcher.py`

The finding this file previously led with: the frontend redesign had been
polishing the *presentation* of diff output whose *content* was incoherent,
caught only by a direct professional review ("as a policy head, could you
actually make sense of this?"). The answer was no. Root cause was that
`watcher.py` built citations straight from word-level `difflib` opcodes,
which have no concept of a sentence, no move detection, and no way to tell
rule text from a page footnote.

`watcher.py` is now two explicit layers: find the differing words
(unchanged, still deterministic), then interpret them. Read its module
docstring first — it explains each decision against the failure it fixes.
What changed, and the failure each addresses:

- **Statement-level alignment.** The diff aligns whole sentences/bullets
  and redlines *inside* each one, instead of reporting raw word spans.
  Kills the mid-clause truncation ("...However, a" → "10%. Please note: A")
  and the "one edit reported as several disconnected fragments" problem.
  Statements inside a replaced region are paired by similarity, which is
  also what makes a rewritten rule read as a rewrite rather than as an
  unrelated deletion plus an unrelated insertion.
- **Page furniture by repetition, not by regex.** The old literal FTSE
  patterns silently missed v15.2's differently-worded footer, so 36 pages
  of "FTSE Russell An LSEG Business | ... 12 of 36" flowed into the diff
  quotes as if it were document content. Now any line template repeating
  once per page is furniture — which is the only version of this that can
  work on a provider nobody wrote a regex for.
- **Structural regions.** Footnotes (detected by position — the trailing
  marker-led run before a page footer), appendices, and front matter are
  tagged and graded administrative. This is what stops the "Midday
  indices" appendix footnote outranking an eligibility threshold. Appendix
  headings are now detected, so the back 18% of the document no longer
  inherits "12.1 Index methodology changes".
- **Severity.** Every change is graded material / clarifying /
  administrative by a stated, ordered rule set, and carries the reason the
  grade was assigned (`severity_reason`) so a reviewer can audit the
  grading rather than trust it. Ranking is by severity, replacing "any
  short diff containing a digit wins".
- **Themes.** Material changes touching the same stated percentage in
  different sections are grouped as one change with N locations. On the
  flagship pair this produces exactly one theme — "free float (10%)",
  spanning 6.4, 5 Nationality and 4.1 — which is the real verified
  methodology change from `SOURCES.md`.
- **Move detection.** A statement removed here and reappearing near-
  verbatim there is reported as a relocation (administrative), both halves
  kept.

**The named tension is resolved without needing the sign-off it was
waiting on.** The previous note flagged that an LLM change-description
layer would be a real enough shift from "diffing is deterministic, not
LLM-estimated" to need the user's explicit approval. That layer was
considered and **not built** — the coherence problem turned out to be
solvable with rule-based interpretation, and keeping every reviewer-facing
string verbatim from one of the two documents means the audit trail and the
readable view cannot drift apart. The option remains open; it is no longer
on the critical path.

Where it lives: `_document_map` / `_sentence_spans` / `_blocks` / `_pair` /
`_classify` / `_cluster` in `app/src/index_copilot/nodes/watcher.py`;
`DiffChange` / `DiffSegment` / `DiffResult.totals` in `graph/state.py`;
`ChangeLedger` in `app/frontend/src/components/MemoView.jsx`. 26 tests in
`app/tests/test_watcher.py`, each named for the specific misreading it
prevents.

### What is still open here

- ~~**Nothing validated it beyond the flagship pair and synthetic tests.**~~
  **Done 2026-07-26 — tested against S&P, two of four checks pass.**
  Furniture detection and theme/severity ranking generalized to an unseen
  provider; `_section_headings` did not, and equations leak through as
  material changes. Full result and the scoped claim it licenses are in
  `6-engineering-justification.md`, "Testing the provider-agnostic
  claim (and partly falsifying it)". **Deliberately left unfixed before
  2026-08-02** — the material-change path the memo rests on works, the
  labels are cosmetic, and a heading detector rewritten under deadline is
  how this layer got its last regression.

  To reproduce, the two S&P PDFs are gitignored (test inputs, not corpus —
  demo corpus stays FTSE-only). Both are Wayback captures of
  `https://www.spglobal.com/spdji/en/documents/methodologies/methodology-sp-us-indices.pdf`
  at timestamps `20240703192851` (65pp) and `20260324153638` (85pp);
  fetch with the `id_` suffix or Wayback returns toolbar HTML, and note
  that spglobal.com itself 403s on direct download. Then:

  ```python
  from index_copilot.tools.document_fetcher import fetch_document
  from index_copilot.nodes.watcher import watcher, _section_headings
  text = fetch_document("app/corpus/provider_docs/sp-us-indices-2026-03.pdf")
  d = watcher({"document_text": text,
               "prior_document_text": fetch_document("app/corpus/provider_docs/sp-us-indices-2024-07.pdf"),
               "document_path": "cur"})["diff_result"]
  print(d["totals"]); print(d["summary"])
  print(_section_headings(text)[:15])   # the failure is visible here
  ```

  No API key needed — the watcher is the deterministic half of the pipeline.
- **`citation_integrity` still doesn't measure this.** It checks
  structural non-emptiness and would have passed every failure above. If
  the eval set grows, a coherence check (does a citation quote reconstruct
  to text actually present in the source?) is the metric worth adding —
  `_quote` has a regression test for exactly that property now, but at the
  unit level, not across the eval set.
- **The memo drafter was deliberately left alone.** It receives the graded
  severity mix through `diff_result.summary` and the (now administrative-
  free) citations, which is enough for it to lead with material changes.
  Passing per-change severity into the prompt explicitly might help more,
  but that changes an LLM path that can't be re-evaluated without spending
  eval budget — worth doing in the same session as the next eval run,
  not on its own.

---

## What's actually solid from this session (2026-07-24/25) — keep, don't redo

Frontend visual redesign (separate from the content problem above — the
*styling* itself held up under critique):

- Full token/typography rework: ink-blue accent, warm paper background,
  Newsreader/IBM Plex Sans/IBM Plex Mono, replacing a generic purple-
  SaaS default. See `app/frontend/DESIGN_DIRECTION.md` for the original design
  brief this was built from.
- Radius/structure discipline (2px structural containers vs. 6px
  interactive controls), removed pastel status-tile fills (pipeline nodes,
  deadline callout) in favor of left-rule + text-color signaling.
- The sign-off stamp (`stamp-mark` in `App.css`, `NewRun.jsx`) — Pending →
  Approved/Rejected, letterpress styling, respects reduced-motion.
- Section-aware diff locators (`_section_headings`/`_section_at` in
  `watcher.py`) — correct and kept. Extended since: appendix headings are
  detected too, and a section is labelled the way the *current* version
  prints it, so "5.0 Nationality" and "5 Nationality" stop appearing as two
  sections in one summary.
- Grouped citations by document (not just adjacent duplicates — this was
  a real bug caught and fixed this session), a redline view
  (strikethrough/underline) instead of `[was:]/[now:]` bracket notation,
  stacked Before/After for long replacements. Still used for the citation
  list, which is now framed as the evidence trail beneath the interpreted
  view rather than as the primary reading surface.
- `ImpactFigures` strip in `MemoView.jsx`. Its "section(s) changed" figure
  counted footnotes and renumbering alongside thresholds and now reports
  sections carrying a *material* change instead. `ChangesAtAGlance` is
  gone, replaced by `ChangeLedger` — same "shape before detail" intent,
  but reading structured `diff.changes` rather than re-parsing citation
  strings in the browser.
- Missing-API-key handling: `GET /api/config` (`webapp/app.py`) +
  an app-wide banner in `App.jsx` when `OPENAI_API_KEY` isn't configured,
  naming which nodes degrade to stub/fallback behavior. Runtime errors
  (bad key, exhausted budget) were already surfaced via `memo.error` etc.
  before this session; this specifically covers the "nothing configured
  at all" case, which used to silently run in degraded mode with no
  visible warning.

## Not done — needs the user (cannot be automated)

- **Demo evidence capture.** *Corrected 2026-07-26 against the source PDF:
  the requirement is 3–5 **forced** interactions plus evidence
  (logs/screenshots) — not "recorded" interactions. Earlier passes of this
  file and of `docs/design/brief.md` said "recorded" and treated the absence of video
  as the project's top blocker. It is not; no video is required. See
  `docs/design/brief.md`'s deliverables section for the word-for-word source.*

  What is actually outstanding: run the five interactions in
  `3-demo-script.md` and capture each one's terminal output plus a
  screenshot of the rendered memo. The script is already built as forced
  scenarios (decline, thin match, coverage gap), so this is a capture
  session, not authoring work. It does need a live API key.

  One thing to fix first: Interaction 1's pasted transcript predates the
  interpretation layer — it shows a `5.0 Nationality` locator, which the
  current section labelling deliberately collapses to `5 Nationality`.
  Regenerate that block from a real run rather than hand-patching it.
  (A previous version of this file also claimed the script described an
  old "Changes at a glance" table; it does not — that note was stale.)

  Before capturing, read the Interaction 1 memo once yourself as the
  analyst — that is the check that caught the diff-coherence failure, and
  no test replaces it. The blocker there is cleared: it now leads with the
  free-float theme across three sections rather than a footnote about
  midday indices.

- ~~**PII-safe logging is unaddressed.**~~ **Done 2026-08-02.** Covered in
  `6-engineering-justification.md` (metadata-only logs, two named
  exceptions, no PII in scope because the system reads public provider
  documents and internal SOPs) and summarized in `5-evaluation-report.md` §4 alongside the
  refusal and escalation evidence, so the whole rubric row reads together.

- ~~**Eval runs are gitignored.**~~ **Done 2026-08-02.** `.gitignore` now
  carries named exceptions for the runs `5-evaluation-report.md` cites, including the three
  2026-08-02 runs behind the headline and consistency tables.

## Housekeeping

- ~~**Nothing from this session is committed.**~~ **Resolved 2026-08-02.**
  Everything is committed and the working tree is clean. The 2026-08-02
  session added the `citation_grounded` metric, two deadline-extraction
  fixes, recaptured demo evidence, the restructure into `app/` + one
  document per requirement, and the submission package itself.
- A new `OPENAI_API_KEY` was added to `.env` mid-session after the
  previous key hit its Vocareum budget cap (`Exceeded budget 0.5 >
  0.5001728`). The backend was restarted and picked it up successfully.
  If a fresh session's first live run fails with a similar budget/auth
  error, that's an account-level issue, not a code bug — check the key
  before debugging the pipeline.
- `app/frontend/DESIGN_DIRECTION.md` is the original design brief the visual
  rework was built from — still an accurate reference for the intended
  aesthetic direction (registrar's-ledger, not SaaS-dashboard) if further
  visual work happens.

## Tier 2 — eval/correctness history (all done, kept for record)

Eval state as of 2026-07-24 (before the diff-content finding above, which
isn't captured by these metrics — see `5-evaluation-report.md`'s
"What this eval does not cover"):

| Metric | Score |
|---|---|
| applicability_correct | 9/9 |
| funds_correct | 6/8 |
| sop_correct | 8/8 |
| deadline_correct | 9/9 |
| citation_integrity | 8/8 |
| citation_grounded | 8/8 |

Reconfirmed 2026-08-02 across three fresh runs of the submitted code, with
zero range on every metric on the headline combination. `citation_grounded`
is new (see below).

Full history of what was fixed to get here (applicability-prompt fix,
deadline-phrasing hardening, feedback-log tie-break, malformed-document
fetch handling, human-readable diff locators, an adversarial eval case,
and the fast-entry re-labeling decision) is preserved in
`5-evaluation-report.md` — each has its own before/after and
multi-run confirmation there. Not repeated here to keep this doc focused
on what's actually next.

One still-open, non-urgent item: `funds_correct` (6/8) — a defensible
disagreement on whether the FTSE All-Share fund is in scope for a notice
that only discusses FTSE 100/250 constituent moves. Documented in
`5-evaluation-report.md`'s "Labeling caveats" as a discrepancy, never put to an explicit
leave-vs-relabel choice the way the `sop_correct` gap was. Your call if
you want to make that decision too.

## Tier 3 — portfolio / interview (after 2026-08-02)

1. **Demonstrate provider-agnosticism, don't just claim it.** Run one
   public MSCI or S&P notice end-to-end. Right now only FTSE is
   demonstrated. Demo corpus stays FTSE-only for the capstone; this is
   post-submission polish.
2. **Deepen the "is it an agent?" story.** The graph is a fixed linear DAG
   — no conditional edges, no model-driven control flow except the
   relevance gate. A retrieve → judge → refine-query loop, or a
   reflection step, would answer the fair "pipeline, not agent" critique.
   Do NOT add graph complexity before the capstone deadline.
3. **Surface `screened_out` in History detail + the Retrieval tab.**

## Quick reference

```
# tests (no API key needed)
.venv/bin/python -m pytest app/tests/

# eval (needs OPENAI_API_KEY in .env; ~3 min/run, average ≥3 runs)
.venv/bin/python app/scripts/run_eval.py     # writes app/evals/results/eval_run_<ts>.json

# app (two terminals)
.venv/bin/python -m uvicorn index_copilot.webapp.app:app --port 8000
cd frontend && npm run dev                # http://localhost:5173

# CLI
index-copilot --document <pdf> [--prior-document <pdf>]
```

## Guardrails to respect (from docs/design/brief.md — do not undo)

- Four nodes, not five. Evaluation quality > pipeline complexity.
- Ops-flavored, never trading-flavored. No positioning / rebalance / flow talk.
- The agent drafts; a human signs off. Never remove the interrupt.
- Every claim cites a real source; the code-level citation check in
  `memo_drafter.py` (`_validate_citations`) stays.
- Diffing is deterministic, not LLM-estimated — see "Critical finding"
  above for why this is now a live tension worth a real decision, not a
  reason to avoid the topic.
- Don't overfit to the eval set — a larger labeled set is the honest next
  step, not magic constants or hand-picked fixes tuned to a handful of
  cases.
