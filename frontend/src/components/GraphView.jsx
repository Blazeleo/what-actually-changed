const NODES = [
  { key: "watcher", label: "Watcher", blurb: "Diffs the document (deterministic)" },
  { key: "applicability_screen", label: "Applicability Screen", blurb: "Does it affect our funds?" },
  { key: "impact_mapper", label: "Impact Mapper", blurb: "RAG over internal SOPs" },
  { key: "memo_drafter", label: "Memo Drafter", blurb: "Cited impact memo" },
  { key: "analyst_signoff", label: "Analyst Sign-off", blurb: "Human approves or rejects" },
];

function summarize(key, state) {
  if (!state) return null;
  switch (key) {
    case "watcher":
      return state.summary;
    case "applicability_screen":
      return `Applies: ${state.applies ? "Yes" : "No"} · ${state.confidence} confidence`;
    case "impact_mapper":
      if (state.error) return `Retrieval failed: ${state.error}`;
      if (state.affected_sops?.length) return `${state.affected_sops.length} SOP section(s) matched`;
      if (state.gap_found) return "No SOP covers this — flagged as a gap";
      return "Skipped — document not applicable";
    case "memo_drafter":
      return state.error ? `Drafting failed: ${state.error}` : "Memo drafted, pending sign-off";
    case "analyst_signoff":
      return state.decision ? `Decision: ${state.decision}` : "Waiting for a human decision";
    default:
      return null;
  }
}

function StatusIcon({ status }) {
  if (status === "running") return <span className="node-spinner" aria-label="running" />;
  if (status === "done") return <span className="node-icon node-icon--done">✓</span>;
  if (status === "awaiting") return <span className="node-icon node-icon--awaiting">⏸</span>;
  if (status === "error") return <span className="node-icon node-icon--error">!</span>;
  return <span className="node-icon node-icon--idle">○</span>;
}

const STATUS_LABEL = {
  idle: "Idle",
  running: "Running…",
  done: "Done",
  awaiting: "Awaiting decision",
  error: "Error",
};

export default function GraphView({ statuses }) {
  return (
    <div className="graph-view">
      {NODES.map((node, i) => {
        const entry = statuses[node.key] || { status: "idle" };
        const summary = summarize(node.key, entry.state);
        return (
          <div className="graph-node-wrap" key={node.key}>
            <div className={`graph-node graph-node--${entry.status}`}>
              <div className="graph-node__head">
                <span className="graph-node__num">{String(i + 1).padStart(2, "0")}</span>
                <StatusIcon status={entry.status} />
              </div>
              <div className="graph-node__label">{node.label}</div>
              <div className="graph-node__blurb">{node.blurb}</div>
              <div className="graph-node__status">{STATUS_LABEL[entry.status] || entry.status}</div>
              {summary && <div className="graph-node__summary">{summary}</div>}
            </div>
            {i < NODES.length - 1 && <div className="graph-arrow" aria-hidden="true" />}
          </div>
        );
      })}
    </div>
  );
}
