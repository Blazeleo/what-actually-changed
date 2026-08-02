# Design Direction — index-copilot frontend

An execution template for re-skinning the React app away from generic
"AI-app" defaults toward a look grounded in this product's actual subject.
Written to be executed in a **separate pass** — nothing here is applied yet.

Follow it top to bottom. Every color and type decision downstream must
derive from the token system in §2; don't improvise new values at execution
time. Where a step says "keep," that's a deliberate choice, not an oversight.

---

## 0. The brief, pinned

**Subject:** a decision-support copilot for index-operations analysts. It
reads a provider methodology change, decides whether it touches the firm's
tracked funds, maps it to internal SOPs, drafts a cited impact memo — and
**stops for a human to sign off. Nothing it produces is actionable without
that signature.**

**Audience:** back-office index-operations analysts. Precise, skeptical,
audit-minded. They live in ground-rules PDFs (numbered §6.4.A sections),
fund registers (ledgers), effective dates, and citation locators.

**The page's single job:** make the analyst trust the draft enough to
either sign it or reject it — by showing its provenance, not by looking
slick.

**Aesthetic thesis:** a *registrar's control document*, not a SaaS
dashboard. The world here is printed methodology rules, ruled ledgers, and
a sign-off stamp. Lean into that vernacular.

---

## 1. Self-critique of the current design (what we're removing, and why)

| Current default | Why it reads AI-generated | Replace with |
|---|---|---|
| Purple accent `#7c3aed`/`#c084fc` | The #1 overused "AI SaaS" accent; unrelated to the subject | Prussian **ink-blue** accent (§2) — official-document ink |
| Everything `system-ui` | No typographic point of view | A real 3-role type system: serif masthead + technical sans + mono provenance (§2) |
| `text-transform: uppercase; letter-spacing: .05em` on ~10 labels | The "AI eyebrow" tell, applied indiscriminately | Mono small-label with a leading rule-tick, used only where it's genuinely a label (§4) |
| Filled accent circles numbering pipeline nodes | Reads as the 01/02/03 cliché | Keep the numbers (real sequence!) but render as **document section numbers** in mono, hung on a rule (§4) |
| Uniform 7–10px radius everywhere, soft pills | Generic soft-SaaS softness | Ruled hairlines + near-square corners for structure; reserve radius for interactive controls only (§3) |
| Generic border-spinner | Default loader | A subtler "scanning" indicator, or at minimum re-tuned (§4, optional) |

**One risk we're taking (justified):** spending the whole palette's boldness
on a single **sign-off stamp** — the human-signature moment — and keeping
everything else quiet. That moment *is* the product's thesis; it earns the
one memorable flourish. Everything around it stays disciplined.

---

## 2. Token system (the source of truth)

Replace the `:root` blocks in `frontend/src/index.css`. Named values below —
do not substitute ad-hoc colors elsewhere.

### Color — light (`:root`)

```
--paper:      #FBFAF7;   /* document off-white, faint warm — NOT the #F4F1EA cream cliché */
--paper-alt:  #F1EEE8;   /* ledger band / raised surface */
--ink:        #1A1D24;   /* headings, near-black cool */
--ink-soft:   #4A4E58;   /* body text */
--rule:       #D9D5CC;   /* hairline ledger rules & borders */
--code-bg:    #F0EDE6;

--accent:        #23486B;              /* prussian ink-blue — the one accent */
--accent-bg:     rgba(35,72,107,0.07);
--accent-border: rgba(35,72,107,0.30);

--stamp:      #7A2E2A;   /* oxblood — RESERVED for the sign-off stamp only (§5) */

--approve:    #2E6B4F;  --approve-bg: rgba(46,107,79,0.10);
--reject:     #A6322A;  --reject-bg:  rgba(166,50,42,0.10);
--flag:       #8A6A1F;  --flag-bg:    rgba(138,106,31,0.12);
```

### Color — dark (`@media (prefers-color-scheme: dark)`)

```
--paper:      #14161B;
--paper-alt:  #1B1E25;
--ink:        #EDECE6;
--ink-soft:   #B4B2AC;
--rule:       #31343D;
--code-bg:    #1E2027;

--accent:        #7FA8CE;              /* lifted ink-blue for dark */
--accent-bg:     rgba(127,168,206,0.12);
--accent-border: rgba(127,168,206,0.38);

--stamp:      #C06A61;   /* oxblood, lifted for dark */

--approve:    #5FB98A;  --approve-bg: rgba(95,185,138,0.13);
--reject:     #E0796F;  --reject-bg:  rgba(224,121,111,0.13);
--flag:       #D8AE52;  --flag-bg:    rgba(216,174,82,0.13);
```

