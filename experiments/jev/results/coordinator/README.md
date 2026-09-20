# Email accounting coordinator validation

The mail coordinator now invokes the shared invoice, POS, bank and payroll
executors, records their paths and blockers, exports supported native artifacts,
and supplies the existing Python correspondence/result-validation flow. Codex's
role is correspondence; it does not repeat accounting execution.

## Latest live evidence

`../../runs/coordinator-payroll-v12/payroll/coordinator/verification.json`
records successful live native payroll verification, followed by a fresh-process
replay with zero Jev calls and zero Odoo writes. The initial execution plus Python
verification took 50.48 seconds, excluding provisioning and source extraction.
It used 27 Jev requests and $0.033317424 reserved estimated spend, not billed cost.
Correspondence was mocked; no email, paid Codex job, filing or payment occurred.

The same directory retains the assembled model packets, responses, RPC audit,
registry, archived original sources, generated payroll artifacts, validated
Python result and verifier reads. The parent run's `tenant-lifecycle.json`
confirms deletion of its dedicated database environment, volume and workspace.

All v1–v12 probes retain their failures as well as successes. Their result-file
budgets total 190 requests and $0.225439956 reserved estimated spend. Every
retained lifecycle reports deletion. v10 exposed a native datetime transport
mismatch; canonicalizing the Odoo snapshot fixed it without weakening the
field-by-field verifier. v12 passed that verifier.

## Offline validation

- 185 Node tests passed across the coordinator, persistent runtime and shared
  accounting workflows.
- The full available Python suite passed (1,188 collected tests).
- `git diff --check` passed.

Tests include native invoice posting/attachment, later bank reconciliation,
restart reuse, uncertain-write quarantine, immutable artifact verification and
preventing a new body-only accounting request from inheriting an older case's
success. Final mail guards and shared bank-row admission received offline
validation after the first v12 execution; this report does not claim a new live
POS/international run for those changes.

## Boundaries

All five incoming payroll sources still had unresolved archive-period choices.
Native payroll artifacts used verified Odoo periods, but the email case was not
fully closed. Dedicated TVA/year-end preparation, general body-only accounting
instructions and posted-accounting correction paths remain explicit review
states. Shared executors retain their supported scope, not universal coverage.

An incomplete node with previous mutation intents is quarantined for
reconciliation. Completed-case zero-write replay demonstrates reuse, not complete
partial-effect recovery. TODO: durable operation-level reconciliation and
correction across uncertain dispatch/process failure. No deployment was made.

See `product/TENANT_WORKFLOW_MIGRATION.md` at the repository root for architecture
and configuration details.
