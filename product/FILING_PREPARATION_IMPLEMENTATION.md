# Step 4 — filing preparation package integration

**2026-09-09 update:** [Permissive handoff intake](VAULT_FILING_HANDOFF_IMPLEMENTATION.md)
supersedes the historical frontend gate below. `prepared_for_human_review` is removed;
drafts and incomplete cases may start handoff. Mandate/payment completion remains
disabled. The rest of this document describes the original preparation implementation.

Implemented locally, 2026-09-08. No deployment, client agent run, email, provider
activation or authority submission authorized/performed by this change.

## What changes on an email run

The orchestrator injects `preparation_context` (current date/as_of in
Europe/Luxembourg) and up to 100 most recent prior preparation assessments into the
job. Date is a consideration trigger, not evidence that a period is complete. The
agent instructions require examining applicable pending periods after the email's
immediate work and invoking existing supported generators instead of stopping at
bookkeeping or a narrative reply. No timer or scheduled container startup is added.

New agent output schema requires `filing_preparations` (empty only when no applicable
case was evaluated). Each item contains kind/scope, exact inclusive dates or explicit
unknown dates, calendar/fiscal basis, original/correction/draft purpose, trigger,
preparation state, blockers, seven evidenced checks, and generated artifact metadata.
Old stored/mock results without this field remain readable but establish no readiness.
Payroll case, issue and package references trigger ledger verification directly.
Prepared payroll assessments require immutable package evidence. Whole-job status
does not imply that every payroll case is ready or waiting for client documents.

`prepared` requires period/scope/completeness/reconciliation/treatment/prior-filing/
generation checks with evidence, no source blockers, an actual review PDF and the
applicable declaration export/schema. It is an agent preparation assessment, not a
professional decision or independently certified accounting conclusion. Existing
payroll expert-package verification remains in place; no new pre-certification gate
limits tenant accounting preparation.

After the agent returns, the orchestrator verifies bounded tenant-relative paths,
non-symlink evidence, exact checksums and basic artifact signatures/XML parsing. It
preserves output bytes under operator-owned `control/filing-packages/<tenant>/<version>`
and stores versions/current pointers in SQLite. Private check evidence and the exact
company-profile snapshot are preserved alongside the outputs; neither is exposed
as a public download merely because it is referenced in a check. A company-context
change also invalidates current readiness. An unchanged assessed package reuses
its version; revised content or assessments produce a new immutable version. Missing
or altered files downgrade the affected case instead of making it ready.

An omitted prior case becomes stale on the next completed preparation assessment.
Published readiness is an as-of statement; source changes detected on publication
also make it stale. No continuous Odoo watcher or guarantee of freshness after a
manual external ledger edit is claimed. Future review requests must revalidate source
revisions through the professional case service before any approval/submission.

## Frontend contract

`GET /vault/filings`, existing owner-session authentication and tenant manifest
boundary. Manifest `views.filings` refers to the versioned publication's JSON;
schema_version 1. Existing manifest version 5 receives this additive optional view.
Old publications without this view return unavailable through the existing missing-
view behavior; clients must not infer empty/ready from that absence.

Envelope: `schema_version`, `generated_at`, `status` (`available` or `not_assessed`),
`cases`. Case fields:

- `id`, `version_id`: opaque tenant-bound identifiers.
- `kind`, `scope`, `date_from`, `date_to`, `period_basis`, `purpose`,
  `correction_reference`: exact prepared work, not archive year or assumed frequency.
- `state`: preparing/needs_input/prepared/unsupported/not_applicable/stale.
- `prepared_for_human_review`: true only for an intact, currently assessed prepared
  package. It is NOT permission to submit or proof of review.
- `assessment_basis: agent_preparation_with_verified_artifacts`, `assessed_at`.
- `simulation`: whether the company profile explicitly enables simulation. Simulated
  readiness remains distinguishable and never permits real authority submission.
- `blockers`: client-safe code/message list. Unknown period is not guessed.
- `artifacts`: role, filename, MIME, SHA-256 and authorized download handle. Existing
  `/vault/downloads/{handle}` serves frozen files; paths and private check evidence
  are not exposed in the JSON. Different tenants cannot resolve these handles.
