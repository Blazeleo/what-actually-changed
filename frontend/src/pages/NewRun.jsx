import { useEffect, useRef, useState } from "react";
import GraphView from "../components/GraphView.jsx";
import MemoView from "../components/MemoView.jsx";
import { createRun, listDocuments, streamRun, submitDecision } from "../api.js";

const NODE_ORDER = ["watcher", "applicability_screen", "impact_mapper", "memo_drafter", "analyst_signoff"];

// Only variants with a real reason to pick them in a live run are offered
// here. v2_reasoned (applicability) and v1_concise (memo) exist in the
// backend purely as the eval's comparison baselines - both scored worse
// than the default on the labeled eval set (docs/03-evaluation-report.md),
// so surfacing them as a live choice would just invite picking a
// known-worse option. They're still reachable via the CLI/eval script for
// anyone doing prompt comparison work.
// Labels describe what the analyst gets, not the internal variant id. The ids
// still travel in `value` and are what the CLI and eval script take.
const MEMO_VARIANTS = [
  { value: "", label: "Standard — three-part summary" },
  { value: "v3_skeptical", label: "Cautious — flags uncertainty instead of resolving it" },
];

// SOURCES.md is the paper-trail log, not a provider notice to analyze.
const NON_ANALYZABLE = new Set(["SOURCES.md"]);

export default function NewRun() {
  const [documents, setDocuments] = useState({ provider_docs: [], internal_ops: [] });
  const [documentPath, setDocumentPath] = useState("");
  const [priorDocumentPath, setPriorDocumentPath] = useState("");
  const [memoVariant, setMemoVariant] = useState("");

  const [runId, setRunId] = useState(null);
  const [statuses, setStatuses] = useState({});
  const [pendingMemo, setPendingMemo] = useState(null);
  const [finalDecision, setFinalDecision] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  const sourceRef = useRef(null);

  useEffect(() => {
    listDocuments()
      .then(setDocuments)
      .catch((err) => setError(String(err)));
    return () => sourceRef.current?.close();
  }, []);

  const analyzable = documents.provider_docs.filter((d) => !NON_ANALYZABLE.has(d.label));

  function markNext(currentKey) {
    const idx = NODE_ORDER.indexOf(currentKey);
    const nextKey = NODE_ORDER[idx + 1];
    if (!nextKey) return {};
    return { [nextKey]: { status: "running" } };
  }

  async function handleRun(e) {
    e.preventDefault();
    if (!documentPath) return;

    // Close any still-open stream from a previous run before starting a new one.
    sourceRef.current?.close();

    setError(null);
    setPendingMemo(null);
    setFinalDecision(null);
    setStatuses({ watcher: { status: "running" } });
    setBusy(true);

    try {
      const { run_id } = await createRun({
        document_path: documentPath,
        prior_document_path: priorDocumentPath || null,
        applicability_variant: null,
        memo_variant: memoVariant || null,
      });
      setRunId(run_id);

      sourceRef.current = streamRun(run_id, {
        onNode: ({ node, state }) => {
          setStatuses((prev) => ({
            ...prev,
            [node]: { status: "done", state },
            ...markNext(node),
          }));
        },
        onInterrupt: ({ memo }) => {
          setStatuses((prev) => ({ ...prev, analyst_signoff: { status: "awaiting" } }));
          setPendingMemo(memo);
          setBusy(false);
        },
        onError: () => {
          // The run itself may well have survived losing the stream; tell the
          // analyst what to do rather than pointing at logs they can't see.
          setError("Lost connection to this run. It may still be finishing — reload to check.");
          setBusy(false);
        },
      });
    } catch (err) {
      setError(String(err));
      setBusy(false);
    }
  }

  async function handleDecision(decision) {
    if (!runId) return;
    setBusy(true);
    try {
      await submitDecision(runId, decision);
      setStatuses((prev) => ({
        ...prev,
        analyst_signoff: { status: "done", state: { decision } },
      }));
      setFinalDecision(decision);
      setPendingMemo(null);
    } catch (err) {
      setError(String(err));
    } finally {
      setBusy(false);
    }
  }

  const hasRun = Object.keys(statuses).length > 0;

  return (
    <div className="page">
      <h1>New Run</h1>
      <p className="page-intro">
        Pick a provider document. The agent diffs it, judges whether it affects the tracked
        funds, retrieves the internal SOPs it touches, and drafts a cited impact memo — then
        stops for a human to approve or reject. Nothing is ever marked actionable on its own.
      </p>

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

        <button type="submit" disabled={busy || !documentPath}>
          {busy ? "Running…" : "Run pipeline"}
        </button>
      </form>

      {error && <div className="banner banner--error">{error}</div>}

      {!hasRun && (
        <div className="empty-hint">
          <p>
            Tip: to see the flagship methodology change, analyze
            <code>ftse-uk-index-series-ground-rules-v17.1-2026-04.pdf</code> with prior version
            <code>…v15.2-2021-12.pdf</code> — a real 25% → 10% free-float rule change.
          </p>
        </div>
      )}

      {hasRun && (
        <>
          <h2>Pipeline</h2>
          <GraphView statuses={statuses} />
        </>
      )}

      {pendingMemo && (
        <div className="signoff-panel">
          <span className="stamp-mark stamp-mark--pending" key="pending">
            Pending
          </span>
          <div className="signoff-head">
            <h2>Draft memo — not yet actionable</h2>
            <span className="signoff-tag">Human sign-off required</span>
          </div>
          <MemoView
            memo={pendingMemo}
            impact={statuses.impact_mapper?.state}
            applicability={statuses.applicability_screen?.state}
            diff={statuses.watcher?.state}
          />
          <div className="signoff-actions">
            <button className="btn-approve" onClick={() => handleDecision("approved")} disabled={busy}>
              Approve
            </button>
            <button className="btn-reject" onClick={() => handleDecision("rejected")} disabled={busy}>
              Reject
            </button>
          </div>
        </div>
      )}

      {finalDecision && (
        <div className="signoff-panel">
          <span
            className={`stamp-mark stamp-mark--${finalDecision === "approved" ? "approved" : "rejected"}`}
            key={finalDecision}
          >
            {finalDecision === "approved" ? "Approved" : "Rejected"}
          </span>
          <p>
            Final decision: <strong>{finalDecision}</strong>. Saved to history.
          </p>
        </div>
      )}
    </div>
  );
}
