# Payment matching — live validation, 25 September 2026

## Result

Replayed the nine outstanding reconciliation events against the existing isolated
live test ledger. Odoo now reports **7 of 11 posted invoices paid, previously 2**.
No new attachments, bank imports or manually selected successful matches were used.

| Case | Observed result |
| --- | --- |
| Five explicit EUR invoice references previously confused with booking days 18/19 | All five reconciled; native residuals zero |
| Two USD payments referencing EUR invoices | Relationship recognized; native Odoo plan remains incomplete |
| INV-231668 | No sufficiently supported payment relationship; remains open |
| USD invoice reference `11` | No matching payment; remains open |
| Cashback dated 11 July | Earlier incorrect partial allocation undone; remains unmatched after replay |

The five newly paid references are INV-230405, INV-231228, INV-231098,
INV-230921 and INV-230777. INV-230127 and INV-230532 were already paid.
The two cross-currency references are INV-231526 and INV-231383: Odoo's native
plans retain suspense differences. They are internal reconciliation exceptions,
not missing payments. No exchange rate, fee, write-off or allocation was invented.

All 293 imported bank rows and their 293 distinct import keys remain intact.
The two source transactions previously held by duplicate detection are outside
this matcher change. This is not completion of the annual accounting review.

## General changes

- Separate payment reference, narration, booking date and bank transaction ID.
  Bare dates, years, card suffixes and transaction identifiers cannot stand in for
  numeric invoice references. Explicit and standalone numeric references remain valid.
- Retrieve candidates from references or counterparties, including cross-currency
  candidates. Amount alone does not establish a candidate.
- Verify every candidate's payment relationship with Jev. Uncertain assessments
  and recoverable Jev decision errors fall back to Luna with the complete target
  invoice, compact competing-invoice facts and source bank evidence.
- Require exact source quotations from Luna. Multiple payments and combined
  payments require their own relationship assessment. Confirm a combined payment
  before creating dependencies on other invoice posting.
- Leave conversions, residuals and accounting execution to native Odoo/OCA.
  Cross-currency execution requires verified rate coverage.

## Direct failure tests

38 focused JavaScript tests and 2 Python native-adapter tests passed. Six targeted
recovery/race/surplus tests also passed. Cases include date collisions, reference
prefixes, cashback, refunds, fees, advances, repeated vendor amounts, duplicate
payment representations, uncertain decisions, invalid evidence quotations,
Jev provider failure, instalments, batch dependencies and cross-currency coverage.

Unit tests used temporary registries and fake Odoo responses; the replay used
the dedicated live integration database. A broader recovery-suite run has three
unresolved failures outside the reconciliation paths (source-gap state and stored
account/tax-evidence assertions); this is not a claim that the whole suite passes.

## Live evidence

- Tenant: `tnt_4b029701ac10fc4c9284`.
- Database UUID: `928ce12a-b833-11f1-938b-220c3c6c7355`.
- Replay job: `job_07cfe6403711477eb1e9`; runtime: `job-ihv2y6`.
- 15 Jev payment assessments, no provider errors; 15 Luna fallbacks:
  7 supported payment decisions and 8 abstentions.
- Detailed native readbacks and model decisions:
  `/srv/eisledger-jeff-test/tenants/tnt_4b029701ac10fc4c9284/workspace/internal/validation/payment-matcher-replay-20260925.json`.
- Cashback correction before/after:
  `workspace/internal/validation/payment-matcher-cashback-repair-20260925.json`.

The standard operator replay API rescheduled the outstanding events; original
event envelopes were preserved. The only manual accounting correction was undoing
the demonstrated incorrect cashback allocation through Odoo's undo operation.
Production/test images were deployed together using `sh scripts/deploy.sh`, with
application and vault image parity verified. Production mailbox processing was
left stopped. Test correspondence remains in the HTTP test environment.

An initial replay did not schedule the events due to a utility invocation error.
The next replay exposed an oversized Jev packet; no reconciliations were written.
The successful replay follows a fix that retains the complete target invoice but
projects other invoices to their relevant facts, plus a tested recoverable-error
fallback to Luna.
