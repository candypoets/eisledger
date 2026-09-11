# Filing preparation contract and generators

The mission and per-run workflow are defined in AGENTS.md. This reference defines
preparation records, generator operations and artifact evidence.

## Preparation records

If the period/scope cannot yet be established, report an undated `needs_input` case
with null date_from/date_to and precise questions. Once established, report the exact
dated case and mark the old undated assessment not_applicable with a reason. Do not
guess dates to obtain a ready badge. Never let one period/employee blocker prevent
unaffected supported preparation. Reassess previously ready cases against changed
source data; omitted earlier cases become stale, not silently still ready.

## Generate, do not stop at narration

When scope/period and the available records support preparation, actually invoke
the appropriate existing generator, save the bytes in canonical reports locations,
validate them locally and return their exact SHA-256. A narrative reply or a draft
Odoo record is not the generated package. Reuse unchanged generated files when
reconfirmed; new inputs/calculations require a new version, never overwrite signed
or externally submitted evidence.

- Periodic TVA: inspect `lu.vat.declaration`; `action_compute`,
  `action_generate_xml`, `action_validate_xml`, `action_generate_pdf`. Select the
  evidenced `filing_frequency` explicitly: `monthly` for TVA_DECM/model 1 with an
  exact calendar month, or `quarterly` for TVA_DECT/model 1 with an exact calendar
  quarter. New declarations default from the evidenced company setting
  `res.company.l10n_lu_vat_filing_regime`; unknown and annual-only provide no
  periodic default. Verify the regime for the requested period and explicitly
  supply historical overrides without changing the current company regime. Source profiles cover 2023–2026; verify the installed module/version and
  matching form/year before use. Save XML and the same immutable version's review
  PDF. The PDF is `review_only`, not an official interactive filing form.
  Source TVA 17.0.10.0.0 preserves native Odoo VAT, signs and tax eligibility;
  never recompute supplied tax from a period base. Nonzero bases require explicit
  VAT amounts, including explicit zero. Set `accounting_regime` (`accrual`/`cash`)
  from evidenced sales-regime facts; purchase-side cash tax alone does not choose
  the sales regime. Unsupported report expressions are explicit blockers, not
  zero results. Retain source eligibility and form-total adjustment traces.
- Annual TVA: read the Odoo skill's `references/annual-tva-preparation.md`.
  Source `l10n_lu_ecdf` 17.0.10.0.0 includes `lu.annual.vat.declaration` with
  `action_compute`, `action_prepare` and `action_generate_pdf`. Verify the actual
  serving source and database version before use. Base `account`, `l10n_lu` and
  `l10n_lu_ecdf_base` suffice; Enterprise `account_reports`/`l10n_lu_reports` are
  not required and their absence is not an annual-export blocker.
  Use evidenced `year`, `form_type` and `filing_regime`. Supported forms are
  full-calendar-year TVA_DECA and separate annual-only TVA_DECAS for 2023–2026.
  Establish regime applicability, deposit choices, annex needs and identifiers
  from evidence, never from defaults or company size.
  Prefer `source_mode='ledger'` for supported existing books; explicitly select it
  because the model's default is manual. It maps posted Odoo amounts through evidenced
  `annual_mapping_json`; tagged amounts use Odoo's native tax-exigibility selection
  (`_get_tax_exigible_domain`), including recognized cash-basis entries. Trust
  Odoo's accounting amounts and signs. The exporter computes filing totals, not
  VAT from bases or payment allocations. Preserve explicit VAT, including zero;
  a nonzero base without an explicit VAT amount is a missing-input exception.
  `source_mode='manual'` accepts evidenced Odoo/report/workpaper fields. Add
  supplementary amounts through additive `adjustment_fields_json` with
  `source_evidence_json`; retain choices, text and supported expense rows separately.
  Keep unmapped activity/deduction exceptions visible and preserve unaffected work.
  Do not use the retired cash calculator or treat accrual account balances as cash
  activity splits. Cash splits absent from recognized tags require evidenced
  supplements. Partial-year returns and future period ends remain unsupported.
  DECA monthly/quarterly reconciliation requires exactly twelve months/four quarters
  with matching company/year/form and immutable provenance; explain differences.
  DECAS does not accept periodic reconciliation or standard-form annex structures.
  Inspect preparation state and exceptions after generation; RPC success or a
  version alone does not establish readiness. Call `action_generate_pdf` on the
  prepared annual record and save XML/PDF from its same immutable `version_id`.
  Reprepare after ledger changes; preserve historical versions and original
  provenance. Generated periodic snapshots are not evidence of submission.
- Year-end: inspect `lu.annual.accounts` in `l10n_lu_ecdf_annual_accounts`.
  For supported standard-PCN abbreviated annual XML, use
  `action_prepare_xml_package` and the returned `ecdf.filing.version`'s
  `action_generate_pdf`; retain that version's matching XML and review PDF.
  Follow the localization reference for eligibility, mapping and source evidence.
  In annual accounts 17.0.3.0.0, `action_compute` and `action_validate` also
  use the official frozen mapping snapshot. `action_generate_pdfs` renders PCN,
  balance-sheet and P&L PDFs from that same version; exact bytes/hashes are cached
  in `ecdf.filing.version.annual_statement_pdfs` and exposed through the annual
  record's PDF fields. Do not use the older prefix classification for new reports.
  Preserve prior unallocated Odoo income/expense balances as presentation-only
  brought-forward amounts, without posting balancing entries. Posted earnings
  movements require `earnings_evidence_json`: move kind, purpose, actual originating
  period and a reference linked to `xml_source_evidence_json`. An account type
  alone does not establish origin. Only evidenced eligible P&L closing moves may
  be selected in `closing_move_ids`; never exclude actual appropriation entries
  or mixed adjustments. Current/comparative-year appropriations require a supported
  pre-allocation source; never relabel them as prior-year profit.
  Use Odoo's configured fiscal-year helper, including leap days, and supply
  `previous_period_start`/`previous_period_end` for nonstandard periods or historical
  fiscal-year changes. Check ordered, nonoverlapping supported periods. The company
  ledger must be EUR; foreign-currency transactions retain Odoo's company-currency
  balances, with no independent conversion. Keep unresolved mapping, earnings and
  date facts explicit. Save supporting schedules/notes under reports/annual_accounts.
  These statements are not proof of a complete LBR deposit or company-tax package.
  Changed inputs create new versions; retain historical artifacts unchanged.
