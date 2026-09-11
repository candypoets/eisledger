# Eisledger architecture and data ownership

This document describes the source implementation. The PRD defines product scope;
a source change or passing test does not establish that the running deployment has
been updated.

## System flow

Email adapter → authenticated intake → tenant job → temporary accounting worker
→ Odoo records and workspace artifacts → verified preparation result → durable
reply and Vault publication.

Only one accounting job may run for a tenant. Odoo remains the accounting ledger;
the workspace holds source evidence and reports. SQLite manages tenant routing,
job execution, communication, access and preparation/handoff records. The agent
has administrator-equivalent access inside its isolated tenant database, but no
external filing/payment credentials.

## Ownership map

| Information | Owner | Other representations |
| --- | --- | --- |
| Posted entries, accounts, employees, payslips, calculations | Tenant Odoo database | Read-only Vault views |
| Immutable Odoo calculation/export versions | Odoo addon models | Artifact references identify model, ID and optional payload hash |
| Raw email and original attachments | Preserved tenant/control files | SQLite metadata indexes them |
| Evidence-backed intake/company facts | Workspace company/profile.json | Used before configuring Odoo, or for fields not installed there |
| Configured company name, VAT, registry number, address, current fiscal year end | Installed res.company fields | Vault company view; email headings read that same published view |
| VAT filing regime and financial periods | Odoo company regime and annual-account records | Vault company and summary views; supporting evidence in workspace |
| Tenant primary email, routing, provisioning identity | SQLite tenants/routing tables | Worker job envelope |
| SQLite tenants.legal_name | Original enrollment/bootstrap label | Fallback before a company name is available; never a competing accounting master |
| Job execution and delivery status | SQLite | API responses and audit trail |
| Scoped filing preparation assessment | Canonical preparation contract, retained in SQLite versions | Immutable evidence package and derived Vault filing view |
| Professional handoff intake | SQLite filing_handoff_requests | Live owner context and as-of Vault hint |
| External review/submission evidence supplied by the client | Attributed preparation external_evidence | Preserved source references; not professional workflow authorization |
| Client display | Vault publication | Disposable/rebuildable derived data |

The agent should reconcile new company evidence with Odoo configuration as part of
ordinary accounting work. The publisher does not overwrite source evidence or
silently configure Odoo. For an installed Odoo field, an explicitly empty value
stays empty rather than falling back to conflicting intake information. Unavailable
Odoo fields use retained intake facts. Financial history is never inferred by
projecting today's year-end setting backwards.

## Control schema and migrations

The authoritative schema history is under src/eisledger/migrations:

1. 001_baseline.sql adopts the preceding unversioned schema, or creates it for a
   fresh database.
2. 002_outbound_deliveries.sql merges the three former outbound queues into
   outbound_deliveries and removes the old tables.

Store initialization applies numbered migrations under BEGIN IMMEDIATE. The
schema_migrations table records version, filename, SHA-256 and application time.
Applied files are immutable; edited migrations or a database newer than the
application are rejected. Pending migrations and their version records commit
together; any SQL/integrity failure rolls them back.

The mail migration retains IDs, Message-IDs, exact raw paths, attempt counts,
delivery errors, timestamps and purpose-specific relationships. Conflicting IDs
or Message-IDs fail the migration rather than silently discarding a message.
Raw email files are not rewritten. Existing jobs, evidence and filing snapshots
are not reinterpreted.

outbound_deliveries has purpose accounting/verification/vault. Accounting mail
references its tenant/job; verification mail its challenge; Vault mail its
tenant/link. These relationships are constrained. One transactional claim method
and one delivery loop handle all purposes. Accounting replies are eligible only
after the originating job succeeds. Challenge rotation, Vault-link supersession
and notification behavior remain purpose-specific business operations.

## Agent result and preparation contract

src/eisledger/contracts.py owns the typed models. Generate the checked-in worker
schema with:

    .venv/bin/python scripts/generate_result_schema.py

Validate it with --check. The agent image build checks it after installing the
application. Structural validation uses those same models; cross-record payroll
verification and other semantic checks remain explicit runtime operations.

Result schema version 2 has:
- schema_version, status, reply and summary;
- filing_preparations, with exact period/scope, checks, blockers and artifacts;
- each artifact's path, SHA-256, generator/version, role and originating Odoo
  references where available;
- separate external_evidence observations under the relevant preparation.

There is no parallel filing_artifacts list. Local generation/validation belongs
to the preparation and its evidenced checks. External review/validation/submission
observations require attribution and preserved hashed evidence, and cannot grant
payment, signature, professional approval or submission authority.

Odoo calculation snapshots are not replaced by generic preparation records:
they remain the source of accounting truth. Generic preparation versions freeze
the evidence assessed for a particular scope/period, including original bytes
outside the agent-writable workspace. The handoff record binds to that exact
version. New assessments cannot silently rebind an existing human request.

