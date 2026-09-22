# Tenant event execution

Python invokes `run.mjs` with trusted tenant configuration. The outer
**coordinator** owns verified email intake, accounts, isolated workspaces and
outbound delivery. The **JS runner** in `engine.mjs` supervises accounting and
vault loops through `packages/workflow-runtime/events.mjs`, then dispatches the
final Codex correspondence handler outside both loops.

All Codex calls inside accounting and vault handlers use `gpt-5.6-luna`.
The final email-drafting handler uses `gpt-5.6-sol`. Existing Jev decisions
remain on Jev; account and tax interpretation fallbacks share the Luna provider
in `account_interpreter.mjs`, including in the live scenario harness.

## Durable contract

Every event has `{id, timestamp, kind, content, dependencies, tags}`. All fields
are immutable, including broad dependency-kind names and creation `tags.run_id`.
Corrected information creates another event. The subscription view is a faithful,
read-only projection of dependencies; parking never changes subscriptions.
Tags may identify an older resolved event and the actual evidence used through
`resolved_event_id` and `unblocked_by`. A broad wake alone proves no resolution.
Creation ancestry, wake subscriptions and economic operation identity are distinct.

Handlers call `ctx.enqueue`, `ctx.finalize`, `ctx.park(reason, details)` and
`ctx.fail(reason, diagnostics)` directly. Successors and parent finalization commit
atomically. Successors enter ordinary kind dispatch; handlers do not execute
children recursively. Outputs belong in successor content, never handler returns.
Terminal kinds enter finalized immediately. Durable side-effect evidence can also
be committed with a park/failure. Unexpected exceptions and missing dispositions
become failed attempts; internal diagnostics stay in the account audit.

Pending (`replayable`), failed and finalized buckets survive later emails and
sessions. Finalization signals subscribed kinds. Claim-time watermarks preserve
notifications arriving during execution; re-parking creates no signal. Bounded
async dispatch counts handlers through awaited bucket operations. The tenant job
lock excludes competing execution. Fixed-point checks and settlement insertion
share a transaction with intake ordering. Dispatch/handoff budgets produce an
incomplete run, never a settlement assertion.

## Kind catalog

`event_catalog.mjs` and its imported catalogs are authoritative (105 kinds). Principal paths:

Document-period tasks subscribe at creation to the relevant extraction and payroll/opening kinds. They verify retained date occurrences and publish immutable period outcomes used by vault facets. They do not move originals or change dependencies. Reference-only documents need no mandatory fiscal-period task; broad wakes are never treated as date evidence.

```text
email.received -> email.routed / email.spam
              -> email.evidence_import / email.accounting_requested
              -> document.received -> document.classified -> document.archived
                                                         -> document.review_required
                                                         -> document.period_required -> document.period_resolved
                                                         -> accounting admission

invoice / credit_note:
  received -> extracted -> counterparty_resolved -> treatment_selected -> recorded
           -> source_verified                           recorded -> posted / draft_approved
  posted / source_verified -> reconciliation -> reconciled

pos_receipt.received -> pos_receipt.classified -> shared invoice stages above
  -> pos_receipt.settlement -> pos_settlement.sources_selected
  -> pos_settlement.planned -> pos_settlement.recorded -> pos_settlement.completed
pos_exception.received -> classified -> mapped -> recorded -> reconciled -> completed

bank_statement.received -> mapped -> imported -> completed
                                  -> payments.updated (one batch, no reconciliation)

currency_rates.requested -> currency_rates.updated -> subscribed invoice/bank work
  successful acquisition also wakes other pending acquisition requests
opening_balance.received -> opening_balance.recorded
workforce.evidence_received -> workforce.evidence_recorded -> report input replay
administrative_correspondence.received -> administrative_correspondence.interpreted
                                      -> administrative_correspondence.action_required

payroll register -> payroll.employee_period_requested (per employee/month)
payroll_inputs.received -> payroll.identity_resolved -> payroll.employee_recorded
  -> payroll.configuration_resolved -> payroll.input_requested (one native input at a time)
  -> payroll.posting_configuration_requested -> payroll.period_requested
  -> payroll.payslip_requested -> payroll.preparation_requested
  -> payroll.review_package_requested -> payroll.prepared
  register scope completion -> payroll.register_routed

accounting fixed point -> accounting.settled
  -> vault.unmatched_review -> bank.unmatched_finding
  -> vault.plan -> vault.scope_requested -> vault.scope_resolved
                -> vault.report_requested -> vault.report_computed
                -> vault.report_export -> vault.artifact_published
                -> vault.payroll_export -> vault.artifact_published
  -> vault.ledger_work_required -> accounting events -> accounting fixed point
vault fixed point -> vault.settled
outside both loops: correspondence.requested -> correspondence.drafted
```

Payroll input/preparation successors reference a finalized immutable checkpoint
owner instead of copying its evidence and native metadata into every event.
Reference checks preserve case, document and source-hash identity. Legacy events
with embedded checkpoints remain readable; no existing envelope is rewritten.

Company-information documents are classified and archived for context consumers.
The classified `expense_receipt` route currently lacks accounting admission; it
must not be interpreted as completed receipt accounting.

The graph abbreviates conditional routes. Original evidence is saved in the
accounting loop. Invoice/POS handlers own matching against bank lines as candidate
data. Bank import never reconciles or creates replayable reconciliation events
per line. The vault review publishes one current unmatched finding with native
IDs and source details; immutable historical findings remain but do not keep
resolved client requests alive. Unmatched lines can be fees/transfers or other
items, not necessarily missing invoices.

The vault prepares relevant requested/due/stale artifacts, deduplicated by native
identity and ledger fingerprint. Native ledger changes needed for preparation
return through accounting events before affected publication. Handoffs are finite
and budgeted. Native report/localization gaps remain explicit internal failures;
no substitute calculations are fabricated. Payroll files export from verified
native preparations in the vault phase.

The final correspondence handler directly reads buckets, tags, attempts and
available artifacts. It persists a draft artifact and finalizes; the outer
coordinator sends it. Drafting failure can retry without rerunning completed
accounting. Spam/no-reply policy and the distinction between client-owned missing
facts and internal execution failures remain enforced.

## Adapters, recovery and migration

`accounting/` supplies extraction, classification, validation and Odoo helpers.
Production payroll/POS stages use the JS runner, without a nested workflow
scheduler. Odoo owns calculations, rates, rounding and report totals. Durable
mutation intents, exact read-back and recovery predicates guard externally
committed writes; unsupported recovery remains an internal exception. Mock tests
do not establish live treatment or crash-recovery coverage for every operation.

The SDK adapter uses the package lock's pinned dependencies. Provider credentials
are outside evidence. `run.mjs` verifies tenant Odoo identity; decision retries
never blindly repeat mutations. Dossiers retain source/audit links, not a second
scheduler. Historical case/node runtime remains for legacy compatibility and tests.

`legacy_projection.mjs` converts old case/node state once: completed accounting
becomes finalized admission and outcome events carrying legacy output in content;
classification is copied to `document.classified.content.classification`. Unknown
intermediate inputs are not invented. Admitted unexecuted work becomes ready;
backlogs retain fixed dependencies and legacy provenance. Old result columns are
migration data, not a handler-result API.

```sh
node --experimental-sqlite --test packages/tenant-workflows/*.test.mjs
```

See [migration and historical validation](../../product/TENANT_WORKFLOW_MIGRATION.md).
This architecture change does not deploy, merge or establish new live coverage.
