import { Fragment, useEffect, useState } from "react";
import MemoView from "../components/MemoView.jsx";
import { listRuns } from "../api.js";

function formatTime(unixSeconds) {
  return new Date(unixSeconds * 1000).toLocaleString();
}

export default function History() {
  const [runs, setRuns] = useState([]);
  const [expandedId, setExpandedId] = useState(null);

  useEffect(() => {
    listRuns().then(setRuns);
  }, []);

  return (
    <div className="page">
      <h1>Run History</h1>
      {runs.length === 0 && <p className="muted">No completed runs yet - go run something first.</p>}

      <table className="history-table">
        <thead>
          <tr>
            <th>When</th>
            <th>Document</th>
            <th>Applies</th>
            <th>SOP gap</th>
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
                <td>{run.applicability_result?.applies ? "Yes" : "No"}</td>
                <td>{run.impact_result?.gap_found ? "Gap" : "—"}</td>
                <td>
                  <span className={`decision-badge decision-badge--${run.decision}`}>{run.decision}</span>
                </td>
              </tr>
              {expandedId === run.run_id && (
                <tr className="history-detail-row">
                  <td colSpan={5}>
                    <div className="history-detail">
                      <p>
                        <strong>Applicability reasoning:</strong> {run.applicability_result?.reasoning}
                      </p>
                      <MemoView memo={run.memo} />
                    </div>
                  </td>
                </tr>
              )}
            </Fragment>
          ))}
        </tbody>
      </table>
    </div>
  );
}