> Note: the old var names `--bg`, `--bg-alt`, `--border`, `--text`,
> `--text-h`, `--green`, `--red`, `--amber` are referenced throughout
> `App.css`. Either (a) rename them there to the new names, or (b) keep the
> old names as the canonical ones and just change their *values* to the hex
> above. **(b) is lower-risk for a first pass** — map:
> `--bg→paper, --bg-alt→paper-alt, --border→rule, --text→ink-soft,
> --text-h→ink, --green→approve, --red→reject, --amber→flag`, and add
> `--stamp`. Do the rename in a second pass only if you want the names to
> read cleanly.

### Type — 3 roles

Add to `index.css` (self-host or Google Fonts `<link>` in `index.html`):

- **Masthead / headings — `Newsreader`** (editorial serif with real
  authority; reads like a document masthead, not an h1). Use at the app
  title, page `<h1>`, and `<h2>`. Weight 500–600, slight negative tracking.
- **Body / UI — `IBM Plex Sans`** (engineered, technical humanist — designed
  for exactly this technical-institutional register; deliberately *not*
  Inter/Geist, the sans defaults).
- **Provenance / data — `IBM Plex Mono`** (ISINs, SOP codes, locators,
  distances, section numbers). The app already uses mono for these — give it
  a real face and `font-variant-numeric: tabular-nums`.

```
--serif: "Newsreader", Georgia, "Times New Roman", serif;
--sans:  "IBM Plex Sans", system-ui, "Segoe UI", sans-serif;
--mono:  "IBM Plex Mono", ui-monospace, Consolas, monospace;
```

