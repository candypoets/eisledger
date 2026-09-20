# OCA bank reconciliation, Odoo 17

Source: https://github.com/OCA/account-reconcile, commit
`173323527152df38be428de1397bcf56e5bcd9ca` (retrieved 2026-09-18).

Vendored modules:

- `account_reconcile_model_oca` 17.0.1.0.4, LGPL-3: native rule matching.
- `account_reconcile_oca` 17.0.1.5.29, AGPL-3: native bank-line execution.
- `account_statement_base` 17.0.1.6.0, LGPL-3.

`base_sparse_field` is supplied by Odoo 17. Upstream file hashes are in
`OCA_RECONCILE_SOURCE_SHA256.json`; repository license is retained separately.

## Local patch and integration

There is one two-line local change in upstream
`account_reconcile_oca/models/account_bank_statement_line.py`: its `create`
hook accepts the `eisledger_defer_oca_import_rules` context flag, returning
immediately after native creation. All other vendored files are unmodified.
This bypasses the upstream import hook, which applies suggested candidates
without checking the match's `auto_reconcile` eligibility and references `self`
instead of the individual record for some values in its creation loop.

The separate `eisledger_bank_reconcile` addon replaces that hook with guarded
rule execution. It exposes `eisledger_apply_reconcile_rules` and
`eisledger_reconcile_selected` for explicit RPC use. They check write access,
lock the bank row and candidate accounting items, reuse already-reconciled effects and use OCA's native
preparation and accounting methods. No accounting arithmetic is implemented
in the JavaScript workflow or this adapter.

A company-scoped default rule selects unique native reference candidates,
requires the same currency and disables payment tolerance. Reference/label
matching is enabled; the relative-to-today invoice age cutoff is disabled so
historical imports remain eligible. Load the company chart before installing
these default rules: chart replacement can delete company reconciliation models. OCA reference
matching is token-based: this is not a guarantee of exact full-string business
identity. Existing company rules retain their native meaning and ordering.
The default rule is noupdate; operators can change or disable it. There are no
automatic fee/writeoff defaults or fixture account IDs.

The lab imports with `eisledger_defer_rules=True`, verifies original source
inputs, then explicitly executes rules. An unresolved row retains its native
rule/candidate provenance in the audit before Jev fallback. Rule errors stop
execution; they do not trigger fallback or repeat a possibly committed effect.
Existing non-suspense allocations require review rather than replacement.
The Jev fallback applies a selected native receivable/payable item to the same
bank row; it never creates a replacement movement.

Bootstrap source installs/upgrades `eisledger_bank_reconcile` and dependencies.
Serving Odoo must have identical addon code before upgrading a database.
This worktree change does not deploy or upgrade any shared database/image.
Only an isolated disposable integration database is used for installation tests.

## Validation

Offline routing: `node --test experiments/jev/workflows/bank_rows.test.mjs`.
Dedicated integration: `python3 experiments/jev/workflows/run_native_bank_rules_probe.py`.
The latter creates an isolated internal Docker network and temporary PostgreSQL
container, installs into a new database from scratch, executes synthetic native
operations, and removes its containers/network in `finally`. It never connects
to the shared Odoo instance. Evidence is retained in
`experiments/jev/runs/native-bank-rules-v1/`. No model calls are made by that probe.

## Parallel lab execution

The year runner defaults to 32 transactions, bounded by eight in-flight Odoo RPCs.
Bank configuration uses a short company lock after source identity selection;
imports use a short per-journal lock for native move numbering. Separate business
movements no longer share a global bank lock. Duplicate business identities and
source statements have their own in-process keys. Rows within a statement and independent statements both overlap, sharing a
32-row task budget. Source results retain row order; totals are checked after
all admitted rows drain. The one-active-job-per-tenant rule
still applies; in-process identity locks do not claim cross-job crash durability.

Candidate `account.move.line` rows are locked in ID order before reconciliation.
Odoo's repeatable-read conflicts are retried by its native RPC transaction service,
not by blindly repeating dispatched client mutations. A stale candidate is left
unresolved. Stage-level statement continuity is reread after the bank tasks finish.
See `experiments/jev/runs/native-bank-parallel-v1/` for the synthetic concurrency
probe, conflict retry, zero-additional-posting replay and cleanup evidence.

## Exact business-reference matching (17.0.1.1.0)

The explicit Eisledger RPC rule path now sets a context flag that substitutes
complete business-reference retrieval for OCA's numeric-token retrieval. The
normal OCA UI path remains unchanged. Matching uses `payment_ref` and current
posted company receivable/payable items, preserves case/punctuation/leading
zeros, and rejects matches inside a longer identifier. Multiple references or
multiple eligible items remain unresolved. Company, currency, partner and sign
relationships are checked; OCA still evaluates amounts and constructs/reconciles
the native plan. No accounting arithmetic is added. Matched narrative byte spans
and candidate IDs are included in retained rule outcomes.

New imports use `eisledger_import_key`, a dedicated non-copying field with a
journal-scoped uniqueness constraint. The workflow does not put that key in
`ref`. Existing legacy imports with only `ref` are not silently rewritten: they
will require explicit identity migration/review when replayed. Existing deleted
lab databases do not need migration; no shared database has been upgraded.

See `experiments/jev/runs/native-bank-reference-v1/` for native identifier/ambiguity
checks and the offline retained-source retrieval comparison. That comparison
measures reference retrieval only, not historical accounting completion.
