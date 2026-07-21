# Provider document sources

Log every public document fetched here: what it is, exact URL, and the date
fetched. This file is the paper trail for the "publicly available documents
only" claim in the README — keep it accurate.

| File | Description | URL | Fetched |
|---|---|---|---|
| `ftse-uk-index-series-ground-rules-v17.1-2026-04.pdf` | Current FTSE UK Index Series Ground Rules, v17.1, April 2026 | https://www.lseg.com/content/dam/ftse-russell/en_us/documents/ground-rules/ftse-uk-index-series-ground-rules.pdf | 2026-07-19 |
| `ftse-uk-index-series-ground-rules-v15.2-2021-12.pdf` | Historical FTSE UK Index Series Ground Rules, v15.2, December 2021 (effective March 2022 quarterly review) — the "before" version for the free-float methodology change | https://www.lseg.com/content/dam/ftse-russell/en_us/documents/ground-rules/ftse-uk-index-series-ground-rules-mar-22.pdf | 2026-07-19 |
| `ftse-uk-index-series-history-of-ground-rule-updates.pdf` | FTSE UK Index Series changelog of Ground Rule updates, dated entries back to pre-2005, updated June 2026. Used to date/verify the free-float methodology change below and as ground-truth source for eval labels. | https://www.lseg.com/content/dam/ftse-russell/en_us/documents/ground-rules/ftse-uk-index-series-history-of-ground-rule-updates.pdf | 2026-07-19 |
| `review-notice-2026-index-review-faq-update.pdf` | Real FTSE Russell index notice (19 January 2026): "FTSE UK Index Series - 2026 Index Review FAQ - Update" | https://research.ftserussell.com/products/index-notices/home/getnotice/?id=2618444 | 2026-07-19 |
| `quarterly-review-march-2026-press-release.html` | Real FTSE UK Index Series quarterly review results, March 2026 (constituent adds/deletes for FTSE 100 / FTSE 250) | https://www.lseg.com/en/media-centre/press-releases/ftse-russell/2026/ftse-uk-index-series-review-march-2026 | 2026-07-19 |
| `ftse-china-a50-ground-rule-update-2019-02-22.pdf` | Real FTSE China A50 Index ground rule update (22 Feb 2019) — a genuinely out-of-scope index (Fenwick Street tracks no non-UK FTSE Russell index), used as the negative/"doesn't apply" case in the eval test set | https://research.ftserussell.com/products/index-notices/home/getmethodology?id=2591961 | 2026-07-20 |
| `ftse-uk-foreign-ownership-restrictions-and-headroom.pdf` | FTSE UK Index Series Foreign Ownership Restrictions and Minimum Foreign Headroom Requirement, v2.0, April 2026 — the policy doc the main ground rules point to rather than inline; used to source the methodology glossary (`corpus/reference/methodology_glossary.md`) | https://www.lseg.com/content/dam/ftse-russell/en_us/documents/policy-documents/ftse-uk-index-series-foreign-ownership-restrictions-and-minimum-foreign-headroom-requirement.pdf | 2026-07-21 |

## Verified real methodology change (for diff logic + eval test set)

**Free-float minimum alignment for non-UK incorporated companies.**

- **Before** (v15.2, Dec 2021, rules 5.1.2/5.1.3 and 6.4.A): UK-incorporated companies required a
  minimum free float of **10%**; non-UK-incorporated companies required **25%**.
- **After** (v17.1, Apr 2026, rule 6.4.A): single **10%** minimum free float requirement, no longer
  split by incorporation.
- **Dated in the change-history doc**: consultation opened January 2026, confirmed March 2026,
  effective from the **June 2026 quarterly review** (all UK and non-UK companies with ≥10% free
  float and on the FTSE UK Monitored List as of 2 June 2026 become eligible).
- This is a real, citable, non-fabricated change — use it as the first labeled test case in
  `evals/test_set/`: the "correct" applicability answer is that it affects the free-float
  eligibility screen for any tracked FTSE UK Index Series index, and the internal SOP it should
  touch is whatever the fictional firm's eligibility-screening SOP says about free float.
