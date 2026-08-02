function isInternal(doc) {
  // Document labels are now title-first with the code in parentheses
  // ("Constituent Eligibility Screening (SOP-001)"), so match the code
  // anywhere in the string rather than only as a prefix - plus the other
  // internal-corpus documents that carry no SOP code.
  return doc.includes("SOP-") || /index register|ops calendar|methodology glossary/i.test(doc);
}

// A raw repo path ("corpus/provider_docs/ftse-uk-...pdf") is meaningful the
// first time it's shown and just noise every repeat after - an analyst
// reading six citations from the same document doesn't need the directory
// prefix restated six times.
function shortSource(doc) {
  return doc.replace(/^corpus\/(provider_docs|internal_ops)\//, "");
}

// Group ALL citations sharing a source document together, not just
// adjacent ones - retrieval order can interleave two SOPs (SOP-002,
// SOP-001, SOP-002), and a document split into three separate groups
// because of that ordering defeats the point of grouping at all.
function groupByDocument(citations) {
  const order = [];
  const byDoc = new Map();
  for (const c of citations) {
    if (!byDoc.has(c.document)) {
      byDoc.set(c.document, []);
      order.push(c.document);
    }
    byDoc.get(c.document).push(c);
  }
  return order.map((document) => ({ document, items: byDoc.get(document) }));
}

// The backend (watcher.py's diff citations) embeds before/after text in
// the quote string itself, e.g. "...context [was: X] [now: Y] context...".
// One shared parser so the inline redline and the at-a-glance table read
// off the same extraction rather than two regexes that could drift.
// Citations that aren't diff-sourced (SOP quotes, provider fallback
// citations) contain no brackets and parse to type "none".
const REPLACE_RE = /^([\s\S]*?)\[was: ([\s\S]*?)\] \[now: ([\s\S]*?)\]([\s\S]*)$/;
const REMOVED_RE = /^([\s\S]*?)\[removed: ([\s\S]*?)\]([\s\S]*)$/;
const ADDED_RE = /^([\s\S]*?)\[added: ([\s\S]*?)\]([\s\S]*)$/;

function parseDiff(text) {
  let m = REPLACE_RE.exec(text);
  if (m) return { type: "replace", before: m[1], was: m[2], now: m[3], after: m[4] };
  m = REMOVED_RE.exec(text);
  if (m) return { type: "removed", before: m[1], removed: m[2], after: m[3] };
  m = ADDED_RE.exec(text);
  if (m) return { type: "added", before: m[1], added: m[2], after: m[3] };
  return { type: "none" };
}

// Past this length, crossed-out old text running straight into underlined
// new text within one line of prose stops being scannable - a reader has
// to parse a whole struck-through clause before the replacement even
// starts. Stack those as a labeled Before/After pair instead. A short
// swap (a single number, a word) reads fine inline and stacking it would
// just be noise, so only the long case gets the heavier treatment.
const STACK_THRESHOLD = 30;

function DiffQuote({ text }) {
  const diff = parseDiff(text);
  if (diff.type === "replace") {
    const { before, was, now, after } = diff;
    if (was.length > STACK_THRESHOLD || now.length > STACK_THRESHOLD) {
      return (
        <>
          {before}
          <span className="diff-stack">
            <span className="diff-stack__row">
              <span className="diff-stack__tag">Before</span>
              <del className="diff-removed">{was}</del>
            </span>
            <span className="diff-stack__row">
              <span className="diff-stack__tag">After</span>
              <ins className="diff-added">{now}</ins>
            </span>
          </span>
          {after}
        </>
      );
    }
    return (
      <>
        {before}
        <del className="diff-removed">{was}</del> <ins className="diff-added">{now}</ins>
        {after}
      </>
    );
  }
  if (diff.type === "removed") {
    return (
      <>
        {diff.before}
        <del className="diff-removed">{diff.removed}</del>
        {diff.after}
      </>
    );
  }
  if (diff.type === "added") {
    return (
      <>
        {diff.before}
        <ins className="diff-added">{diff.added}</ins>
        {diff.after}
      </>
    );
  }
  return <>{text}</>;
}

// ------------------------------------------------------------- change ledger
//
// The interpreted view of the diff, above the verbatim citations. Everything
// here is read straight off watcher.py's `diff.changes` - severity, the reason
// that severity was assigned, and a word-level redline over two complete
// statements. Nothing is re-derived in the browser, so what a reviewer reads
// and what the audit trail records cannot drift apart.

const SEVERITY_LABEL = {
  material: "Material",
  clarifying: "Clarifying",
  administrative: "Administrative",
};

const KIND_LABEL = {
  threshold: "threshold moved",
  requirement_added: "requirement added",
  requirement_removed: "requirement removed",
  rewording: "rewording",
  relocation: "relocated",
  apparatus: "formatting",
};

// Reproduces the tracked-changes line from the segments the backend emitted.
// Segments carry no trailing whitespace, so the separator is added here.
function Redline({ segments }) {
  return (
    <span className="redline">
      {segments.map((s, i) => (
        <span key={i}>
          {i > 0 ? " " : ""}
          {s.op === "delete" ? (
            <del className="diff-removed">{s.text}</del>
          ) : s.op === "insert" ? (
            <ins className="diff-added">{s.text}</ins>
          ) : (
            s.text
          )}
        </span>
      ))}
    </span>
  );
}

// The headline a reviewer reads first on a threshold change: the figures that
// actually moved, pulled out of the prose so "25% → 10%" is legible without
// parsing a sentence.
function FigureMove({ before, after }) {
  if (!before?.length && !after?.length) return null;
  return (
    <span className="figure-move">
      {before?.length ? <del className="diff-removed">{before.join(" / ")}</del> : <span className="muted">—</span>}
      <span className="figure-move__arrow">→</span>
      {after?.length ? <ins className="diff-added">{after.join(" / ")}</ins> : <span className="muted">—</span>}
    </span>
  );
}

function ChangeRow({ change }) {
  return (
    <li className={`change-row change-row--${change.severity}`}>
      <div className="change-row__head">
        {/* "unlocated" is an internal placeholder, not something a reader can
            act on -- say what it means instead. */}
        <span className="change-section">{change.section || "section not identified"}</span>
        <span className="change-kind">{KIND_LABEL[change.kind] || change.kind}</span>
        {change.region !== "body" && <span className="change-region">{change.region}</span>}
        <span className={`change-severity change-severity--${change.severity}`}>
          {SEVERITY_LABEL[change.severity] || change.severity}
        </span>
      </div>
      <div className="change-row__why">
        {change.kind === "threshold" ? (
          <FigureMove before={change.values_before} after={change.values_after} />
        ) : null}
        <span className="change-reason">{change.severity_reason}</span>
      </div>
      <div className="change-row__body">
        <Redline segments={change.segments} />
        {change.truncated && <span className="change-note"> · shortened for display</span>}
      </div>
    </li>
  );
}

// A change that shows up in several sections is one story, not N findings.
// Grouping them under the theme the backend identified is the difference
// between "the free-float minimum changed, here are its four consequences"
// and four rows a reader has to correlate by hand.
function ThemeGroup({ theme, changes }) {
  const sections = [...new Set(changes.map((c) => c.section).filter(Boolean))];
  return (
    <div className="change-theme">
      <div className="change-theme__head">
        <span className="change-theme__label">{theme}</span>
        <span className="change-theme__meta">
          one change, {sections.length} location{sections.length === 1 ? "" : "s"} ·{" "}
          {sections.join(", ")}
        </span>
      </div>
      <ul className="change-list">
        {changes.map((c, i) => (
          <ChangeRow change={c} key={i} />
        ))}
      </ul>
    </div>
  );
}

export function ChangeLedger({ diff }) {
  const changes = diff?.changes || [];

  // With no changes this used to render nothing at all, so History showed a
  // blank space where the ledger belongs and no way to tell "nothing changed"
  // from "never diffed". The watcher already writes the reason -- say it,
  // verbatim rather than reworded, so this can't drift from what it reports.
  if (changes.length === 0) {
    if (!diff?.summary) return null;
    return (
      <div className="change-ledger">
        <div className="citation-group__title">What changed</div>
        <p className="change-ledger__none">{diff.summary}</p>
      </div>
    );
  }

  const totals = diff.totals || {};
  const themes = [];
  const seenThemes = new Set();
  for (const c of changes) {
    if (c.theme_id && !seenThemes.has(c.theme_id)) {
      seenThemes.add(c.theme_id);
      themes.push({ id: c.theme_id, label: c.theme, items: changes.filter((x) => x.theme_id === c.theme_id) });
    }
  }
  const standalone = changes.filter((c) => !c.theme_id);
  const reviewable = standalone.filter((c) => c.severity !== "administrative");
  const administrative = standalone.filter((c) => c.severity === "administrative");
  const withheld =
    (totals.material || 0) + (totals.clarifying || 0) + (totals.administrative || 0) - changes.length;

  return (
    <div className="change-ledger">
      <div className="citation-group__title">What changed</div>

      {/* Two buckets, not three grades: an analyst wants "what do I have to
          act on" (substantive) separated from "what's just tidying"
          (rewordings, renumbering, footnotes) - the finer material/clarifying/
          administrative split is still carried per-row and in the audit trail,
          but leading with six category counts read as noise. */}
      <div className="severity-bar">
        {totals.material ? (
          <span className="severity-count severity-count--material">
            <strong>{totals.material}</strong> substantive
          </span>
        ) : null}
        {(totals.clarifying || 0) + (totals.administrative || 0) > 0 ? (
          <span className="severity-count severity-count--clarifying">
            <strong>{(totals.clarifying || 0) + (totals.administrative || 0)}</strong> editorial / housekeeping
          </span>
        ) : null}
        {withheld > 0 && <span className="severity-count muted">{withheld} more not shown</span>}
      </div>

      {/* Lead with the one recurring change as the headline, so a reader sees
          "this is THE methodology change" before the long tail of individual
          edits. A four-year diff has one story and a hundred footnotes; the
          heading says which is which. */}
      {themes.length > 0 && (
        <div className="citation-group__title change-group__label">
          {themes.length === 1 ? "Primary change" : "Primary changes"}
        </div>
      )}
      {themes.map((t) => (
        <ThemeGroup theme={t.label} changes={t.items} key={t.id} />
      ))}

      {reviewable.length > 0 && (
        <>
          {themes.length > 0 && (
            <div className="citation-group__title change-group__label">Other changes</div>
          )}
          <ul className="change-list">
            {reviewable.map((c, i) => (
              <ChangeRow change={c} key={i} />
            ))}
          </ul>
        </>
      )}

      {/* Graded down, never hidden: an auditor should be able to see what the
          severity rules set aside and why. */}
      {administrative.length > 0 && (
        <details className="change-admin">
          <summary>
            {administrative.length} administrative change{administrative.length === 1 ? "" : "s"} —
            numbering, footnotes, appendices, relocations
          </summary>
          <ul className="change-list">
            {administrative.map((c, i) => (
              <ChangeRow change={c} key={i} />
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}

// The handful of figures a reviewer wants before reading a word of prose:
// how many funds this touches, how many sections changed, how many SOPs
// actually govern it vs. were screened out. Each figure only renders when
// its underlying result is actually present, so a notice with no diff
// doesn't show a misleading "0 changes".
function ImpactFigures({ applicability, diff, impact }) {
  const figures = [];
  if (applicability?.applies && applicability.matched_funds) {
    figures.push({ n: applicability.matched_funds.length, label: "fund(s) affected" });
  }
  // Sections carrying a material change, not the raw count of changed spans.
  // "6 sections changed" counted page footnotes and renumbering alongside
  // eligibility thresholds; the raw material count on a four-year version jump
  // runs into three figures and scopes nothing. Sections is what a reviewer
  // has to go and re-read.
  if (diff?.totals) {
    figures.push({ n: diff.totals.material_sections || 0, label: "section(s) with a material change" });
  } else if (diff?.citations) {
    figures.push({ n: diff.citations.length, label: "section(s) changed" });
  }
  if (impact) {
    figures.push({ n: impact.affected_sops?.length ?? 0, label: "SOP(s) governing" });
    if ((impact.screened_out?.length ?? 0) > 0) {
      figures.push({ n: impact.screened_out.length, label: "screened out" });
    }
  }
  if (figures.length === 0) return null;

  return (
    <div className="impact-figures">
      {figures.map((f, i) => (
        <div className="impact-figure" key={i}>
          <span className="impact-figure__num">{f.n}</span>
          <span className="impact-figure__label">{f.label}</span>
        </div>
      ))}
    </div>
  );
}

// How the relevance gate's per-candidate verdicts read to an analyst. These
// are candidates retrieval surfaced but the gate did NOT count as coverage -
// see nodes/impact_mapper.py and docs/03-evaluation-report.md.
const VERDICT_LABEL = {
  uncertain: "uncertain fit — flagged for analyst judgment",
  unrelated: "judged unrelated",
  unscreened: "not assessed — relevance gate error",
};

// The v2_structured prompt asks for one string containing three labelled
// parts. As a single paragraph the three answers run together and the reader
// has to find the boundaries themselves, so split them into their own rows.
//
// Only v2_structured produces these labels - v1_concise and v3_skeptical
// return free prose - so an unlabelled summary must render exactly as before
// rather than being forced into a shape it does not have.
const SUMMARY_PARTS = [
  ["What changed", /what changed:/i],
  ["What to do", /what to do(?: next)?:/i],
  // "Why it matters" is the older structure; kept so past runs still split.
  ["Why it matters", /why it matters(?: operationally)?:/i],
  ["What's affected", /what'?s affected:/i],
];

export function splitSummary(summary) {
  const text = (summary || "").trim();
  if (!text) return null;

  const found = SUMMARY_PARTS
    .map(([label, pattern]) => {
      const m = pattern.exec(text);
      return m ? { label, start: m.index, bodyStart: m.index + m[0].length } : null;
    })
    .filter(Boolean)
    .sort((a, b) => a.start - b.start);

  // One label alone is more likely a coincidence in free prose than a
  // structured summary; require at least two before restructuring.
  if (found.length < 2) return null;

  return found.map((part, i) => ({
    label: part.label,
    body: text.slice(part.bodyStart, found[i + 1]?.start ?? text.length).trim(),
  })).filter((p) => p.body);
}

function MemoSummary({ summary }) {
  const parts = splitSummary(summary);
  if (!parts) return <p className="memo-summary">{summary}</p>;

  return (
    <div className="memo-brief">
      {parts.map(({ label, body }) => (
        <div className="memo-brief__row" key={label}>
          <span className="memo-brief__label">{label}</span>
          <p className="memo-brief__body">{body}</p>
        </div>
      ))}
    </div>
  );
}

export default function MemoView({ memo, impact, applicability, diff }) {
  if (!memo) return null;

  const provider = (memo.citations || []).filter((c) => !isInternal(c.document));
  const internal = (memo.citations || []).filter((c) => isInternal(c.document));

  const screened = impact?.screened_out || [];
  const showGate = screened.length > 0 || impact?.gap_found;

  return (
    <div className="memo-view">
      {memo.error && <div className="memo-error">⚠ {memo.error}</div>}

      <ImpactFigures applicability={applicability} diff={diff} impact={impact} />

      <MemoSummary summary={memo.summary} />

      {/* Absence is stated, not implied by a missing block: a rules document
          legitimately carries no change-specific date, and an empty space
          reads as "not checked" rather than "checked, nothing there". */}
      <div className="memo-deadline">
        <span className="memo-deadline__tag">Deadline · parsed, not estimated</span>
        {memo.deadline
          ? <p>{memo.deadline}</p>
          : <p className="memo-deadline__absent">
              No change-specific date stated in this document.
            </p>}
      </div>

      <ChangeLedger diff={diff} />

      {memo.citations?.length > 0 && (
        <div className="memo-citations">
          {provider.length > 0 && (
            <CitationGroup
              title={
                diff?.changes?.length
                  ? "Evidence — verbatim from the provider document"
                  : "Provider document"
              }
              citations={provider}
              tone="provider"
            />
          )}
          {internal.length > 0 && (
            <CitationGroup title="Internal SOPs" citations={internal} tone="internal" />
          )}
        </div>
      )}

      {showGate && (
        <div className="gate-panel">
          <div className="gate-panel__title">
            Relevance gate
            <span className="muted"> · what retrieval surfaced but the gate did not count as coverage</span>
          </div>

          {impact?.gap_found && (
            <p className="gate-gap">
              No internal SOP was confirmed to govern this change — reported as a coverage gap,
              not a match.
            </p>
          )}

          {screened.length > 0 && (
            <ul className="gate-list">
              {screened.map((c, i) => (
                <li key={i} className={`gate-item gate-item--${c.verdict}`}>
                  <div className="gate-item__head">
                    <span className="gate-source">
                      {c.document} · {c.locator}
                    </span>
                    <span className={`gate-verdict gate-verdict--${c.verdict}`}>
                      {VERDICT_LABEL[c.verdict] || c.verdict}
                    </span>
                  </div>
                  <span className="gate-reason">{c.reason}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}

function CitationGroup({ title, citations, tone }) {
  return (
    <div className="citation-group">
      <div className="citation-group__title">{title}</div>
      {groupByDocument(citations).map((group, gi) => (
        <div className="citation-doc" key={gi}>
          <div className={`citation-doc__source citation-source--${tone}`}>{shortSource(group.document)}</div>
          <ul>
            {group.items.map((c, i) => (
              <li key={i}>
                <span className="citation-locator">{c.locator}</span>
                <span className="citation-quote">
                  <DiffQuote text={c.quote} />
                </span>
              </li>
            ))}
          </ul>
        </div>
      ))}
    </div>
  );
}
