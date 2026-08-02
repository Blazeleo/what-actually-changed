import { Link } from "react-router-dom";
import { splitSummary } from "./MemoView.jsx";

// A read-only preview of the draft memo, shown alongside the Overview page
// rather than only reachable by navigating away - the analyst can see
// what's in it before committing to opening the full stage view (and the
// sign-off actions that live there).

const PREVIEW_CHARS = 320;

function previewText(memo) {
  const parts = splitSummary(memo.summary);
  const whatChanged = parts?.find((p) => p.label === "What changed")?.body;
  const text = (whatChanged || memo.summary || "").trim();
  if (text.length <= PREVIEW_CHARS) return text;
  const cut = text.slice(0, PREVIEW_CHARS);
  return cut.slice(0, cut.lastIndexOf(" ")) + " …";
}

export default function MemoPreview({ memo, applicability, finalDecision, awaiting }) {
  if (!memo) return null;

  const funds = applicability?.matched_funds?.length ?? 0;

  return (
    <Link to="/run/memo" className="memo-preview">
      <div className="memo-preview__head">
        <span className="citation-group__title">Draft memo</span>
        {finalDecision === "approved" && <span className="run-badge run-badge--approved">Approved</span>}
        {finalDecision === "rejected" && <span className="run-badge run-badge--rejected">Rejected</span>}
        {awaiting && !finalDecision && <span className="run-badge run-badge--pending">Pending sign-off</span>}
      </div>

      {memo.error && <p className="memo-preview__error">⚠ {memo.error}</p>}

      <p className="memo-preview__body">{previewText(memo)}</p>

      <div className="memo-preview__meta muted">
        {funds > 0 && <span>{funds} fund{funds === 1 ? "" : "s"} affected</span>}
        {memo.deadline && <span>· deadline stated</span>}
      </div>

      <span className="memo-preview__cta">Open full memo →</span>
    </Link>
  );
}
