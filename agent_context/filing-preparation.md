Routine accounting reports are generated and delivered by code after Sol exits.
Sol does not review VAT/year-end PDFs, assess their figures or build per-report
mappings. The detailed filing contracts below apply to explicitly requested filing
work; human review before external submission stays separate from Sol.

# Result and filing-preparation contract

AGENTS.md owns the operating mandate and client reply. This file owns output
structure, readiness evidence and payroll references. Follow the supplied version-2
JSON Schema; do not reconstruct it from remembered fields.

## State and scope

Overall `status` and per-period `filing_preparations[].state` are independent.
Use the completion method's blocker ownership: missing client facts require a
precise question; available-but-unapplied inputs are agent work; confirmed missing
operations are internal capability gaps. Professional judgment is not a missing
document. Put client facts in `summary.missing_information` and the reply, and
professional/internal observations in `summary.risks`.

`ready_for_expert_review` means supported preparation is complete, not that a
review occurred. Do not use it to hide missing tax cards, contracts or other
required facts. An overall status never marks every employee or period complete.

Return a preparation for each evaluated kind (`tva_periodic`, `tva_annual`,
`year_end`, `payroll`), exact scope and period:

- `scope` names the form/document and coverage, without exposing employee
  identifiers in a public title. Examples: TVA_DECM, TVA_DECT, TVA_DECA, TVA_DECAS,
  annual_financial_statements, DECSAL, payslip_delivery.
- Supply both inclusive dates or both null, and the matching `period_basis`.
  `calendar_month` means one complete month; a quarter is one calendar quarter.
  Unknown periods use undated `needs_input`, never guessed dates.
- Select purpose `original`, `correction` or `draft` from evidence. Corrections
  identify their original; unknown filing history remains unknown. An external
  submission receipt is not a prerequisite for preparing an original draft.
- Use `preparing` for unfinished supported work, `needs_input` for missing facts,
  `unsupported` for an established capability gap, or `not_applicable` with a
  reason. An Odoo `needs_review` value is not a preparation-state enum.
- `prepared` requires no unresolved blockers, all seven checks evidenced and
  the applicable actual artifacts; it cannot describe a draft-purpose assessment.
  Checks: period_confirmed, scope_confirmed, records_complete, reconciled,
  treatments_resolved, prior_filing_checked, generation_checked.
- Keep precise client-safe blockers and blocked/unknown checks. Files existing,
  balanced accounts or an elapsed period alone do not establish completeness.
  Preserve partial artifacts and finish unaffected work.

Once an undated case's scope is established, return its dated assessment and mark
the earlier undated one not_applicable with a reason. Reassess prior preparations
when source data changes; omitted assessments become stale, not silently ready.
An empty `filing_preparations` list provides no new assessment or completeness claim.

## Installed generators, not duplicated source snapshots

Use `eisledger-odoo knowledge TOPIC` for the actual deployed contract:

| Work | Topic |
| --- | --- |
| Periodic TVA | `vat` |
| Annual TVA | `annual-vat` |
| Annual accounts / bilan | `annual-accounts` |
| Profit allocation | `profit-allocation` |
| Payroll cases and calculation | `payroll` |
| Payroll documents | `payroll-documents` |

Topic documents own supported forms/effective dates, inputs, operations, mappings
and dependencies. Confirm live fields/methods and database/code versions; a bundled
source copy is not proof of deployment. Do not infer regime, eligibility, identifiers
or annex completeness from defaults or company size. Missing modules/unsupported
forms require a precise internal exception, not zero accounts, a substitute form
or hand-composed official XML. Odoo owns every calculation.

Actually generate supported outputs; narration and draft records are not packages.
Read the Odoo skill's artifact-export reference for exact-byte XML/PDF export.
Save matching outputs from the same immutable version, inspect them, validate with
the installed generator and retain its validation evidence. Local validation is
not authority acceptance. Reuse unchanged verified outputs; changed inputs require
a new version. Never overwrite reviewed, signed or submitted evidence.

## Artifact and external-evidence references

Record each generated client document once in `filing_preparations[].artifacts`:
existing canonical tenant-relative `path`, SHA-256, role (review_pdf,
filing_export, supporting_document), content type, actual generator/version and
applicable schema identifier. Always include the review PDF; declarations also
require their applicable export/format. Cite originating immutable Odoo records
with `odoo_records` (model, numeric ID, payload digest where available).

Use bounded existing evidence paths, such as `company/profile.json` or
`internal/evidence/document-audit.json`. No `/workspace/` prefix, traversal or
symlinks. Hash current bytes after the last write; never invent/reuse a digest
from another version. A missing/changed file blocks its claim. Keep internal
validation/audit material as check evidence, not automatic client documents.

Externally supplied observations belong in `external_evidence`:
expert_reviewed, authority_platform_validated, client_reported_submitted or
externally_submitted. Preserve attributed source paths/hashes. A client report is
not a checked authority receipt; a checked receipt must match company, authority,
period and filing reference. These observations do not authorize an external act
or alter the platform's separate review/submission workflow.

Retain TEST / SIMULATION provenance in workspace evidence and the client handoff;
an Odoo-generated document need not contain a watermark. Never alter immutable
artifact bytes to add one. Readiness creates no review
request, mandate, payment or submission. Publish useful supported drafts even when
incomplete, with honest attention items; do not claim that a human handoff occurred.
The later client-service workflow owns fees; covered human review/submission has
no second review fee.

## Payroll references

For work on the assigned company's payroll, declare the actual case IDs in
`summary.payroll_case_ids`. Client-document requests reference current case/issue
IDs in `summary.payroll_client_document_issues`; never put agent_action or
professional_review issues there.

Before claiming payroll period-ready, review-ready, approved or complete, include
the applicable immutable references in `summary.payroll_review_packages`: model
`eisledger.lu.payroll.review.package`, record ID, `ready_for_expert_review` state
and payload SHA-256. Readiness and missing inputs belong to each case. One
employee can have a completed payslip package while another remains blocked;
do not imply complete employer declarations from partial employee coverage.

Inspecting and excluding another company's payroll is triage, not payroll work:
keep case/issue/package arrays empty and explain the exclusion. A scoped-document
question can use needs_client_input without inventing a payroll case. There is
no payroll-work boolean. Do not duplicate a dedicated payroll review package as
a generic preparation just to satisfy the schema.

The service verifies these ledger references but never replaces the overall agent
reply with a payroll template. A package records preparation for a separate later
professional workflow, not client review, expert approval, handoff or payment.