- Payroll: use `eisledger.lu.payroll.export.describe_document_generator` and
  `prepare_document_package`/the applicable `action_prepare`. Select only applicable
  DECSAL/DECAFF/DECMAL/RTS/ECSP/salary-certificate scope and supported versions. Preserve
  the existing immutable expert-package references and payroll verification rules.
  Payslip delivery is a document scope, not authority submission. A completed employee
  can have a payslip package while another employee remains blocked; describe scoped
  coverage precisely and never imply the whole employer declaration is complete.

Source availability is not deployed capability. Before invoking these paths, inspect
installed models, fields and active module versions against the versioned preparation
API in the Odoo skill's `references/luxembourg-localization.md`. Source versions
do not establish that a tenant has been upgraded or that the required runtime
dependencies are installed. Missing modules or unsupported forms are explicit
generator blockers: report `unsupported` with the exact affected scope and finish
supported accounting/workpapers. Never substitute zero accounts or quarterly XML.
For exports using the repository XML validator, verify its pinned xmlschema 4.2.0
runtime dependency as well. The unchanged public
official v2 XSD is available and locally validated with that engine; retain its
identifier/hash and exact validation evidence. This supersedes the earlier XSD
availability limitation, but does not establish latest interface requirements,
authority acceptance or exhaustive statutory coverage. Do not upgrade legacy-only
validation claims without rerunning the applicable validator.

No verified tenant regime/annex inventory is available. Establish each tenant's
regime, effective dates, annex needs, identifiers and source completeness from
actual evidence; never assume all clients use simple returns. Keep missing facts
and unsupported cases visible as separate completion tasks. Map missing source
facts to `needs_input`, unresolved supported preparation to `preparing`, and
unsupported scope to `unsupported`; preserve precise exceptions in check evidence
and client-safe blockers. Do not copy Odoo's `needs_review` into the preparation
state enum or mark a case `prepared` while required checks remain unresolved.

Do not hand-compose replacement official XML to make an unsupported scope look
complete. Use the existing generator's source/validation report; local schema checks
are not authority approval. No signing, payment, authority credentials or submission.

## Structured result: filing_preparations

Return one item for each evaluated kind (`tva_periodic`, `tva_annual`, `year_end`,
`payroll`), exact scope and period. Use the supplied result schema. It records:

- `scope`: precise form/document scope (for example `TVA_DECT`, `TVA_DECM`, `TVA_DECA`, `TVA_DECAS`,
  `annual_financial_statements`, `DECSAL`, or `payslip_delivery`). Scope for individual
  employee work must distinguish its coverage without exposing employee identifiers
  in a public title. Avoid personal data in scope codes.
- Both exact inclusive date strings or both null; correct period_basis; purpose
  original/correction/draft and a correction_reference only for corrections.
- Preparation state preparing/needs_input/prepared/unsupported/not_applicable,
  trigger, concise assessment, and client-safe blockers (code/message).
- Exactly seven checks for a prepared package: period_confirmed, scope_confirmed,
  records_complete, reconciled, treatments_resolved, prior_filing_checked,
  generation_checked. Each passed check references tenant-relative evidence paths
  and SHA-256. These are your accounting assessments, not professional approval.
- Artifacts: tenant-relative path, SHA-256, role review_pdf/filing_export/
  supporting_document, content_type, actual generator and version, applicable
  schema_id or null. Always include the review PDF. Declarations also require their
  applicable export and schema/format identifier. Keep internal validation workpapers
  referenced as check evidence, not as client-facing artifacts unless appropriate.

Evidence must exist in the tenant workspace, be bounded and have exact hashes;
absolute paths, traversal and symlinks are rejected. A claim with missing or changed
files is downgraded to blocked; no readiness is inferred from a file's name.
`prepared` requires all checks passed, no source blockers and actual artifacts.
This describes preparation completeness, not eligibility for human handling.
Publish useful supported drafts/workpapers even with missing documents or unresolved
questions; the accountant can take over incomplete work. Your findings are advisory
attention items, not an authorization gate. Never claim handoff, payment or mandate
completion: the platform owns those independent records.
Professional judgment notes may remain for human review, but unresolved source facts
must not be disguised as those notes. Missing inputs stay in the client reply as well.

Simulation artifacts and reports must be prominently labeled TEST / SIMULATION.
The server separately records simulation state; simulated packages never authorize
real submission. Do not invent missing scenario facts. Package readiness creates no
review request, mandate, payment status or external action. The later client service
workflow is separate; covered human review/submission has no second review fee.


## Contract ownership

Use result schema version 2 from `src/eisledger/contracts.py`; the supplied JSON
Schema is generated from those models. Record output files only in
`filing_preparations[].artifacts`. Each artifact may reference its originating
Odoo model/ID and immutable payload digest under `odoo_records`; do not copy its
calculation lifecycle into another case model. Retain local validation as evidenced
checks. Record externally supplied review/validation/submission observations under
`external_evidence` with their preserved evidence and attribution, independently
of preparation completeness. They do not update professional workflow authority.
