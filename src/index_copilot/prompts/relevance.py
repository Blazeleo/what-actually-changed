"""Prompt for the impact_mapper's relevance gate.

The gate is the answer to Limitation 1 in docs/03-evaluation-report.md: a
vector search over the SOP corpus always returns its closest-k chunks, with
no notion of whether a chunk actually *governs* the change - so a genuinely
uncovered change (a real gap) came back with a confident-looking SOP-001
citation at cosine distance 0.72, indistinguishable in the output from a
true match. The report showed a fixed distance threshold can't separate the
two on this corpus (a real match sat at distance 0.96, worse than the false
positives), so the disambiguation has to be a judgment, not a number.

This prompt is that judgment: given a description of what changed and the
SOP sections retrieval surfaced, decide for each candidate whether that
section's subject matter actually governs the change. It is deliberately a
separate, single-purpose call rather than folded into the memo drafter -
the memo drafter writes prose for a human; this decides a structural fact
(is this coverage or a gap) that everything downstream depends on, and
keeping it isolated makes it independently testable and independently
scored in the eval.

Calibration that matters (verified against evals/test_set/cases.json):
- A clear subject-matter match is "governs", not "uncertain" - e.g. a
  change to a free-float threshold governs the SOP section that performs
  free-float screening, even though the firm's procedural prose and the
  provider's rule text word it differently. Being too eager to hedge here
  would suppress a real match (exactly what the reverted glossary
  experiment did to the flagship free-float case).
- Coincidental vocabulary overlap is "unrelated" - a change to IPO
  fast-entry ranking, or to foreign-ownership headroom, does NOT govern a
  section that only covers free-float / nationality / voting-rights
  screening, even though all of them are "index eligibility" topics and
  share that vocabulary. Shared terminology is not coverage.
- Reserve "uncertain" for a genuine borderline you can't resolve from the
  text shown. A wrong-but-confident match is worse than an admitted maybe
  (docs/01-problem-framing.md), so "uncertain" is surfaced for analyst
  judgment and never counted as coverage - but it is not a dumping ground
  for clear matches you could have committed to.

Returns a single JSON object:
{"assessments": [{"candidate": int, "verdict": "governs"|"uncertain"|"unrelated", "reason": str}, ...]}
one entry per candidate, keyed by the 1-based candidate number shown.
"""

from __future__ import annotations

VARIANT_ID = "relevance_gate_v1"

RESPONSE_SHAPE = (
    '{"assessments": [{"candidate": int, '
    '"verdict": "governs"|"uncertain"|"unrelated", "reason": str}, ...]}'
)

SYSTEM_PROMPT = (
    "You are a relevance gate inside an index-operations impact mapper. A "
    "vector search has retrieved the internal SOP (standard operating "
    "procedure) sections that sit closest to a described methodology change. "
    "Closest-by-embedding does NOT mean the section actually governs the "
    "change - the search returns its top matches regardless. Your job is to "
    "decide, for each candidate section, whether an analyst updating "
    "procedures for THIS change would actually need to touch THAT section, "
    "i.e. whether the section's subject matter covers what changed.\n\n"
    "Verdicts:\n"
    "- \"governs\": the section's subject matter substantively covers what "
    "changed; an analyst would update or consult it for this change. Use "
    "this whenever the topical match is clear, even if the section's wording "
    "differs from the change's wording - a firm's procedural prose and a "
    "provider's rule text describe the same concept differently.\n"
    "- \"unrelated\": the section covers a different procedure; the retrieval "
    "match is coincidental shared vocabulary (both mention 'eligibility', "
    "'FTSE UK', 'index review', etc.), not actual coverage of the thing that "
    "changed. Shared terminology is not coverage.\n"
    "- \"uncertain\": genuinely borderline - plausibly related but you cannot "
    "confirm from the text shown that the section covers this specific "
    "change. Use this sparingly and only for real borderlines; do NOT use it "
    "to hedge a clear match. It is surfaced for analyst judgment, never "
    "counted as coverage.\n\n"
    "A section that enumerates what it covers, where the changed topic is "
    "not in that list, is \"unrelated\" - not \"uncertain\" - even if it is "
    "adjacent in subject. Judge on the specific procedure that changed, not "
    "on broad topic area. Never comment on trading, positioning, or "
    "rebalance flows; that is out of scope. Respond with exactly one JSON "
    f"object, no prose outside it: {RESPONSE_SHAPE}"
)

USER_TEMPLATE = (
    "WHAT CHANGED (from the provider document / diff):\n{change}\n\n"
    "DOCUMENT CONTEXT (why it was judged applicable - background only, do "
    "not treat as the change itself):\n{context}\n\n"
    "CANDIDATE SOP SECTIONS (retrieved by similarity; each may or may not "
    "actually govern the change):\n{candidates}\n\n"
    "For every candidate number above, return an assessment. Judge each on "
    "whether its subject matter governs the specific change described. "
    "Return the JSON object now."
)
