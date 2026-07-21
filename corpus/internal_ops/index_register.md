# Index Register — Fenwick Street Fund Management (fictional)

Fenwick Street Fund Management is a fictional mid-size ETF issuer, authored
for this project. It is not a real firm. All fund names, ISINs, and AUM
figures below are invented for the capstone build.

This register is the source of truth the applicability screen checks a
provider notice's stated scope against.

| Fund | Tracked index | ISIN (fictional) | AUM (fictional, GBP) | Inception |
|---|---|---|---|---|
| Fenwick FTSE 100 UCITS ETF | FTSE 100 | GB00FEN10001 | 1.8bn | 2014-03-11 |
| Fenwick FTSE 250 UCITS ETF | FTSE 250 | GB00FEN25002 | 640m | 2016-09-02 |
| Fenwick FTSE All-Share UCITS ETF | FTSE All-Share | GB00FENALS03 | 410m | 2019-01-22 |

## Notes for the applicability screen

- All three funds fall under the **FTSE UK Index Series** as defined in the
  provider's ground rules document (`corpus/provider_docs/`). A ground
  rules change to the FTSE UK Index Series as a whole (e.g. the free-float
  screen in Section 6) applies to all three funds, not just one.
- A notice scoped to a single index (e.g. "FTSE 100 only") applies to the
  Fenwick FTSE 100 UCITS ETF and, indirectly, to the Fenwick FTSE 250 UCITS
  ETF and Fenwick FTSE All-Share UCITS ETF only insofar as a company moves
  between those indices at review (see SOP-002).
- Fenwick Street does not track any non-UK FTSE Russell index. A notice
  scoped to, e.g., FTSE Global Equity Index Series or a non-UK country
  index is **out of scope** for this register and the applicability screen
  should say so rather than force a match.
