# Odoo-derived accounting workflows (experimental)

The opt-in [persistent document intake experiment](DOCUMENT_INTAKE.md) now runs
document classification, recoverable archive publication and readiness tracking
through the durable registry. It includes a synthetic demo and a real Vault
discovery test; production email routing is not switched to it.

The installed database is the source of field/relationship metadata and tenant
configuration. Pinned addon implementations and localization knowledge explain
method prerequisites, effects, evidence requirements and limitations. Neither a
schema nor a public method alone proves a complete business workflow exists.

## Implemented foundation

- `inventory.py`: AST inventory of local Odoo extensions, signatures, field
  definitions, constraints, call references and knowledge topics with source hashes.
  Optional read-only capture of **every installed model's field schema**, installed
  module versions and fresh synthetic tax/fiscal-position/journal configuration.
  Uses the existing manifest-owned disposable database and tenant-bound Odoo client.
- `catalog.mjs`: ten workflow families with 57 dependency nodes. Invoice/credit
  note, bank/reconciliation, payroll, payroll documents, authority evidence,
  periodic TVA, annual TVA, annual accounts, source-backed journal work and
  correspondence. Graph validation and binding to the existing verified scheduler.
  Operations declare their effects. Adapters must exist before execution; write
  adapters must have read-back verification. **These are branch contracts, not 57
  implemented business operations.**
- `coverage.mjs`: joins graph nodes to installed schemas and local source methods,
  inventories public methods without a branch, and exposes external prerequisites.
  Inherited methods without reviewed source remain marked as requiring review.
- `decision.mjs`: bounded text-only Jev packets with code-owned candidate keys,
  explicit unresolved choices, exact UTF-8 source spans and hashes. Selected values
  are copied by code and still require branch-specific relationship/coverage checks.
  No arithmetic, model-invented IDs, automatic confidence certification or dispatch.
- `scenarios.py`: hash-checked release of **one explicitly selected stage** from the
  nominated frozen pack. Returns only that client message and its attachments.
  Does not read private expectations or expose future messages/files. No acceptance
  runner is imported or invoked.

## Current evidence

`../runs/capability-inventory-v2/` contains source and installed snapshots, coverage,
and an offline release audit for all 56 client stages. Installed inspection found
65 modules and 406 models. Source inspection found 42 extended models and 11
knowledge topics. Snapshot v1 is retained; v2 extends fields_get to the entire
registry, including core models with no local extension.

Source is the worktree's pinned commit, while the disposable database uses the
already installed deployment. They are not assumed identical. No dirty main source
was copied, no image changed, no paid model called, no acceptance campaign launched.

## Scenario-to-workflow map

This table is control-plane planning evidence. It must not be inserted into a
scenario's Jev packet: it describes future events and evaluator concerns.

| Journey | Workflow families | Additional branches still needed |
| --- | --- | --- |
| Consulting | invoice, bank, journal evidence, TVA, annual accounts | partial/combined payments, reimbursement, deposit, equipment, accrual/prepayment, late credit and artifact invalidation |
| Retail | invoice, bank, journal evidence, TVA, annual accounts | POS/acquirer source identity, gross/fee/refund splits, cash transfers, inventory capability/valuation |
| Construction | invoice, bank, journal evidence, TVA, annual accounts | project/deposit/retention facts, special treatment evidence, cut-off/WIP, loan principal/interest, corrected bills |
| Payroll | payroll, authority evidence, payroll documents, bank, annual accounts | effective-dated amendments, per-employee blockers, period inputs, immutable corrections, settlement of liabilities |
| Takeover | journal evidence, invoice, bank, TVA, annual accounts | opening/import provenance, original-versus-import deduplication, open-item detail, comparative evidence, prior filing status |
| International | invoice, bank, journal evidence, TVA, annual accounts | customer-status evidence, fiscal positions, currencies/rates, native FX differences, cross-border reporting capability |
| Lending | journal evidence, bank, invoice, TVA, annual accounts | lender relationship, supplied schedules, accrued interest support, confirmations, maturity amendments |

The installed module list does not contain stock or a dedicated asset module.
That is a capability-discovery finding, not permission to implement valuation or
depreciation arithmetic externally. Likewise, the localization knowledge explicitly
does not claim a dedicated dividend/withholding generator. Preserve supported
source-backed work and route the precise missing calculation capability.

## Execution semantics to preserve

1. Every source is untrusted evidence. Original hashes and extraction spans follow
   every selected fact; labels and private expected outputs stay out of packets.
