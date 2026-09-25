# Invoice structure recovery — live validation (2026-09-25)

## Scope

The nine Actino postings absent from the previous Jev run, represented by eight
original attachments. Original message body and source bytes are retained in
`/srv/eisledger-test-library/accounting/actino-first-20260925/missing-nine/`.
No supplier names, references, expected monetary values or fixture paths occur
in the production recovery rules. Live runs use isolated test Odoo databases;
no existing client database is cloned. The production mailbox remains stopped.

## General changes

- A source-bound visual structure assessment identifies independent business
  obligations and their page boundaries. Each uses the existing recoverable
  counterparty, treatment, recording and posting stages.
- Expense receipts can enter purchase bookkeeping when the source and client's
  engagement support that relationship. A failed invoice hypothesis preserves
  the original non-invoice classification path.
- Lines retain their net/gross price basis. Amount-only lines retain absent
  source quantities, while their native accounting representation uses one
  amount line. Printed discounts remain explicit negative source lines.
- Odoo configures equivalent tax-inclusive/exclusive native taxes and calculates
  the amounts. Source header and line amounts are checked before/after posting.
  No independent financial calculations or one-cent exceptions were introduced.
- Original source images remain retained. EXIF normalization, OCR-based rotation
  selection and overlapping close-ups improve photographed-document inputs.
- Raster-only sources receive an independent Sol visual read without the first
  model's answer or OCR. This follows observed Luna digit/date transcription
  disagreements; syntactically valid quotations alone are not treated as proof
  of reading accuracy. Both readings are retained in private diagnostics.
- Supporting context excludes duplicated operational metadata. Business-document
  page text is retained when available, alongside source-bound visual excerpts.
- Accounting treatment receives the original client email. Company identity is
  an explicit mail interpretation field, subsequently verified by the existing
  STATEC handler; it is not assigned directly from a model assertion.

## Runs and evidence

### Initial integration tenant

- Tenant: `tnt_6eb2cb4e8bedcacc648c`
- Initial HTTP job: `job_ae931de5a4e24b7aaea2`
- Explicit accounting replays: `invoice-structure-v2`, `-v3`, `-v4`.
- These exposed citation-format errors, missing context, a frozen-event mutation,
  and differing visual date readings. Failed attempts remain in the event log.
- Native Nexus result after adapter recovery: posted, net 42.74, tax 7.26,
  gross 50.00. Odoo generated this directly from the printed gross price.
- An earlier erroneous Weezevent draft remains unposted in this diagnostic
  tenant. This tenant is not used as a clean success count.

### Clean integration tenant — recovery completed

- Tenant: `tnt_e6804223adaed0591715`
- HTTP job: `job_6d2e1fe40a7a46908cdd`
- The first mail interpretation omitted the company hint despite naming the
  company in its goal. No invoices were posted by that attempt.
- Explicit recovery `invoice-clean-recovery` reinterprets the unchanged original
  mail and runs the deployed accounting handlers with live models and live Odoo.
- All nine business invoices were extracted. Three were posted: Nexus 50.00,
  Weezevent 10.00 and Weezevent 7.50. A parking receipt draft retained the correct
  22 January date and 4.60 total, but attachment verification prevented posting.
- Remaining blockers included account/tax interpretation, a concurrent partner
  identity recheck, and Odoo resizing an original receipt upload. The latter is
  fixed by `image_no_postprocess` for original evidence attachment creation.
- A fresh HTTP replay will test the committed changes; the recovery result is
  not nine successful postings.

## Automated checks

Focused invoice/interpreter/engine tests passed (55 tests in one combined run),
and document preparation passed 12 tests. Additional synthetic checks cover
source page boundaries, amount-only lines, native gross input handling without
mutating events, signed discount notation, context size, and recovery of an
explicit client-company identity from an otherwise empty hint list.

Broader test execution exposed stale transport fixtures and expectations:
renamed payment relationship nodes, unified treatment evidence, internal source
gap ownership, generalized prompt wording, invalid image bytes, and FIFO queue
ordering. These fixtures were corrected without relaxing posting checks. Final
rerun results: **432 JavaScript tests passed** and **1,274 Python tests passed**
(one third-party Starlette deprecation warning).

### Committed fresh replay

- Implementation commit: `3eeb2e1`.
- Tenant: `tnt_58f47f9c146628e2286c`; job: `job_6dff6557897b4ce09e4c`.
- Original email and eight unchanged attachments submitted through HTTP intake.
- Agent image: `sha256:ea194783b13053b1b89dd4d5d8bfee447881585f7ffabfe0cb2d27a9b921f814`.
- Private request, response and run metadata: `missing-nine/live-3eeb2e1/`.
- Live job completed successfully as an orchestration job. Accounting result:
  **9 extracted, 5 posted, 4 blocked**. Posted: FIHCO 18.32, Weezevent 7.50
  and 10.00, Nexus 50.00, March parking 4.60. Blocked: SNCF account selection,
  Amazon towels account selection, Dropbox tax treatment, January parking
  jurisdiction. No attachment readback failure recurred.
- Orchestrator success does not mean the accounting request was completed.
  See `ACTINO_MAIN_TRACE_COMPARISON_20260925.md` for the log-level comparison.
