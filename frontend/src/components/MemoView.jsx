export default function MemoView({ memo }) {
  if (!memo) return null;

  return (
    <div className="memo-view">
      {memo.error && <div className="memo-error">⚠ {memo.error}</div>}
      <p className="memo-summary">{memo.summary}</p>

      {memo.deadline && (
        <div className="memo-deadline">
          <strong>Deadline (extracted, not estimated):</strong>
          <p>{memo.deadline}</p>
        </div>
      )}

      {memo.citations?.length > 0 && (
        <div className="memo-citations">
          <strong>Citations</strong>
          <ul>
            {memo.citations.map((c, i) => (
              <li key={i}>
                <span className="citation-source">
                  [{c.document} | {c.locator}]
                </span>{" "}
                {c.quote}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
