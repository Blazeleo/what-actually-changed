// A small bordered mono pointer back to a source location, e.g.
// "SOP-001 · 2.1 Free float". Used on stage pages that need a citation
// pointer without the full grouped CitationGroup layout MemoView uses.
export default function CitationChip({ document, locator }) {
  if (!document && !locator) return null;
  return (
    <span className="citation-chip">
      {document && <span className="citation-chip__doc">{document}</span>}
      {document && locator && <span className="citation-chip__sep">·</span>}
      {locator && <span className="citation-chip__locator">{locator}</span>}
    </span>
  );
}
