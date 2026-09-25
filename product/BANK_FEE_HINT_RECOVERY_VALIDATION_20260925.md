# Bank hints recover invoice payment differences — 2026-09-25

## Implemented flow

1. Invoice reconciliation establishes the commercial payment relationship.
2. If Odoo cannot finish a single-item plan, it emits
   `invoice.payment_difference` with the saved invoice, bank line, payable item,
   original relationship evidence and native plan.
3. The new step records the native difference and a specific client request.
   It subscribes to `hint.bank`; event content and original run tags are immutable.
4. A later email supplies a source-quoted bank hint. The step loads hints from
   the **current execution run**, independently of the invoice's original run.
5. Luna assesses applicability, full settlement and whether the **entire** native
   difference is explicitly confirmed as fees. It selects a supplied native
   expense account, without calculating amounts or an exchange rate.
6. Odoo rechecks the payable, fee account, company and unchanged native difference
   under locks. Its existing manual reconciliation methods classify the suspense
   line and recompute the plan. A fee settlement that fails to fully reconcile
   raises an error, rolling back that RPC transaction.
7. Native readback verifies the invoice residual and bank reconciliation. The
   outcome records the exact hint evidence and current-run provenance.

A generic statement that Wise charges fees does not authorize allocation.
An explicit FX/mixed explanation is retained as internal follow-up, rather than
repeating the same client question. This implementation automatically allocates
only a fully explained fee on one outgoing supplier-invoice payment. Other
allocation types and combinations remain pending.

## Live integration

Dedicated existing test tenant: `tnt_c87b823165ddb75a2b3a`.
Database UUID: `e8c7c1f4-b8b5-11f1-b2a4-96153bca6cc2`.
All accounting operations used live Odoo; Jev and Luna calls were live.
The production mailbox was not used.

The two original reconciliation events were explicitly replayed with the new
handler. They produced pending clarification successors before any fee allocation.
The first replay exposed a scalar-versus-array selected-item mismatch; it was
fixed and covered by a regression exercising the parent-to-successor transition.

An HTTP-injected **synthetic client clarification** stated both invoices were
fully settled and that the entire differences were Wise transfer fees, with no
FX component. This is test evidence, **not a factual conclusion about the real
client's payments**. Job: `job_20f2efb5653e4ef7b1b8` (succeeded).

| Invoice | Bank line | Native fee debit | Native account | Final invoice state |
| --- | --- | --- | --- | --- |
| INV-231383 | 127 | EUR 1.13 | 613330 Bank account charges and bank commissions | Posted, paid, residual 0 |
| INV-231526 | 126 | EUR 1.22 | 613330 Bank account charges and bank commissions | Posted, paid, residual 0 |

One current-run `hint.bank` explicitly covered both invoices. Both pending steps
consumed that hint and finalized. Paid invoices increased from 9 to 11; the ledger
still contains 13 posted invoices and 293 bank lines with 293 distinct import keys.
No fee or exchange amount was independently calculated by the runner.

Two additional live, read-only Luna checks used the saved settlement input:

- “Wise charges fees.” → `unresolved`, no account selected.
- Explicit full settlement with a mixed fee/conversion explanation →
  `other_explained`, no account selected; the handler keeps this internal.

## Correspondence handoff

The first successful job's draft incorrectly described these treatments as not
confirmed. The correspondence brief exposed posted record IDs but did not make
verified reconciliation results explicit. The snapshot and brief now expose
`verifiedReconciliations`, including invoice references, native outcomes and fee
allocations. New reconciliation outcomes also retain native settlement readback.
The correspondent is told to acknowledge these specific completions even when
other accounting work remains unresolved.

A separate correspondence-only redraft uses the persisted successful job and
updated snapshot; it does not replay accounting or send another email. The first
draft is preserved as failure evidence. The redraft correctly states:

> Les factures INV-231383 et INV-231526 sont maintenant rapprochées des paiements Wise, avec respectivement 1,13 € et 1,22 € affectés aux frais de virement.

## Verification and evidence

- 55 focused JS tests: source-bound hints, current-run isolation, wake-up,
  immutable saved match, fee selection guards, unsupported explanations,
  scalar selected-item handoff and correspondence snapshot outcomes.
- 23 native adapter and correspondence Python tests passed, with no live database in unit tests.
- Paired app/agent deployment through `scripts/deploy.sh`; running image parity
  verified. Native addon Python updated in the Jeff Odoo addon mount and loaded
  by restarting that Odoo service. No database schema migration was needed.
- Production Jeff mailbox orchestrator remains stopped as before the test.

Tenant workspace evidence:

- `internal/validation/bank-fee-hint-v2/before-clarification.json`
- `internal/validation/bank-fee-hint-v2/native-after.json`
- `internal/validation/bank-fee-hint-v2/negative-live-results.json`
- `internal/validation/bank-fee-hint-v2/redraft/`
- `internal/jev/job-DlbfgM/invoice-settlement-interpretation/`

The original email, hint events, RPC intent/results, native operation identities
and initial erroneous reply remain available for audit. This validation does not
claim completion of the other invoice, insurance or annual-accounting blockers.
