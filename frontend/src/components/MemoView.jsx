function isInternal(doc) {
  return doc.startsWith("SOP-") || doc.toLowerCase().includes("index register");
}

export default function MemoView({ memo }) {
  if (!memo) return null;

  const provider = (memo.citations || []).filter((c) => !isInternal(c.document));
  const internal = (memo.citations || []).filter((c) => isInternal(c.document));

  return (
    <div className="memo-view">
      {memo.error && <div className="memo-error">⚠ {memo.error}</div>}
      <p className="memo-summary">{memo.summary}</p>

      {memo.deadline && (
        <div className="memo-deadline">
          <span className="memo-deadline__tag">Deadline · parsed, not estimated</span>
          <p>{memo.deadline}</p>
        </div>
      )}

      {memo.citations?.length > 0 && (
        <div className="memo-citations">
          {provider.length > 0 && (
            <CitationGroup title="Provider document" citations={provider} tone="provider" />
          )}
          {internal.length > 0 && (
            <CitationGroup title="Internal SOPs" citations={internal} tone="internal" />
          )}
        </div>
      )}
    </div>
  );
}

function CitationGroup({ title, citations, tone }) {
  return (
    <div className="citation-group">
      <div className="citation-group__title">{title}</div>
      <ul>
        {citations.map((c, i) => (
          <li key={i}>
            <span className={`citation-source citation-source--${tone}`}>
              {c.document} · {c.locator}
            </span>
            <span className="citation-quote">{c.quote}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