Every accounting job, including payroll and mixed accounting requests, uses one
agent-authored client reply. Payroll case IDs, issues and review-package references
remain in summary for the existing dedicated verifier. Successful verification
does not rewrite the reply or impose Odoo's request wording. The agent explains
missing inputs and supported outcomes together. Verification failures are recorded
as review exceptions and add a notice to the reply without suppressing the other
accounting updates. Filing-package failures follow the same communication rule.
Runtime failures queue a technical-problem reply while retaining the failed job
for diagnosis. Accounting success is never a prerequisite for a client email.
 A verified payroll review package need not be
duplicated as a generic preparation merely to satisfy the top-level readiness
status. Declaration assessments still use the shared preparation contract.

Historical job results retain their original schema as audit records. They are not
rewritten into guessed preparation periods or evidence hashes. New workers emit v2.

## Vault publication

The client-facing name is Ledger. Its gateway reads prepared views; it never
runs an accounting agent or queries Odoo during browsing.

All generated views and accounting downloads now live beneath:

    vault-public/subjects/<subject>/current/views/<publication>/

The current/manifest.json file points to one complete publication (format 6).
It is atomically replaced only after writing all generated JSON/CSV files. Books,
Payroll, company, summary and account detail no longer point to overwritten
reports/accounting files. A failed publication leaves all preceding views intact.
The immediately preceding publication is retained for readers crossing the switch.

Original archive/report documents stay in their tenant workspace and are served
only through indexed, digest-checked references. A changed source document becomes
unavailable until republished; it is not silently served under its old digest.
Frozen filing packages retain their separate immutable bytes and public download
copies. These serve an audit/access boundary, not a second mutable accounting model.

Startup migrates existing format-5 and older version-pointer publications without
Odoo reads or agent runs. It freezes their generated views into format 6, verifies
legacy pointer/download digests, preserves old timestamps and retains a
pre-migration manifest. The gateway supports only the current format; legacy
parsing is confined to the migration module. Original evidence and old workspace
exports are retained, but fixed reports/accounting exports are no longer updated.

Publication is an as-of extraction, not a transaction spanning all Odoo models.
Concurrent external edits to Odoo may require a subsequent publication.

## Rollout and verification

These changes alter durable SQLite and Vault formats and the worker protocol.
Before rollout, retain backups of both environments' durable state and drain
existing jobs so no old worker returns a v1 result to the updated orchestrator.
Use sh scripts/deploy.sh from the repository root for production/test image parity.
Do not manually upgrade one side or run old application code on a migrated database.
Rollback requires matching application images and the pre-migration state backup.

Tests use temporary workspaces and mock Odoo. Regression coverage includes queue
history retention, transactional migration failure, concurrent queue claims,
publication failure after partial writes, both legacy Vault formats, unchanged
publication timestamps, company-source conflicts and generated-schema parity.
No live tenant databases, external mail, authority operations or deployment are
needed to validate this refactor.

## Code reading order

- service.py: intake and process_job orchestration.
- store.py and migrations/: control state and transactional operations.
- runtime.py and agent_runner.py: worker execution and result verification.
- contracts.py and filing_preparation.py: preparation structure and evidence storage.
- filing_handoff.py: owner intake, independent of professional completion.
- company.py: field selection and ownership.
- vault.py, vault_migrations.py, vault_gateway.py: publication, migration, serving.
- vault_ui.py: client page rendering.
- odoo_addons/: actual accounting model extensions and calculation/export tools.


Financial summaries derive periods, account classifications and posted balances
from Odoo. The former workspace financial-summary policy is no longer read.
Published figures describe recorded ledger activity; document completeness and
review concerns are separate. See VAULT_FINANCIAL_SUMMARY_API.md for calculation
semantics and the remaining native income-tax classification limitation.


The company VAT regime is owned by Odoo
`res.company.l10n_lu_vat_filing_regime` in the shared eCDF base addon.
Odoo 17 Community account does not supply a native periodicity field. Supported
values are unknown (Needs confirmation), annual_only, quarterly and monthly.
The required field initializes to unknown on new companies and module upgrade;
it never guesses quarterly or imports an unverified workspace value.
The accounting agent must resolve this during company setup and VAT work from
attributable evidence, or record an exception and request confirmation while
continuing unaffected work.

Periodic and annual TVA creation use the selected company's regime when no
explicit declaration regime is supplied. Unknown gives no declaration default;
annual_only gives no periodic default. Explicit historical regimes are preserved.
The Vault reads the Odoo setting; profile.json no longer owns VAT frequency.
Deploying code alone does not populate evidenced regimes for existing clients:
the base and TVA addons must be upgraded, and the agent must establish the setting
from each client's records. No client database was changed during development.


Payroll case setup uses the Odoo `ensure_period_cases` adapter to create/resume
fully linked regular period cases before attempting calculation. It returns
configuration conflicts as agent work and preserves existing run/case source
identity across later emails. Generic error wording does not establish that a
client document is missing. After investigating retained evidence, the agent can
append a precise missing-fact observation with `record_missing_fact`, and later
append its resolution with `resolve_missing_fact`. These reuse existing immutable
case attempts and issues; no additional company master or payroll ledger is added.
The execution contract and examples are in the Odoo payroll skill reference.
