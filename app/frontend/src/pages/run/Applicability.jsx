import { Navigate } from "react-router-dom";
import { useRun } from "../../runContext.jsx";

function FundCard({ fund }) {
  return (
    <div className={`fund-card ${fund.in_scope ? "fund-card--in-scope" : "fund-card--out-of-scope"}`}>
      <span className="fund-card__mark">{fund.in_scope ? "✓" : "—"}</span>
      <div>
        <div className="fund-card__name">{fund.fund}</div>
        <div className="fund-card__reason">{fund.reason}</div>
      </div>
    </div>
  );
}

export default function Applicability() {
  const { run } = useRun();
  if (!run.runId && !run.loading) return <Navigate to="/" replace />;
  if (!run.runId) return null;

  const applicability = run.statuses.applicability_screen?.state;

  return (
    <div className="page">
      <div className="citation-group__title">Stage 02 · Applicability screen</div>
      <h1>Does this apply to us?</h1>
      <p className="page-intro">
        The document's own scope statement is tested against the index register. Funds outside
        the named series are screened out and the reason is recorded — screening out is never
        silent.
      </p>

      {!applicability && <p className="muted">This run hasn't reached the applicability screen yet.</p>}

      {applicability && (
        <>
          <p>
            <span className={`badge badge--${applicability.applies ? "yes" : "no"}`}>
              {applicability.applies ? "Applies" : "Does not apply"}
            </span>{" "}
            <span className="muted">· {applicability.confidence} confidence</span>
          </p>

          {applicability.error && <div className="banner banner--error">{applicability.error}</div>}

          {applicability.fund_screening?.length > 0 ? (
            <div className="fund-card-list">
              {applicability.fund_screening.map((f) => (
                <FundCard fund={f} key={f.fund} />
              ))}
            </div>
          ) : (
            applicability.matched_funds?.length > 0 && (
              <div className="fund-card-list">
                {applicability.matched_funds.map((f) => (
                  <FundCard fund={{ fund: f, in_scope: true, reason: "In scope." }} key={f} />
                ))}
              </div>
            )
          )}

          {applicability.scope_quote?.quote && (
            <>
              <div className="citation-group__title">Scope statement · quoted</div>
              <blockquote className="scope-quote">{applicability.scope_quote.quote}</blockquote>
            </>
          )}

          <div className="citation-group__title">Reasoning</div>
          <p>{applicability.reasoning}</p>
        </>
      )}
    </div>
  );
}
