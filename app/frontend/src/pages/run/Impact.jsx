import { Navigate } from "react-router-dom";
import { useRun } from "../../runContext.jsx";

const VERDICT_LABEL = {
  uncertain: "uncertain fit — flagged for analyst judgment",
  unrelated: "judged unrelated",
  unscreened: "not assessed — relevance gate error",
};

function shortSource(doc) {
  return (doc || "").replace(/^corpus\/(provider_docs|internal_ops)\//, "");
}

export default function Impact() {
  const { run } = useRun();
  if (!run.runId && !run.loading) return <Navigate to="/" replace />;
  if (!run.runId) return null;

  const impact = run.statuses.impact_mapper?.state;
  const screened = impact?.screened_out || [];

  return (
    <div className="page">
      <div className="citation-group__title">Stage 03 · Impact mapper</div>
      <h1>Which of our procedures this touches</h1>
      <p className="page-intro">
        Retrieval over the internal operations corpus, then a relevance gate: "closest" isn't
        "governs". Matched sections are shown verbatim so the memo's citations can be checked
        against the real text. Retrieval that was rejected is shown deliberately, not discarded.
      </p>

      {!impact && <p className="muted">This run hasn't reached the impact mapper yet.</p>}

      {impact && (
        <>
          {impact.error && <div className="banner banner--error">{impact.error}</div>}

          {impact.gap_found && (
            <p className="gate-gap">
              No internal SOP was confirmed to govern this change — reported as a coverage gap, not
              a match.
            </p>
          )}

          {(impact.affected_sops || []).map((s, i) => (
            <div className="sop-section" key={i}>
              <div className="sop-section__head">
                <span className="sop-section__title">{shortSource(s.document)}</span>
                <span className="muted">{s.locator}</span>
              </div>
              <div className="sop-section__text">{s.quote}</div>
            </div>
          ))}

          {screened.length > 0 && (
            <>
              <div className="citation-group__title">
                Relevance gate · retrieved but not counted as coverage
              </div>
              <ul className="gate-list">
                {screened.map((c, i) => (
                  <li key={i} className={`gate-item gate-item--${c.verdict}`}>
                    <div className="gate-item__head">
                      <span className="gate-source">
                        {shortSource(c.document)} · {c.locator}
                      </span>
                      <span className={`gate-verdict gate-verdict--${c.verdict}`}>
                        {VERDICT_LABEL[c.verdict] || c.verdict}
                      </span>
                    </div>
                    <span className="gate-reason">{c.reason}</span>
                  </li>
                ))}
              </ul>
            </>
          )}
        </>
      )}
    </div>
  );
}