- `review_state: not_requested`, `submission_state: not_tracked`,
  `review_request_available: false`; `allowed_actions` contains only `view_package`
  when files exist. No checkout, mandate-signing or human-service action is enabled.

Frontend can display a preparation card and its exact documents/blockers. Do not add
an actionable Review and submit button until the separate case-service command,
mandate/entitlement/consent gates and professional workflow are implemented. Private
evidence and generator details remain in the stored preparation version/job for that
later professional API; this does not implement its entire case model.

## Generator capabilities and limits

Annual TVA uses the [restored exporter](history/ANNUAL_TVA_RESTORATION.md), source
`l10n_lu_ecdf` 17.0.9.0.0, over authoritative Odoo accounting results and evidenced
supplementary inputs. This supersedes the native-reporting-only retirement guidance.
Base `account`, `l10n_lu` and `l10n_lu_ecdf_base` suffice; Enterprise
`account_reports`/`l10n_lu_reports` are not required. The separate annual-accounts
generator and archived immutable evidence remain preserved.

Verify serving source, installed database versions, fields, actions and runtime
dependencies before generation. Source restoration is not deployment. Application
deployment alone does not align Odoo addon artifacts or upgrade tenant databases.

| Scope | Source generator path and limits |
| --- | --- |
| Quarterly TVA | `lu.vat.declaration`, explicit `filing_frequency='quarterly'`, TVA_DECT/model 1, exact calendar quarter in 2023–2026; compute → XML → local checks → matching immutable review PDF |
| Monthly TVA | `lu.vat.declaration`, explicit `filing_frequency='monthly'`, TVA_DECM/model 1, exact calendar month in 2023–2026; independently pinned monthly profile and matching immutable XML/PDF; quarterly remains the default |
| Annual TVA | `lu.annual.vat.declaration.action_compute`/`action_prepare`/`action_generate_pdf`; full-calendar-year TVA_DECA and annual-only TVA_DECAS, 2023–2026. Map posted Odoo amounts or evidenced manual fields, add sourced supplements, reconcile exactly 12 months/4 quarters where applicable, and retain matching immutable XML/PDF |
| Annual financial statements | `lu.annual.accounts.action_prepare_xml_package` for supported standard-PCN abbreviated balance/P&L and standard MappingTable XML, with matching versioned review PDF; annual accounts 17.0.3.0.0 compute/validate and all three statement PDFs use the same official frozen snapshot; PDF bytes/hashes cache in `annual_statement_pdfs` |
| Payroll documents | Existing independent payroll generator/package methods, exact supported document kind and period; payslip delivery distinct from authority declarations |
| Unsupported or unavailable scope | Missing deployed exporter capability, partial/future periods or unsupported form structures are scoped blockers. Cash activity splits absent from recognized tags require evidenced supplements; never substitute accrual balances, another form or invented inputs |

Review PDFs are not automatically official upload forms. Annual statement PDFs alone
do not establish a complete LBR deposit, corporate approval or company-tax package.
The [base-alignment fixes](history/ODOO_BASE_ALIGNMENT_FIXES.md) extend the operator contract:

- Periodic TVA preserves native VAT amounts/signs and tax-exigibility selection.
  Nonzero bases require explicit VAT, including zero. `accounting_regime` is an
  evidenced accrual/cash sales choice; purchase-only cash tax does not determine it.
  The supported expression parser rejects unsupported/ambiguous definitions.
- Annual accounts 17.0.3.0.0 compute, validation, XML, combined PDF and three
  statement PDFs share the official frozen snapshot. `annual_statement_pdfs` caches
  the individual artifacts; historical versions remain unchanged.
- Native prior P&L carry is presentation-only. Posted earnings movements require
  `earnings_evidence_json` origin/purpose/kind/reference linked to source evidence.
  Only eligible evidenced closing moves may be excluded through `closing_move_ids`;
  actual appropriations remain. Current/comparative-period appropriations need an
  evidenced pre-allocation source, never false prior-year classification.
- Comparative dates use Odoo's fiscal-year helper, including leap days. Supply
  `previous_period_start`/`previous_period_end` for nonstandard/historically changed
  periods. EUR company ledgers are required; existing Odoo company-currency balances
  handle foreign-currency transactions.

