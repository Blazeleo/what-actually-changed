import { Fragment, useEffect, useState } from "react";
import MemoView from "../components/MemoView.jsx";
import { listRuns } from "../api.js";

function formatTime(unixSeconds) {
  return new Date(unixSeconds * 1000).toLocaleString();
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
            Start it with: <code>uvicorn index_copilot.webapp.app:app --port 8000</code>, then reload
            this page.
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
                </tr>
                {expandedId === run.run_id && (
                  <tr className="history-detail-row">
                    <td colSpan={5}>
                      <div className="history-detail">
                        <div className="history-detail__reasoning">
                          <strong>Applicability reasoning:</strong>{" "}
                          {run.applicability_result?.reasoning || "—"}
                          {run.prior_document_label && (
                            <>
                              <br />
                              <strong>Diffed against:</strong> {run.prior_document_label}
                            </>
                          )}
                          {(run.applicability_variant || run.memo_variant) && (
                            <>
                              <br />
                              <strong>Prompt variants:</strong>{" "}
                              {run.applicability_variant || "default"} /{" "}
                              {run.memo_variant || "default"}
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
