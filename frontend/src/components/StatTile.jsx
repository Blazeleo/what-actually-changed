// Big mono number + small-caps label, the one figure-tile pattern repeated
// across Overview/Watcher/Applicability/Impact. Reuses the impact-figure(s)
// classes MemoView already defined rather than inventing a parallel style.
export default function StatTile({ n, label }) {
  return (
    <div className="impact-figure">
      <span className="impact-figure__num">{n}</span>
      <span className="impact-figure__label">{label}</span>
    </div>
  );
}

export function StatTileRow({ tiles }) {
  if (!tiles?.length) return null;
  return (
    <div className="impact-figures">
      {tiles.map((t, i) => (
        <StatTile key={i} n={t.n} label={t.label} />
      ))}
    </div>
  );
}