**No-web-font fallback** (if you'd rather not add a font dependency): masthead
`Georgia`-based serif stack, body keep `system-ui` but pair it with the mono
doing more visible work. You lose most of the personality — the web fonts are
strongly recommended; this is where the "not templated" mostly comes from.

### Layout & signature

- **Structure = ruled hairlines**, ledger-style, not floating rounded cards.
  Sections separate with 1px `--rule` lines; the register/pipeline read like
  a control sheet.
- **Signature element:** the sign-off panel rendered as a **stamp block** —
  see §5. This is the one thing the page is remembered by.

```
New Run — hero as control sheet (ASCII intent, not literal)

┌ index-copilot ────────────────────  New Run · Retrieval · Documents · History
│ Methodology change control — an agent drafts, an analyst signs.
├──────────────────────────────────────────────────────────────────
│  DOCUMENT                              PRIOR VERSION (diff)
│  › ftse-uk…v17.1-2026-04.pdf           › …v15.2-2021-12.pdf
│  ─────────────────────────            ─────────────────────
│  MEMO STANCE   › Default · Skeptical
│
│  [ Run control check → ]
└──────────────────────────────────────────────────────────────────
   01 ── Watcher      02 ── Applicability   03 ── Impact   04 ── Memo   ⎯ sign-off
```

---

## 3. Structural rules (apply across `App.css`)

1. **Radius discipline.** Set structural containers (`.run-form`,
   `.documents-preview`, `.graph-node`, `.signoff-panel`, `.retrieval-hit`)
   to `border-radius: 2px` (near-square, document-like). Keep `6–7px` **only**
   on directly-interactive controls: `<select>`, `<input>`, buttons. This one
   change does a lot of the de-SaaS-ing.
2. **Hairline rules over boxes.** Where a card is just grouping (not
   interactive), prefer a top/left `1px var(--rule)` rule + padding over a
   full 4-side border. The citation list's existing `border-left: 3px` motif
   is the right instinct — extend that language; don't fight it.
3. **Left-tick as the through-line.** The 3px left border already appears on
   citations, gate items, retrieval hits. Make it the *consistent* selection/
   grouping device app-wide (doc list active row, history hover row) so the UI
   reads as one system.

---

## 4. Micro-elements (the "minor elements" pass — where AI-tells hide)

Do all of these; individually tiny, collectively the difference.

- [ ] **Eyebrow labels.** Find every `text-transform: uppercase; letter-spacing`
  rule (§`.graph-node__status`, `.citation-group__title`, `.signoff-tag`,
  `.memo-deadline__tag`, `.gate-panel__title`, `.gate-verdict`,
  `.retrieval-group__title`, `.history-table th`, `h3`). Convert to a single
  reusable `.label` treatment: `--mono`, `font-size: 10.5px`, **not**
  uppercased, letter-spacing `0.02em` max, preceded by a short `──` rule-tick
  (`::before`). Small-caps (`font-variant: small-caps`) is a good middle
  ground if you want the label feel without the shout.
- [ ] **Pipeline node numbers.** Drop the filled circle (`.graph-node__num`).
  Render `01`–`04` in `--mono`, `--ink-soft`, hung to the left of the label
  on a hairline — a document's section number, not a badge. Keep the
  running/done/awaiting state on the node's **left rule** color, not a filled
  chip.
- [ ] **Connectors.** Replace the `.graph-arrow` glyph with a thin `1px`
  `--rule` horizontal line (a ruled connector), or a mono `⎯`. No emoji/›.
- [ ] **Badges** (`.badge--*`). Move from soft pills to a flatter treatment:
  `border-radius: 2px`, a 1px border in the semantic color, transparent-ish
  bg. Reads like a stamped status, not a toast.
- [ ] **Tabular numerals.** Add `font-variant-numeric: tabular-nums` to
  `.retrieval-dist`, `.citation-source`, `.gate-source`, ISIN/register
  displays, history timestamps — anywhere digits align in a column.
- [ ] **Focus-visible (accessibility floor, don't skip).** Add a global
  `:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }`
  and remove any `outline: none` without a replacement. Currently missing.
- [ ] **Hover.** Standardize on the left-tick + `--paper-alt` background for
  row hovers (doc list, history). Drop `filter: brightness(1.08)` on buttons
  in favor of a real hover token (e.g. a slightly darker accent) — brightness
  filters are a lazy tell.
- [ ] **Spinner** (optional). The generic border-spinner is fine to keep, but
  if you want to push it: a 3-dot mono "· · ·" cycling, or a thin scan line.
  Low priority.
- [ ] **Reduced motion.** Wrap `@keyframes spin` usage in
  `@media (prefers-reduced-motion: no-preference)`; provide a static state
  otherwise.
- [ ] **Selection color.** Set `::selection { background: var(--accent-bg); }`
  — a 2-second detail that signals intentionality.

---

## 5. The signature element — the sign-off stamp

The `.signoff-panel` is currently a purple card. Make it *the* moment.

Intent: it should read like a control document awaiting a wet signature.

- Frame it as a bordered control block (`2px var(--rule)`, near-square), with
  a header rule and a small `--mono` label: `PENDING ANALYST SIGN-OFF`.
- Add a **stamp mark** in `--stamp` (the reserved oxblood): a rotated
  (`transform: rotate(-4deg)`), letterpress-style outlined word **PENDING** or
  a ruled seal in the top-right — low opacity, `border: 2px solid` in
  `--stamp`, mono, tracked-out. It should feel *pressed on*, slightly
  imperfect, not a crisp UI chip.
- Below the memo, a **ruled signature line**: a `1px` `--ink` bottom border
  with a small `--mono` caption underneath — `Analyst signature / decision`.
  The Approve / Reject buttons sit as the act of signing.
- On decision, the stamp swaps to `APPROVED` (in `--approve`) or `REJECTED`
  (in `--reject`) — same pressed-on treatment. That state change is the
  payoff; make it feel like a stamp coming down (a quick, reduced-motion-
  respecting scale-in is fine here — spend the one animation budget here, not
  scattered elsewhere).

Everything else on the page stays quiet so this reads as the one bold thing.

---

## 6. Execution order (suggested)

1. **Tokens first** (§2) — swap `index.css` values + add fonts. Re-run the app;
   the purple→ink-blue + type change alone will already shift the feel. Verify
   both light and dark.
2. **Structural radius + rules** (§3) — global calm-down.
3. **Micro-elements** (§4) — the checklist. This is the bulk of the
   "less AI" delta; don't shortcut it.
4. **Signature stamp** (§5) — last, as the finish.
5. **Critique pass.** Screenshot New Run + a completed sign-off in both
   themes. Ask: does any single element still look like the default I'd
   produce for any app? If yes, name it and fix that one thing. Then remove
   one accessory (Chanel rule) — the most decorative surviving flourish that
   isn't the stamp.

## 7. Guardrails (don't break these while restyling)

- **Semantics stay legible:** approve=green, reject=red, flag/gap=amber must
  remain unambiguous — the ink-blue accent is for *structure/interaction*,
  never for a verdict.
- **No provider branding.** Do not drift toward FTSE/LSEG colors or marks —
  the README's non-affiliation claim is load-bearing. The ink-blue is
  "generic official document," not any provider's palette.
- **Contrast:** keep body text ≥ 4.5:1 on its background in both themes
  (`--ink-soft` on `--paper` / `--paper-alt`). Check after the swap.
- **Content unchanged:** this is a restyle. Don't alter copy, routes, or the
  data each view shows (that's a separate concern).