2. Resolve company role before choosing sales/purchase operations. An unrelated
   document is retained with a disposition, not forced into accounting.
3. Identity/deduplication includes company, counterparty and business reference;
   attachment hashes alone do not identify corrected or re-rendered documents.
4. Fetch complete, focused candidate sets. If the packet cannot fit or retrieval is
   incomplete, add a retrieval branch; never assert absence from a truncated page.
5. Tax code/rate existence does not establish applicability. Supply actual fiscal
   mappings and applicable meaning/effective-period evidence. The installed tax
   fields do not by themselves provide universal legal effective-date semantics.
6. Honor the client's scope: draft-only fixtures have no posting-supported fact.
   Internal posting is otherwise ordinary authorized accounting work; external
   filing/payment is not part of this lab.
7. Odoo owns calculation and validation. `prepare_maximally` can also finalize,
   post accounting and generate artifacts; it is not calculation-only. Native
   structured issues and review-package checks should be reused.
8. Failed/ambiguous writes require reconciliation, not replay. Future durable resume
   must invalidate affected descendants on corrected evidence, while preserving
   history and verifying record identity before any new effect.
9. At flow end, Sol receives completed records, verification evidence and unresolved
   branches with exact contexts/reasons. Model selection is not a verification fact.
   Do not convert configuration/implementation gaps into questions for the client.

## Validation

```
node --test experiments/jev/workflows/*.test.mjs experiments/jev/branching/*.test.mjs
python3 -m unittest discover -s experiments/jev/workflows -p 'test_*.py'
```

Tests use fake adapters and temporary files, never live Odoo. The discovery snapshot
is a separately authorized integration read, not a unit test. Full workflow adapters,
correction/resume semantics and end-to-end accounting acceptance remain unfinished;
the coverage file intentionally exposes that work instead of claiming universal
support from model discovery.

## Full-year execution lab

`year_execution.py` visits each selected synthetic journey in its own disposable
database, releases client stages in order, captures a complete ledger snapshot,
runs the separate private-expectation evaluator, and deletes the tenant. It does
not invoke an acceptance campaign. `year_execution_live.mjs` currently executes
the invoice adapter and source-backed bank-row adapter; other document families
remain explicit execution gaps. Visiting every stage is not a complete accounting
pass. The earlier focused payroll adapter is not yet a multi-employee year adapter.

`document_form.mjs` separates physical document form from economic topic before
dispatching a source previously routed to another domain. An asset purchase can
therefore enter the invoice branch while retaining its deferred asset work. The
decision sees original source text and hashes, not expected labels or the prior
domain label. `invoice_context.mjs` selects from all supplied context candidates
in bounded batches. Invoice verification checks the exact account, taxes,
quantity, price, description and relationships before and after posting, as well
as source-to-native totals.

`bank_rows.mjs` maps columns and explicit header currency from CSV or delimited
PDF-extracted text. It preserves exact source spans, checks scoped duplicates,
fetches posted open items after invoices have been handled, and invokes native
reconciliation only for a supported single-item selection. Unmatched rows retain
their original amount and need allocation; split settlements, foreign-currency
rate evidence, and ledger opening entries require more branches.
Odoo owns all reconciliation arithmetic.

`bank_statement.mjs` selects source opening/closing balances, creates a native
statement, and compares Odoo's computed closing balance after row import. Signed
source literals remain signed; missing or unsupported balance representations
stay unresolved. A matching statement balance is not proof of a correct ledger
opening entry or counterpart allocation.

