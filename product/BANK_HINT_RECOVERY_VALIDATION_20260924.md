# Bank hint recovery — live validation, 24 September 2026

Follow-up correction: the [25 September matcher validation](PAYMENT_MATCHER_VALIDATION_20260925.md)
found that one of the nine invoices described below as unpaid was incorrectly
partially matched to cashback through a booking-day/reference collision. That
allocation has been undone. The new matcher replay now shows seven paid invoices
and four open invoices; the original results below describe the earlier run.

## Result

The requested recovery chain passed against an isolated live Odoo database:
original emails → client-owned bank relationship blocker → simulated client
clarification → Luna `hint.bank` → automatic statement retry → native bank imports
→ `payments.updated` → native invoice reconciliation.

The broader check that every source transaction imports did **not** pass:
293 of 295 transactions were recorded; two were held by the duplicate guard.
Statement balance verification and unrelated invoice review items also remain open.
This is not a completed 2023 accounting or VAT review.

| Check | Before clarification | After corrected interpreter and clarification |
| --- | --- | --- |
| Statements waiting on company/account relationship | 8 | 0 |
| Bank statement mapping/import batches finalized | 0 | 8 |
| Native bank transaction lines | 0 | 293 |
| Posted invoices marked paid by Odoo | 0 | 2 |
| Bank account identities | None | Full source EUR IBAN and source USD account number |

Odoo reports `INV-230127` and `INV-230532` as paid, with zero residual.
There are 293 distinct native import keys. Resending the same clarification
Message-ID returned the existing job with `created: false`.

## Environment and evidence

- HTTP test orchestrator: `http://127.0.0.1:18087`.
- Fresh tenant: `tnt_4b029701ac10fc4c9284`; no existing database was cloned.
- Original introduction: `job_b4b12c47df654034a0ca`.
- Original document email: `job_34fe8ac71d4146b49b1d`.
- First clarification: `job_3a1d78c060ce450c9758` (misrouted hint; no bank writes).
- Clarification after interpreter correction: `job_be5a11645bc04acbbda7`.
- Agent image: `sha256:07a8cbcecad001764d1213749d86b7ebf24e71b1ac00f4a83e3ac8e83ccc6665`.
- Durable detailed evidence, replies and native before/after snapshots:
  `/srv/eisledger-jeff-test/tenants/tnt_4b029701ac10fc4c9284/workspace/internal/validation/bank-hint-recovery-20260924.json`.

Original introduction and document-message bodies were replayed, including the
three ZIP attachments and signed 2022 annual accounts. Only sender/message IDs
and mailbox transport were replaced for isolated routing. The clarification
explicitly confirmed that the Wise EUR/USD accounts shown under Alex Martin
are used for EXAMPLECO's bookkeeping, with personal expenses allocated separately.
Odoo, OCR/PDF extraction, model calls, workflow handlers and correspondence were live.
Outbound correspondence stayed in the HTTP test environment.

Both deployed environments were updated using `sh scripts/deploy.sh`; application
image parity was verified. The production mailbox orchestrator remained stopped.
No event bucket, client hint or Odoo record was manually changed in this tenant.

## Changes validated

- Waiting bank events subscribe to `hint.bank` and load source-validated hints
  using the **current execution run ID**. Their original event content/tags remain
  unchanged. All eight retained the document job's original run ID.
- The existing bank handler uses a source-bound Luna assessment for free-text
  relationship clarification. New `document.classified` events retain the current
  hint IDs, original quotations and relationship decision. No separate bank-hint
  accounting handler or confirmation event family was introduced.
- Mail interpretation now defines hint categories explicitly: account ownership,
  account holder and company-use clarifications are bank hints, even when they
  name a company. The first fresh clarification exposed the previous ambiguity:
  its useful confirmation was labelled `company`, leaving only a statement-count
  fragment as `bank`. That attempt correctly left bank imports blocked.
- Spaced IBANs are retained as complete source identifiers; their fragments are
  excluded from candidate selection. An earlier disposable run exposed selection
  of only the IBAN prefix. The final tenant contains the complete source IBAN.
- Currency coverage requests are deduplicated and batched within the native
  API's 32-request bound. This bounds each API request, not the number of bank rows
  or model calls allowed for a job.
- Shared model-process admission prevents independent interpreter queues from
  exhausting the worker's process limit. An earlier disposable run exposed this
  resource failure; the subsequent document replay completed without that failure.

Targeted unit regressions passed for event recovery, current-run hint scope,
personal-account abstention, source-bound decisions, full IBAN extraction, large
currency requests, mail interpretation, and existing bank/source-format behavior.

## Remaining findings

1. Two USD Q3 rows are held as `possible_duplicate_bank_transaction`. Their
   descriptions/dates repeat, but the PDF contains distinct transaction IDs
   `CARD-897964710` and `CARD-897961154`. The importer needs to carry the source
   movement identity through duplicate assessment, including refund/reversal
   cases. The completeness assertion deliberately remains recorded as failed.
2. Six statement verification events wait on `statement_source_balances_missing`.
   Another is blocked by `statement_balance_candidates_require_segmentation`;
   the statement containing the two held rows also requires row review. Imported
   movements were preserved and made available to invoice reconciliation.
3. Some invoices retain unrelated extraction, accounting/tax-treatment or missing
   evidence blockers. Nine posted invoices remain unpaid: five await other invoice
   posting for matching, and four have no supported matching payment. This test
   does not establish their final accounting treatment.

## Correspondence check

The initial reply addressed Alex in French and asked whether the supplied
accounts were company accounts or personal accounts containing company operations.
The final reply thanked him for confirming the Wise accounts and personal-expense
context, did not repeat that question, and accurately said complete recording and
reconciliation were still unfinished. It requested the remaining employee-count
and specific service/VAT facts. It did not expose an internal tenant ID or claim
that all statements, invoices or the annual review were complete.
