import { useEffect, useState } from "react";
import { StatTileRow } from "../../components/StatTile.jsx";
import MemoPreview from "../../components/MemoPreview.jsx";
import StageProgress from "../../components/StageProgress.jsx";
import { useRun } from "../../runContext.jsx";
import { listDocuments } from "../../api.js";

// SOURCES.md is the paper-trail log, not a provider notice to analyze.
const NON_ANALYZABLE = new Set(["SOURCES.md"]);

// Only variants with a real reason to pick them in a live run are offered
// here - see NEXT_STEPS / the eval report for why v1_concise stays CLI-only.
const MEMO_VARIANTS = [
  { value: "", label: "Standard — three-part summary" },
  { value: "v3_skeptical", label: "Cautious — flags uncertainty instead of resolving it" },
];

function statTiles(run) {
  const diff = run.statuses.watcher?.state;
  const applicability = run.statuses.applicability_screen?.state;
  const impact = run.statuses.impact_mapper?.state;
  const tiles = [];
  if (diff?.totals) {
    const total = Object.values(diff.totals).reduce((a, b) => a + b, 0);
    tiles.push({ n: total, label: "changes detected" });
    tiles.push({ n: diff.totals.material || 0, label: "material" });
  }
  if (applicability?.applies) {
    tiles.push({ n: applicability.matched_funds?.length ?? 0, label: "funds in scope" });
  }
  if (impact) {
    tiles.push({ n: impact.affected_sops?.length ?? 0, label: "SOPs governing" });
  }
  return tiles;
}

function CurrentRunCard() {
  const { run } = useRun();
  if (!run.runId) return null;

  const memo = run.statuses.memo_drafter?.state || run.pendingMemo;
  const awaiting = run.statuses.analyst_signoff?.status === "awaiting" || !!run.pendingMemo;
  const tiles = statTiles(run);

  return (
    <div className="overview-run-card">
      <div className="citation-group__title">Current run</div>
      {awaiting && <span className="run-badge run-badge--pending">Pending sign-off</span>}
      {run.finalDecision === "approved" && <span className="run-badge run-badge--approved">Approved</span>}
      {run.finalDecision === "rejected" && <span className="run-badge run-badge--rejected">Rejected</span>}
      <div className="overview-run-card__title">{run.documentLabel}</div>
      {run.priorDocumentLabel && (
        <div className="overview-run-card__sub">compared against {run.priorDocumentLabel}</div>
      )}

      <StatTileRow tiles={tiles} />

      {!memo && run.statuses.watcher && (
        <p className="muted">Pipeline running — see live stage progress on the right.</p>
      )}
    </div>
  );
}

export default function Overview() {
  const { run, startRun } = useRun();
  const [documents, setDocuments] = useState({ provider_docs: [], internal_ops: [] });
  const [documentPath, setDocumentPath] = useState("");
  const [priorDocumentPath, setPriorDocumentPath] = useState("");
  const [memoVariant, setMemoVariant] = useState("");
  const [loadError, setLoadError] = useState(null);

  useEffect(() => {
    listDocuments()
      .then(setDocuments)
      .catch((err) => setLoadError(String(err)));
  }, []);

  const analyzable = documents.provider_docs.filter((d) => !NON_ANALYZABLE.has(d.label));

  function handleRun(e) {
    e.preventDefault();
    if (!documentPath) return;
    const doc = analyzable.find((d) => d.path === documentPath);
    const prior = analyzable.find((d) => d.path === priorDocumentPath);
    startRun({
      documentPath,
      documentLabel: doc?.label || documentPath,
      priorDocumentPath: priorDocumentPath || null,
      priorDocumentLabel: prior?.label || null,
      memoVariant,
    });
  }

  const memo = run.statuses.memo_drafter?.state || run.pendingMemo;
  const awaiting = run.statuses.analyst_signoff?.status === "awaiting" || !!run.pendingMemo;

  return (
    <div className="page overview-layout">
      <div className="overview-main">
        <h1>Overview</h1>
        <p className="page-intro">
          index-copilot diffs a provider publication against the version already in force, judges
          whether it reaches the funds in our register, retrieves the internal procedures it
          touches, and drafts an impact memo where every claim cites both the source paragraph and
          the procedure it affects. It explains what it did and stops for a human. It never
          estimates flows, positions, or trades.
        </p>

        <CurrentRunCard />

        <h2>New run</h2>
        <form className="run-form" onSubmit={handleRun}>
          <label>
            Document to analyze
            <select value={documentPath} onChange={(e) => setDocumentPath(e.target.value)} required>
              <option value="">Select a document…</option>
              {analyzable.map((d) => (
                <option key={d.path} value={d.path}>
                  {d.label}
                </option>
              ))}
            </select>
          </label>

          <label>
            Prior version (optional, enables diffing)
            <select value={priorDocumentPath} onChange={(e) => setPriorDocumentPath(e.target.value)}>
              <option value="">None</option>
              {analyzable.map((d) => (
                <option key={d.path} value={d.path}>
                  {d.label}
                </option>
              ))}
            </select>
          </label>

          <label>
            Memo prompt variant
            <select value={memoVariant} onChange={(e) => setMemoVariant(e.target.value)}>
              {MEMO_VARIANTS.map((v) => (
                <option key={v.value} value={v.value}>
                  {v.label}
                </option>
              ))}
            </select>
          </label>

          <button type="submit" disabled={run.loading || !documentPath}>
            {run.loading ? "Running…" : "Run pipeline"}
          </button>
        </form>

        {loadError && <div className="banner banner--error">{loadError}</div>}
        {run.error && <div className="banner banner--error">{run.error}</div>}

        {!run.runId && (
          <div className="empty-hint">
            <p>
              Tip: to see the flagship methodology change, analyze
              <code>ftse-uk-index-series-ground-rules-v17.1-2026-04.pdf</code> with prior version
              <code>…v15.2-2021-12.pdf</code> — a real 25% → 10% free-float rule change.
            </p>
          </div>
        )}
      </div>

      {run.runId && (
        <div className="overview-side">
          <StageProgress />
          {memo && (
            <MemoPreview
              memo={memo}
              applicability={run.statuses.applicability_screen?.state}
              finalDecision={run.finalDecision}
              awaiting={awaiting}
            />
          )}
        </div>
      )}
    </div>
  );
}
