# SOP-002: Quarterly Index Review Processing

**Owner:** Index Operations
**Applies to:** All Fenwick Street funds tracking the FTSE UK Index Series
**Last reviewed:** 2025-11-03 (fictional)

## 1. Purpose

Defines the operational steps Fenwick Street takes when FTSE Russell
publishes quarterly (March, June, September, December) review results for
the FTSE UK Index Series. This SOP is procedural only: it does not cover
trade execution strategy or sizing, which sit with the trading desk under a
separate mandate outside Index Operations' scope.

## 2. Steps

1. **On publication of provider review results** (typically the Wednesday
   after the review data cut-off): Index Operations retrieves the official
   constituent change notice and confirms it matches the index register
   (`corpus/internal_ops/index_register.md`) for each affected fund.
2. **Basket update**: Index Operations updates the creation/redemption
   basket file for each affected fund to reflect additions and deletions,
   per the effective date stated in the notice (changes to FTSE 100/FTSE
   250 constituents are effective from the close of business on the
   specified Friday, live from the following Monday).
3. **Authorized Participant (AP) notification**: Operations notifies
   registered APs of the updated basket composition ahead of the effective
   date, per the fund's standard AP communication protocol.
4. **Custodian notification**: Operations notifies the fund custodian /
   administrator of constituent changes so registrar and settlement records
   stay aligned.
5. **Fact sheet and register update**: Fund fact sheets and the internal
   index register are updated to reflect new constituents post-effective
   date.
6. **Sign-off**: Head of Index Operations signs off that steps 1–5 are
   complete within 2 business days of the effective date. Sign-off is
   logged, not verbal.

## 3. Out of scope for this SOP

This SOP does not cover: rebalance flow estimation, expected trading
volumes, or any assessment of price impact. Those are trading-desk
functions and are explicitly outside Index Operations' remit and outside
what this SOP — or any tool supporting it — should produce.
