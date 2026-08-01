import { Navigate } from "react-router-dom";
import MemoView from "../../components/MemoView.jsx";
import SignoffSummary from "../../components/SignoffSummary.jsx";
import { useRun } from "../../runContext.jsx";

export default function Memo() {
  const { run, decide } = useRun();
  if (!run.runId && !run.loading) return <Navigate to="/" replace />;
  if (!run.runId) return null;

  const memo = run.statuses.memo_drafter?.state || run.pendingMemo;
  const impact = run.statuses.impact_mapper?.state;
  const applicability = run.statuses.applicability_screen?.state;
  const diff = run.statuses.watcher?.state;
  const awaiting = run.statuses.analyst_signoff?.status === "awaiting" || !!run.pendingMemo;

  return (
    <div className="page">
      <div className="citation-group__title">Stage 04 · Memo drafter</div>

      {!memo && <p className="muted">This run hasn't reached the memo drafter yet.</p>}

      {memo && (
        <div className="signoff-panel">
          {awaiting && (
            <span className="stamp-mark stamp-mark--pending" key="pending">
              Pending
            </span>
          )}
          {run.finalDecision && (
            <span
              className={`stamp-mark stamp-mark--${run.finalDecision === "approved" ? "approved" : "rejected"}`}
              key={run.finalDecision}
            >
              {run.finalDecision === "approved" ? "Approved" : "Rejected"}
            </span>
          )}
          <div className="signoff-head">
            <h2>Draft impact memo</h2>
            <span className="signoff-tag">
              {awaiting ? "Not actionable · sign-off required" : "Human sign-off required"}
            </span>
          </div>

          <MemoView memo={memo} impact={impact} applicability={applicability} diff={diff} />

          {awaiting && (
            <>
              <SignoffSummary memo={memo} impact={impact} applicability={applicability} />
              <div className="signoff-actions">
                <button className="btn-approve" onClick={() => decide("approved")} disabled={run.loading}>
                  Approve
                </button>
                <button className="btn-reject" onClick={() => decide("rejected")} disabled={run.loading}>
                  Reject
                </button>
              </div>
            </>
          )}

          {run.finalDecision && !awaiting && (
            <p>
              Final decision: <strong>{run.finalDecision}</strong>. Saved to history.
            </p>
          )}
        </div>
      )}

      {run.error && <div className="banner banner--error">{run.error}</div>}
    </div>
  );
}