Bank identity is a separate dependency: `bank_identity.mjs` selects an exact
source account identifier and confirms the holder, then resolves or creates a
tenant-owned bank record and journal with read-back checks. A generic EUR journal
is not identity evidence. A CSV lacking account/holder evidence remains unresolved
until a source-linking branch can establish its relationship to a statement.
The company field on a bank record is readonly and derived from its holder;
queries therefore bind the exact company partner as well as the allowed company.
See the installed field inventory and upstream
[bank contract](https://github.com/odoo/odoo/blob/17.0/odoo/addons/base/models/res_bank.py).

Jev decisions use separately audited retries: at most seven attempts, waits of
1/2/4/8/16/30 seconds (or a supported server Retry-After), and request deadlines
of 30/45/60 seconds. Failed attempts retain estimated cost reservations; confirmed
responses settle at reported cost. The cumulative lab ceiling is $15. Exhausted
decisions become unresolved; unrelated documents can continue. Authentication,
billing, budget and audit-invariant failures stop the run. Odoo mutations are
never automatically retried.

`evaluation/batch_report.py` summarizes sealed scenario results, native bank
reconciliation flags, unresolved branches, retry costs and tenant deletion. Its
record comparisons are deliberately narrower than complete accounting acceptance.

The bank evaluator binds source-pack account aliases to exact account headers in
hash-checked retained source text. It does not assume an account-number prefix.
This separates same-reference transfer legs on different accounts. Older snapshots
without account identity remain explicitly unverified on that dimension. Final
statement comparisons use the sealed snapshot, so later native changes cannot
leave an earlier balance-verification result silently stale.

### POS receipt branch (2026-09-18)

`document_form.mjs` recognizes individual `pos_receipt` sources, and both the
single-document runner and stage-ordered runner dispatch them to `pos.mjs`.
The branch asks actual Jev for primary document form, tender, supporting tender
evidence, and economic origin (resale / production / service / unresolved).
It reuses the source-backed line/account/tax contract in `invoice.mjs`, checks
that installed Odoo exposes `out_receipt`, and records a native sales receipt.
An explicit anonymous customer designation is accepted without inventing a legal
identity. Invoice and receipt references are checked together for possible
repeat revenue; summary, refund and settlement documents cannot enter this sale
operation. Acquirer charges in supporting evidence do not become receipt lines.

This is **sale recording and tender classification**, not complete POS execution.
`completePos` remains false and `paymentStatus` unresolved. Cash/card settlement,
processor fee entries, refunds, inventory effects and terminal/session handling
remain separate dependencies. The existing bank candidate query now includes
native receipts, but POS fee/split settlement has not been live-verified here.

See `../runs/pos-probe-v1/README.md` for staged probes, initial failures, source
readbacks, the explicit native-receipt versus invoice oracle mismatch, and cleanup.
No fixture dates, tender schedules, amounts, account IDs or tax IDs are encoded in
this branch; they come from supplied source documents and actual Odoo candidates.

### External card settlement and shared reconciliation (2026-09-18)

`settlement.mjs` maps an acquirer advice and bank statement to an existing posted
sale (native invoice or receipt). Its first supported shape is one positive bank
credit in company currency, one sale, and one explicitly stated processor fee.
Jev chooses exact advice spans, bank columns/row, an actual sale ID and an expense
account retrieved through the installed chart hierarchy. Code constructs native
statement-line journal items from original gross/net/fee literals. Odoo alone
validates balance, posts, and reconciles. No balancing difference is calculated.
Fee VAT must not be invented: the demonstrated source has no separate fee VAT;
the fee is recorded gross without an input-VAT claim, with that limitation retained.

`reconcile.mjs` is shared with the ordinary bank/invoice branch. It validates
company/account/partner/currency relationships, invokes native ledger-item
reconciliation, then distinguishes partial balances from a full shared native
reconciliation. A bank display flag alone no longer establishes full completion.
Fully matched replay is read-only; settlement duplicates require the same source
identity and an exact native split readback. No mutation is inside Jev retries.

`run_settlement_probe.py` enables this bounded experiment through the existing
single-sale runner. Automatic multi-document/year scheduling of acquirer advice,
multiple receipts per batch, chargebacks, FX and tax-aware fee allocation are not
yet implemented. The incoming till may be Odoo or any other POS; our ledger does
not operate that till and does not create fictitious POS sessions.

See `../runs/pos-settlement-v3/README.md` for the successful native write,
reconciliation, duplicate replay, independent snapshot checks and earlier failures.


### Evidence-triggered POS dependencies

`evidence_dependencies.mjs` tracks tenant-scoped pending facts and previously
attempted evidence signatures. Signatures include source hash, extracted-text
hash and routing kind, independent of arrival order. Claims prevent repeated
work for unchanged evidence; serialized claims and outcomes are retained in the
batch audit. A claim left running after interruption requires review/recovery;
it is not automatically redispatched.

`pos_batch_live.mjs` registers unknown payment methods on verified posted sales.
At each stage, changed supporting evidence wakes those pending decisions through
`pos_resume.mjs`. Retrieval conservatively considers available supporting sources
within the isolated tenant; it does not guess relevance from amounts or filenames.
The existing focused-context selector and actual Jev then determine applicability.
The retry has no Odoo write interface and cannot recreate a sale. Only an explicit
tender with a supplied supporting document unlocks the payment branch. Changed
sale form or economic origin records `needs_review` and blocks settlement.
Existing settled receipts remain skipped; native settlement duplicate checks
remain authoritative before writes.

Scope: the generic dependency queue is wired to unresolved POS tender decisions.
It does not yet invalidate every previously resolved decision, resume unposted
sales, implement cash payments, or resume an entire batch after process restart.
No guessed payment facts or fixture-specific rules are introduced. Offline tests
cover delayed evidence, duplicate/reordered arrival, changed extraction/routing,
tenant separation, missing evidence and conflicts with posted sale facts.


### Cash receipt and deposit branch

`cash_settlement.mjs` supports one full cash sale receipt and an explicit paired
same-currency cash-to-bank deposit. Actual Jev selects the cashbook/bank roles,
columns, source rows, shared deposit reference and cash-account identity. Code
checks source references, signs, original amounts and native relationships;
Odoo owns balancing and reconciliation. It posts a cash receipt against the
sale receivable, a cash outflow against the company's configured transfer
account, and a bank credit against that same transfer account. Native
reconciliation clears the sale and transfer items separately. It does not create
revenue or tax on the deposit. Missing transfer configuration stays unresolved.

`cash_sources.mjs` retrieves the cashbook by the sale reference, asks for its
explicit deposit reference, and retrieves the matching bank statement. Pending
cash settlement is retried on later stages by the batch runner. `cash` mode in
`run_settlement_probe.py` exercises posting and zero-write duplicate replay in
an owned disposable tenant; `evaluation/cash_probe.py` checks the sealed state.

This branch does not certify opening/closing cash balances, allocate grouped or
partial payments, calculate fees, or infer missing movements. These remain
separate supported-shape/configuration/evidence decisions.


### POS exceptional-shape routing

`pos_routes.mjs` declares versioned branch contracts and routes validated Jev
choices deterministically. Classification must name a supplied evidence ID.
Unsupported execution is distinct from missing client evidence. An unknown
payment method alone does not prevent the ordinary sale route: it remains a
separate dependency. Multiple exceptional shapes route to a composed-plan
requirement rather than silently picking one. `posFlow` gates ordinary sale
posting through this router; exceptional shapes cannot create a normal sale.

`fixtures/pos-branches-v1` extends the lab with 18 authored extracted-text cases.
`pos_routes_live.mjs` runs actual Jev without reading evaluator expectations;
`evaluation/pos_routes.py` scores separately. The new exceptional routes are
routing contracts. Native exceptional executors are now available for the explicit
operation shapes described below.
The full-year staged intake is not yet a universal dispatcher for all new document
kinds. The existing POS sale entrypoint is gated; staged source discovery and
intake coverage for every new document kind remains subsequent work.


### Native POS exceptional operations (2026-09-18)

`pos_exception_flow.mjs` connects the POS route to source mapping and native
execution. `pos_operation_inputs.mjs` gives actual Jev exact extracted-text spans
and tenant-scoped candidates. `pos_exception_executor.mjs` builds operations;
`pos_native.mjs` uses Odoo's public reversal wizard, posting and reconciliation
methods. Odoo owns taxes, rounding, balances and exchange differences. Account
choices are retained per tenant/source and revalidated during duplicate replay.

Supported shapes include split/partial collections, grouped remittances with
explicit fees, reserve withholding/release, full paid/unpaid refunds, single-line
quantity-based partial returns, customer-liability chargebacks, approved cash
shortages/overages, retained float, grouped deposits, and explicit FX allocations.
A chargeback can finish its supported posting while leaving the dispute open.

Sources must contain the required explicit component table and identifiers.
Multi-line partial returns, credit-note netting and FX mixed with fees/reserves
still require further plans. Arbitrary compound routes are not automatically
executable. Missing source allocation/quantity or unsupported layout is a review
state, not a reason to calculate or invent it. The batch intake is not a universal
dispatcher for all new document kinds. Production integration is not enabled.

The authored `fixtures/pos-execution-v1` and `fixtures/pos-partial-refunds-v1`
packs use synthetic pre-operation state. Private expectations are read only by
post-run evaluators. `run_pos_executors.py` provisions an owned disposable tenant,
retains native snapshots and removes its database/workspace in cleanup. Normal
offline tests use mocked RPC only. No retained client database is a template.

Evidence: `runs/pos-executors-v3` has 14 completed operations, two intended
zero-write gaps and 133 passing native-state assertions. The separate
`runs/pos-partial-refunds-v1` tests two partial returns through the actual POS
entrypoint with 25 passing assertions. Every completed replay made zero writes.
These are explicit synthetic shapes, not certification of every POS variation.
