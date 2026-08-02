import { Link } from "react-router-dom";
import { STAGES, StageTick, stageDetail } from "./RunLayout.jsx";
import { useRun } from "../runContext.jsx";

// The pipeline-progress view Overview used to show inline while a run was
// streaming (the old GraphView) - brought back as the right-hand preview
// panel: live stage-by-stage status the moment a run starts, each stage
// clickable to open its full page once there's something to see there.
export default function StageProgress() {
  const { run } = useRun();
  if (!run.runId) return null;

  const awaiting = run.statuses.analyst_signoff?.status === "awaiting" || !!run.pendingMemo;
  const statuses =
    awaiting && !run.statuses.analyst_signoff
      ? { ...run.statuses, analyst_signoff: { status: "awaiting" } }
      : run.statuses;

  return (
    <div className="stage-progress">
      <div className="stage-progress__head">
        <span className="citation-group__title">Stage progress</span>
      </div>
      <ul className="run-stage-list">
        {STAGES.map((s) => {
          const entry = statuses[s.key] || { status: "idle" };
          const detail = stageDetail(s.key, entry.state);
          return (
            <li key={s.key}>
              <Link to={s.to} className="run-stage-link">
                <StageTick status={entry.status} />
                <span className="run-stage-link__label">{s.label}</span>
              </Link>
              {detail && <span className="run-stage-link__detail muted">{detail}</span>}
            </li>
          );
        })}
      </ul>
    </div>
  );
}
