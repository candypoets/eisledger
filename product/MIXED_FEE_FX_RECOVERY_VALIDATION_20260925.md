# Mixed fee/FX clarification recovery — 2026-09-25

## Implemented path

An existing `invoice.payment_difference` keeps its immutable invoice/payment pair.
A current-run `hint.bank` supplies source-bound full-settlement clarification.
Luna copies explicit fee and FX amount literals and ISO currencies, identifies
FX gain/loss, and selects distinct native accounts. The runner only converts
numeric representations for transport; it performs no accounting arithmetic.

Odoo validates company/accounts/rate coverage, converts source amounts through
native currency methods, inserts the fee through the OCA reconciliation UI path,
and recomputes the remaining suspense. The explicit FX component must agree with
that native remainder. A savepoint rolls back inconsistent allocations. Full
payable settlement and bank reconciliation are checked before commit and on RPC
readback. The completed event exposes both native components to correspondence.

Vague mixed explanations remain client questions. Contradictory breakdowns request
the transfer receipt. This path handles one outgoing supplier invoice; FX-only,
partial settlements, missing applicable accounts and broader allocations remain
explicit unsupported work. The model does not infer a split from a small balance.

## Live validation

Fresh tenant: `tnt_42fd47afed4d75c4f8ab`.
Fresh database: `acct_tnt_42fd47afed4d75c4f8ab`.
No existing client database was used as a template.

Five explicitly synthetic bills/payments used the earlier case's source-sized
inputs: EUR 389.76 bill, USD 428.49 bank debit, 2023-12-19. Odoo acquired historical
rate evidence and produced EUR 390.89 bank value / EUR 1.13 unresolved difference.
The clarification amounts below are synthetic test evidence, not assertions
about the actual Wise payments.

The focused test runs real Luna mail interpretation, persisted `hint.bank`
events, current-run dependency wakes, real Luna settlement interpretation and
live Odoo RPC. It starts at the existing payment-difference blocker; it does not
repeat document intake, triage or SMTP delivery.

| Scenario | Result |
| --- | --- |
| Fee EUR 0.50 + FX loss EUR 0.63 | Paid, zero residual; separate fee and FX-loss lines |
| Entire difference confirmed as fees | Paid, zero residual; EUR 1.13 fee line |
| Fee EUR 2.00 offset by FX gain EUR 0.87 | Paid, zero residual; separate fee and FX-gain lines |
| Fee EUR 0.50 + FX loss EUR 0.90 | `settlement_breakdown_inconsistent`; original journal lines unchanged |
| “Fees and conversion costs,” no breakdown | Pending client clarification; no allocation |
| Repeat successful native reconciliation | `already_reconciled`; unchanged journal lines |

Accounts selected in the live chart: `613330` bank fees, `656200` FX losses—other,
`756200` FX gains—other. Affiliated-undertaking FX defaults were not used for the
unrelated synthetic supplier. Final readback verified posted bank entries, no
suspense in successful cases, exactly five bills and five bank rows, three paid
bills and two unpaid bills. No external email was sent by this test.

Two interpreter defects were exposed and corrected during this validation:

- Expected unpaid/unreconciled status was treated as conflicting evidence. The
  prompt now distinguishes pre-recovery state from client settlement evidence and
  leaves numerical consistency entirely to Odoo. The replay reached Odoo's
  explicit inconsistent-breakdown rejection and verified rollback.
- A response described the fee account correctly but returned null in its ID
  field. Validation prevented posting. One bounded correction attempt now gives
  structural validation feedback; invalid output still cannot reach allocation.

## Regression checks and deployment

- 30 JavaScript tests passed: payment differences, bank-hint recovery and payment
  reconciliation failures. Includes source literal/account checks, immutable
  dependency wake, inconsistent evidence, correspondence outcome and bounded retry.
- 24 Python tests passed: native matcher/allocation checks and correspondence.
- Native addon installed on the Jeff Odoo mount; Odoo service restarted.
- Paired deployment via `scripts/deploy.sh` verified orchestrator/test and vault
  image parity. Agent image: `sha256:e9511a6964cbf9b0f65e18452d6dae5bef7f98c2feb822e720294c2cbb1d53cc`.
- Jeff production mailbox orchestrator remains stopped as before this test.

Durable evidence in this tenant's workspace:
`internal/validation/mixed-fx/`: `fixtures.json`, `results.json` (initial run,
including failures), `retry-results.json`, `native-final.json`, live model inputs/
outputs, RPC audit logs, scenario scripts and regression logs. The event registry
retains original envelopes, clarification evidence, failures and corrected retries.