Final [alignment validation](history/ODOO_BASE_ALIGNMENT_VALIDATION_20260908.md): combined
Odoo fresh install and upgrade each passed 100 tests. The implementation report
records 205 focused and 860 full host tests; platform's separate focused selection
passed 201. Five real packages/eleven PDFs matched 289 XML numeric/choice fields
and 6,696 PDF rows with zero mismatches and verified hashes/schema. All 53 captured
immutable versions and three legacy statement PDFs remained unchanged. Unrelated
pre-existing missing filestore attachments are explicitly excluded, not recovered.
The private accepted TVA comparison retained 58 matching fields/choices with the
original untouched. Temporary HTTP is stopped. Current-year appropriation cases
still require evidenced pre-allocation inputs; never guess earnings origins or
accounting amounts. These results establish neither deployment nor authority acceptance.

Follow the [annual exporter contract](../skills/odoo-accounting/references/annual-tva-preparation.md).
Ledger mode maps posted Odoo amounts and signs, using native
`_get_tax_exigible_domain()` for tagged recognition, including cash-basis entries.
Manual mode accepts evidenced Odoo/workpaper fields. Supplementary amounts remain
additive in `adjustment_fields_json` with `source_evidence_json`; mappings and
contributions retain their source trace. The exporter computes annual form totals
without recalculating VAT from bases or payment allocations. Explicit VAT values,
including zero, are preserved; missing VAT for a nonzero base is an exception.
The custom cash calculator remains retired.

Establish actual regime, dates, annex needs, choices and identifiers from evidence.
Reconcile applicable DECA monthly/quarterly inputs using exactly twelve/four matching
periods, preserving differences and explanations. DECAS remains a separate annual-only
form with its own input restrictions. Inspect preparation state and exceptions;
generation does not imply `prepared`. Generate the review PDF on the prepared annual
record and preserve its matching `version_id` XML/snapshot. Recompute/reprepare after
ledger changes; historical immutable versions keep their original bytes/provenance.

Preserve unaffected accounting work and classify missing source facts as `needs_input`,
unresolved supported work as `preparing`, and unavailable generation scope as
`unsupported`, with precise evidence and client-safe blockers. Installation is a
platform task, not a client evidence request. All seven evidenced checks and intact
matching artifacts remain required for `prepared`; export success is not review or
submission. For XML retain exact schema and validation evidence; pinned public v2 XSD
success does not establish complete authority validation or interface acceptance.

The [restoration report](history/ANNUAL_TVA_RESTORATION.md) records 171 focused and 826 full
host tests, 92 fresh-install and 92 upgrade tests, and actual native cash
partial-payment/year-boundary adapter checks. Four historical records and seven
versions remain unchanged. Fifteen styled XML/PDF packages contain 1,018 numeric
XML fields and 2,975 PDF rows with zero mismatches and verified hashes/schema.
The temporary HTTP service is stopped; final restoration provenance is in the
[platform restoration report](history/ODOO_ANNUAL_RESTORATION_VALIDATION_20260908.md).
Earlier annual packages retain their historical provenance. This documentation change executes no Odoo accounting workflow.

Remaining tasks are to review the final source/packages and platform provenance,
establish each tenant's regime/annex/source inventory, resolve unsupported cash activity splits or
period/form requirements from evidence, and plan an approved platform-owned addon,
bootstrap and backed-up tenant upgrade rollout. No verified population inventory
exists; do not assume all clients have simple returns. No deployment or client
mutation occurred here.

## Verification and implementation ownership

Tests cover clock timezone/date boundaries, exact calendar periods, structured
readiness rejection, evidence paths/hashes/symlinks, malformed XML, independent
blocked/ready cases, stale assessments, stable and superseding versions, simulation
label, authenticated API/download isolation and email-run publication/version reuse.
Existing generator, payroll, mail, Ledger and service tests run in the full suite.

Files: `filing_preparation.py`; additive Store/service/agent_runner/Vault/gateway
integration; `agent_context/result.schema.json`, `agent_context/AGENTS.md`, new
`agent_context/filing-preparation.md`; `tests/test_filing_preparation.py`; this handoff.
No vault_ui.py edits. Verification: full suite passed (665 tests); 25 preparation
tests also passed after the final declaration/export guard tightening. Agent-context
validation and git diff --check passed. One existing Starlette/httpx deprecation
warning remains. No live Odoo or real authority upload was exercised.
