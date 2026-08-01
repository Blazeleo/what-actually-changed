import { Navigate } from "react-router-dom";
import { ChangeLedger } from "../../components/MemoView.jsx";
import { useRun } from "../../runContext.jsx";

export default function Changes() {
  const { run } = useRun();
  if (!run.runId && !run.loading) return <Navigate to="/" replace />;
  if (!run.runId) return null;

  const diff = run.statuses.watcher?.state;

  return (
    <div className="page">
      <div className="citation-group__title">Stage 01 · Watcher</div>
      <h1>What changed</h1>
      <p className="page-intro">
        A deterministic diff against the prior version — every change located, classified and
        redlined. This is the evidence layer: verbatim before/after text, never LLM-estimated.
      </p>

      {!diff && <p className="muted">No diff yet for this run — the watcher stage hasn't completed.</p>}
      {diff && <ChangeLedger diff={diff} />}
    </div>
  );
}
