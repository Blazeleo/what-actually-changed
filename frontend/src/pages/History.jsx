import { Fragment, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import MemoView from "../components/MemoView.jsx";
import { listRuns } from "../api.js";
import { useRun } from "../runContext.jsx";

function formatTime(unixSeconds) {
  return new Date(unixSeconds * 1000).toLocaleString();
}

// Same wording as the run form's picker, so a returning analyst sees the name
// they chose rather than the internal variant id.
const MEMO_STYLE_LABEL = {
  v2_structured: "Standard",
  v3_skeptical: "Cautious",
};

// Runs recorded before decision times were captured have no decided_at, so the
// second half is rendered only when it exists rather than showing a bogus date.
function decidedSuffix(run) {
  if (!run.decided_at) return null;
  return ` · decided ${formatTime(run.decided_at)}`;
}

function impactBadge(run) {
  if (!run.applicability_result?.applies) return <span className="badge badge--no">n/a</span>;
  if (run.impact_result?.gap_found) return <span className="badge badge--gap">gap</span>;
  const n = run.impact_result?.affected_sops?.length || 0;
  return <span className="badge badge--yes">{n} SOP</span>;
}

export default function History() {
  const [runs, setRuns] = useState([]);
  const [loadError, setLoadError] = useState(null);
  const [expandedId, setExpandedId] = useState(null);
  const { loadRun } = useRun();
  const navigate = useNavigate();

  function openInRunView(runId) {
    loadRun(runId);
    navigate("/run/memo");
  }

  useEffect(() => {
    listRuns()
      .then(setRuns)
      .catch((err) => setLoadError(String(err)));
  }, []);

  return (
    <div className="page">
      <h1>Run History</h1>
      <p className="page-intro">
        Every completed run, persisted to disk. Each analyst decision here also feeds the
        agent's feedback log — topically similar past decisions are surfaced as context on
        future runs. Click a row for the full memo.
      </p>

      {loadError && (
        <div className="banner banner--error">
          {loadError}
          <br />
          <span className="muted">
            The backend isn't running. Start it, then reload this page.
            <br />
            <code>uvicorn index_copilot.webapp.app:app --port 8000</code>
          </span>
        </div>
      )}

      {!loadError && runs.length === 0 && (
        <p className="muted">No completed runs yet — go run something first.</p>
      )}

      {!loadError && runs.length > 0 && (
        <table className="history-table">
          <thead>
            <tr>
              <th>When</th>
              <th>Document</th>
              <th>Applies</th>
              <th>Impact</th>
              <th>Decision</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {runs.map((run) => (
              <Fragment key={run.run_id}>
                <tr
                  className="history-row"
                  onClick={() => setExpandedId(expandedId === run.run_id ? null : run.run_id)}
                >
                  <td>{formatTime(run.created_at)}</td>
                  <td>{run.document_label}</td>
                  <td>
                    <span className={`badge badge--${run.applicability_result?.applies ? "yes" : "no"}`}>
                      {run.applicability_result?.applies ? "yes" : "no"}
                    </span>
                  </td>
                  <td>{impactBadge(run)}</td>
                  <td>
                    <span className={`badge badge--${run.decision}`}>{run.decision}</span>
                  </td>
                  <td>
                    <button
                      type="button"
                      className="history-open-link"
                      onClick={(e) => {
                        e.stopPropagation();
                        openInRunView(run.run_id);
                      }}
                    >
                      Open in run view →
                    </button>
                  </td>
                </tr>
                {expandedId === run.run_id && (
                  <tr className="history-detail-row">
                    <td colSpan={6}>
                      <div className="history-detail">
                        <div className="history-detail__reasoning">
                          <strong>Applicability reasoning:</strong>{" "}
                          {run.applicability_result?.reasoning || "—"}
                          {run.applicability_result?.confidence && (
                            <>
                              {" "}
                              <span className="muted">
                                ({run.applicability_result.confidence} confidence)
                              </span>
                            </>
                          )}
                          {run.prior_document_label && (
                            <>
                              <br />
                              <strong>Diffed against:</strong> {run.prior_document_label}
                            </>
                          )}
                          <br />
                          <strong>Run:</strong> {formatTime(run.created_at)}
                          {decidedSuffix(run)}
                          {run.memo_variant && (
                            <>
                              <br />
                              <strong>Memo style:</strong>{" "}
                              {MEMO_STYLE_LABEL[run.memo_variant] || run.memo_variant}
                            </>
                          )}
                        </div>
                        <MemoView
                          memo={run.memo}
                          impact={run.impact_result}
                          applicability={run.applicability_result}
                          diff={run.diff_result}
                        />
                      </div>
                    </td>
                  </tr>
                )}
              </Fragment>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
