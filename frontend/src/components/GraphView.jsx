const NODES = [
  { key: "watcher", label: "Watcher" },
  { key: "applicability_screen", label: "Applicability Screen" },
  { key: "impact_mapper", label: "Impact Mapper" },
  { key: "memo_drafter", label: "Memo Drafter" },
  { key: "analyst_signoff", label: "Analyst Sign-off" },
];

function summarize(key, state) {
  if (!state) return null;
  switch (key) {
    case "watcher":
      return state.summary;
    case "applicability_screen":
      return `Applies: ${state.applies ? "Yes" : "No"} (${state.confidence} confidence)`;
    case "impact_mapper":
      return state.gap_found
        ? "No SOP match found (gap)"
        : `${state.affected_sops?.length ?? 0} SOP match(es) retrieved`;
    case "memo_drafter":
      return state.error ? `Drafting failed: ${state.error}` : "Memo drafted";
    case "analyst_signoff":
      return state.decision ? `Decision: ${state.decision}` : "Awaiting analyst decision";
    default:
      return null;
  }
}

export default function GraphView({ statuses }) {
  return (
    <div className="graph-view">
      {NODES.map((node, i) => {
        const entry = statuses[node.key] || { status: "idle" };
        return (
          <div className="graph-node-wrap" key={node.key}>
            <div className={`graph-node graph-node--${entry.status}`}>
              <div className="graph-node__label">{node.label}</div>
              <div className="graph-node__status">{entry.status}</div>
              {entry.state && (
                <div className="graph-node__summary">{summarize(node.key, entry.state)}</div>
              )}
            </div>
            {i < NODES.length - 1 && <div className="graph-arrow">→</div>}
          </div>
        );
      })}
    </div>
  );
}
