import { Link, NavLink } from "react-router-dom";
import { useRun } from "../runContext.jsx";

export const STAGES = [
  { key: "watcher", label: "Watcher", to: "/run/changes" },
  { key: "applicability_screen", label: "Applicability screen", to: "/run/applicability" },
  { key: "impact_mapper", label: "Impact mapper", to: "/run/impact" },
  { key: "memo_drafter", label: "Memo drafter", to: "/run/memo" },
  { key: "analyst_signoff", label: "Analyst sign-off", to: "/run/memo" },
];

export function StageTick({ status }) {
  if (status === "done") return <span className="stage-tick stage-tick--done">✓</span>;
  if (status === "running") return <span className="node-spinner" aria-label="running" />;
  if (status === "awaiting") return <span className="stage-tick stage-tick--awaiting">⏸</span>;
  if (status === "error") return <span className="stage-tick stage-tick--error">!</span>;
  return <span className="stage-tick stage-tick--idle">○</span>;
}

export function stageDetail(key, state) {
  if (!state) return null;
  switch (key) {
    case "watcher":
      return state.totals ? `${(state.totals.material || 0)} material` : null;
    case "applicability_screen":
      return `${state.applies ? "Applies" : "Does not apply"} · ${state.confidence}`;
    case "impact_mapper":
      return state.affected_sops?.length ? `${state.affected_sops.length} SOP matched` : state.gap_found ? "gap found" : null;
    case "memo_drafter":
      return "Drafted";
    default:
      return null;
  }
}

function Stamp({ finalDecision, awaiting }) {
  if (finalDecision === "approved") return <span className="run-badge run-badge--approved">Approved</span>;
  if (finalDecision === "rejected") return <span className="run-badge run-badge--rejected">Rejected</span>;
  if (awaiting) return <span className="run-badge run-badge--pending">Pending sign-off</span>;
  return null;
}

export default function RunLayout({ children }) {
  const { run } = useRun();
  const { runId, documentLabel, priorDocumentLabel, statuses, finalDecision, memoVariant } = run;

  const memo = statuses.memo_drafter?.state || run.pendingMemo;
  const applicability = statuses.applicability_screen?.state;
  const awaiting = statuses.analyst_signoff?.status === "awaiting" || !!run.pendingMemo;

  if (!runId) {
    return <div className="run-layout run-layout--empty">{children}</div>;
  }

  return (
    <div className="run-layout">
      <aside className="run-sidebar">
        <Link to="/" className="run-sidebar__back">
          ← Back to Overview
        </Link>

        <div className="run-sidebar__section">
          <div className="citation-group__title">Run</div>
          <div className="run-sidebar__title">{documentLabel || "Untitled document"}</div>
          {priorDocumentLabel && <div className="run-sidebar__sub muted">vs. {priorDocumentLabel}</div>}
          <Stamp finalDecision={finalDecision} awaiting={awaiting} />
        </div>

        <div className="run-sidebar__section">
          <div className="citation-group__title">Stages</div>
          <ul className="run-stage-list">
            {STAGES.map((s) => {
              const entry = statuses[s.key] || { status: "idle" };
              const detail = stageDetail(s.key, entry.state);
              return (
                <li key={s.key}>
                  <NavLink to={s.to} className={({ isActive }) => `run-stage-link${isActive ? " run-stage-link--active" : ""}`}>
                    <StageTick status={entry.status} />
                    <span className="run-stage-link__label">{s.label}</span>
                  </NavLink>
                  {detail && <span className="run-stage-link__detail muted">{detail}</span>}
                </li>
              );
            })}
          </ul>
        </div>

        <div className="run-sidebar__section">
          <div className="citation-group__title">Deadline</div>
          {memo ? (
            memo.deadline ? (
              <p className="run-sidebar__deadline">{memo.deadline}</p>
            ) : (
              <p className="muted">No change-specific date stated yet.</p>
            )
          ) : (
            <p className="muted">Not available until the memo is drafted.</p>
          )}
        </div>

        {applicability?.matched_funds && (
          <div className="run-sidebar__section">
            <div className="citation-group__title">Funds in scope</div>
            <p className="muted">{applicability.matched_funds.length} of {applicability.fund_screening?.length || applicability.matched_funds.length} tracked funds</p>
          </div>
        )}

        {memoVariant && (
          <div className="run-sidebar__section run-sidebar__section--footer muted">
            Prompt variant: {memoVariant}
          </div>
        )}
      </aside>

      <div className="run-main">{children}</div>
    </div>
  );
}
