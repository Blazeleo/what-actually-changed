import { useEffect, useRef, useState } from "react";
import GraphView from "../components/GraphView.jsx";
import MemoView from "../components/MemoView.jsx";
import { createRun, listDocuments, streamRun, submitDecision } from "../api.js";

const NODE_ORDER = ["watcher", "applicability_screen", "impact_mapper", "memo_drafter", "analyst_signoff"];

const APPLICABILITY_VARIANTS = [
  { value: "", label: "Default (v1_direct)" },
  { value: "v1_direct", label: "v1_direct" },
  { value: "v2_reasoned", label: "v2_reasoned" },
];
const MEMO_VARIANTS = [
  { value: "", label: "Default (v2_structured)" },
  { value: "v1_concise", label: "v1_concise" },
  { value: "v2_structured", label: "v2_structured" },
  { value: "v3_skeptical", label: "v3_skeptical" },
];

export default function NewRun() {
  const [documents, setDocuments] = useState({ provider_docs: [], internal_ops: [] });
  const [documentPath, setDocumentPath] = useState("");
  const [priorDocumentPath, setPriorDocumentPath] = useState("");
  const [applicabilityVariant, setApplicabilityVariant] = useState("");
  const [memoVariant, setMemoVariant] = useState("");

  const [runId, setRunId] = useState(null);
  const [statuses, setStatuses] = useState({});
  const [pendingMemo, setPendingMemo] = useState(null);
  const [finalDecision, setFinalDecision] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  const sourceRef = useRef(null);

  useEffect(() => {
    listDocuments().then(setDocuments);
    return () => sourceRef.current?.close();
  }, []);

  function markNext(currentKey) {
    const idx = NODE_ORDER.indexOf(currentKey);
    const nextKey = NODE_ORDER[idx + 1];
    if (!nextKey) return {};
    return { [nextKey]: { status: "running" } };
  }

  async function handleRun(e) {
    e.preventDefault();
    if (!documentPath) return;

    setError(null);
    setPendingMemo(null);
    setFinalDecision(null);
    setStatuses({ watcher: { status: "running" } });
    setBusy(true);

    try {
      const { run_id } = await createRun({
        document_path: documentPath,
        prior_document_path: priorDocumentPath || null,
        applicability_variant: applicabilityVariant || null,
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
          setPendingMemo(memo);
          setBusy(false);
        },
        onError: () => {
          setError("Stream connection error - see server logs.");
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

  return (
    <div className="page">
      <h1>New Run</h1>
      <form className="run-form" onSubmit={handleRun}>
        <label>
          Document to analyze
          <select value={documentPath} onChange={(e) => setDocumentPath(e.target.value)} required>
            <option value="">Select a document…</option>
            {documents.provider_docs.map((d) => (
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
            {documents.provider_docs.map((d) => (
              <option key={d.path} value={d.path}>
                {d.label}
              </option>
            ))}
          </select>
        </label>

        <label>
          Applicability prompt variant
          <select value={applicabilityVariant} onChange={(e) => setApplicabilityVariant(e.target.value)}>
            {APPLICABILITY_VARIANTS.map((v) => (
              <option key={v.value} value={v.value}>
                {v.label}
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
          {busy ? "Running…" : "Run"}
        </button>
      </form>

      {error && <div className="banner banner--error">{error}</div>}

      {Object.keys(statuses).length > 0 && (
        <>
          <h2>Pipeline</h2>
          <GraphView statuses={statuses} />
        </>
      )}

      {pendingMemo && (
        <div className="signoff-panel">
          <h2>Draft memo — not yet actionable</h2>
          <MemoView memo={pendingMemo} />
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
        <div className={`banner banner--${finalDecision === "approved" ? "success" : "neutral"}`}>
          Final decision: <strong>{finalDecision}</strong>. Saved to history.
        </div>
      )}
    </div>
  );
}
