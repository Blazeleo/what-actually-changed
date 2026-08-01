// What the analyst is actually approving, and where the decision goes next.
//
// The local sign-off used to be two bare buttons under the memo. That left the
// most consequential moment in the whole workflow - a human committing to an
// impact assessment - with no statement of what's being committed to or what
// happens after. This panel makes the decision legible: the facts on the memo,
// and the escalation path the decision routes into. The escalation copy mirrors
// what the SOPs themselves state (SOP-001 §3 and SOP-003 §2.6 both escalate to
// the Head of Index Operations), and is deliberate about the boundary the whole
// project rests on - approving drafts an action, it does not take one.

export default function SignoffSummary({ memo, applicability, impact }) {
  const claims = (memo?.citations || []).length;
  const funds = applicability?.matched_funds || [];
  const sopDocs = [...new Set((impact?.affected_sops || []).map((s) => s.document))];
  const deadline = memo?.deadline;

  const facts = [
    { n: claims, label: `claim${claims === 1 ? "" : "s"}, each cited` },
    { n: funds.length, label: `fund${funds.length === 1 ? "" : "s"} in scope` },
    sopDocs.length
      ? { n: sopDocs.length, label: `procedure${sopDocs.length === 1 ? "" : "s"} to update` }
      : { n: "—", label: "no SOP matched — a gap" },
    deadline ? { n: "1", label: "deadline to meet" } : { n: "—", label: "no deadline stated" },
  ];

  return (
    <div className="signoff-summary">
      <div className="citation-group__title">What you are approving</div>
      <p className="signoff-summary__lead">
        The agent drafts; you decide. Approving routes this memo onward for the SOP amendment —
        it does not change a fund, a basket, or a procedure by itself.
      </p>

      <div className="impact-figures signoff-summary__facts">
        {facts.map((f, i) => (
          <div className="impact-figure" key={i}>
            <span className="impact-figure__num">{f.n}</span>
            <span className="impact-figure__label">{f.label}</span>
          </div>
        ))}
      </div>

      <div className="escalation">
        <div className="escalation__head">
          <span className="escalation__title">Escalation path</span>
          <span className="escalation__owner">Owner · Head of Index Operations</span>
        </div>
        <ol className="escalation__steps">
          <li>You approve or reject this draft.</li>
          <li>Rejection returns the run with your reason and no downstream effect.</li>
          <li>
            On approval, the memo routes to the Head of Index Operations for the SOP amendment
            and any constituent flag.
          </li>
          <li>Anything the agent cannot evidence from the document is escalated, not inferred.</li>
        </ol>
      </div>
    </div>
  );
}
