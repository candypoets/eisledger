# Luxembourg payroll in Odoo 17 Community

Use the `eisledger_lu_payroll` addon on top of the pinned OCA `payroll` and
`payroll_account` modules. The agent operates the complete supported payroll workflow
inside its assigned tenant database. The addon provides Odoo mechanics and durable
traces; it does not replace the agent's accounting judgment and it carries no
salary-payment or authority-submission credential. The bundled rule pack covers
evidence-backed, EUR-denominated complete calendar months from 1 January 2025 through
31 December 2026; it is not a claim to implement every Luxembourg fact pattern or an
authority certification.

## Before calculation

1. Read the payroll treatment reference in the Luxembourg accounting skill. Confirm the
   employee, employment contract, payroll period, salary structure, working time,
   remuneration components, tax data, social-security data, period events, prior
   year-to-date values, and correction context from retained evidence and Odoo.
2. Use `LU_MONTHLY` only for complete calendar-month periods within the bundled
   2025–2026 effective dates. Configure the company's CCSS matricule, SECUline and ACD
   employer/debtor identifiers, authority-issued accident factor, MDE class, insurance
   applicability and payroll accounts; a disabled occupational-health contribution or
   exceptional family-benefit rate requires its matching authority projection. Configure
   the employee's legal identity, tax residence and
   CCSS number; the contract classification, calendars and evidence; and a recorded
   electronic tax-card version. Link each authority-driven company value to a recorded
   email/archive projection whose typed fact exactly matches it. Never substitute a
   remembered or plausible value. The minimum-wage status defaults to `Needs
   classification`. Confirm any selected status, including `Not applicable`, only after
   retaining the supporting evidence reference and lowercase SHA-256. A missing status
   omits the minimum-wage comparison; a missing or unconfirmed status remains draft-only.
3. Process every government attachment only through the established email/archive flow.
   Once the raw message and scanned attachment are preserved and the document is filed by
   substance, register an Odoo projection with:

   ```text
   eisledger-odoo call eisledger.authority.document ingest_document --args-json '[{...}]'
   ```

   The object must include the exact inbound `source_message_id`, normalized
   `archive_path` beginning with `archive/`, lowercase `source_sha256`, source filename and
   MIME type, retained email `received_at`, authority, canonical document type,
   applicable accounting domain, and any effective-dated typed facts/employee IDs. Use
   `payroll_social` for CCSS/AAA/MDE and applicable-law evidence; an ACD tax-card or
   employer-registration projection may use `direct_tax` (or the accepted payroll
   classification where applicable). Read the returned ID, verify the projection, then
   record it with:

   ```text
   eisledger-odoo call eisledger.authority.document action_record --args-json '[[DOCUMENT_ID]]'
   ```

   Never send bytes to Odoo or propose another upload channel. Odoo retains only the
   immutable Message-ID/archive-path/SHA-256 projection and its typed facts; the source
   bytes remain in the inbox/archive/Vault workflow. A changed authority letter is a new
   linked correction projection. Apply only the active recorded correction covering the
   payroll period; a superseded ancestor remains audit evidence but is not current input.
4. Optionally select or create an effective-dated `eisledger.lu.payroll.ruleset` to retain
   the source references and a snapshot of the salary rules used. This improves context
   and reviewability but is not required to calculate payroll.
5. Link any A1/applicable-law or other social-risk decision to the relevant contract as
   its recorded employee- and effective-date-matched authority projection. Link each tax
   card to its recorded ACD projection; the tax card's source reference and SHA-256 must
   exactly equal that projection's archive path and digest.
6. Set `lu_source_message_id` to the exact preserved inbound Message-ID and
   `lu_request_key` to a stable tenant-local key combining the request, employee, and
   period. Search this key before creating a payslip.

## Calculation and review

1. Compute the payslip through `hr.payslip.compute_sheet`. The add-on applies the
   effective-dated Luxembourg engine, records the exact rule/calculator source, statutory
   inputs/results and output digests, and assigns the applicable aggregate
   `needs_client_input`, `needs_agent_action` or `needs_review` state without requiring a
   recorded payroll knowledge version. Use the preparation case's structured categories
   for routing; never infer a client request from an aggregate state alone.
2. Read back every line. Reconcile gross remuneration, employee deductions, employer
   charges, withholding, net pay, configured payable accounts, the immutable CIS/CI-CO2
   and CCSS year-to-date contexts, and control totals to the employee-period context and
   applicable sources. Do not finalize when the add-on reports a finalization blocker.
3. Repeat for every supported employee. A missing fact for one employee does not prevent
   completing unaffected employees. Request something from the client only when the
   unavailable source fact or document is classified as `client_document`; send that
   request through the ordinary client email. Configuration, classification and
   reconciliation work remain `agent_action`, while disclosed completed judgments are
   `professional_review`. Never ask the client to review a payroll calculation or send it
   the expert-package reference or digest.
4. If the result contains a cumulative CCSS catch-up, search the recorded correspondence
   before asking the client. When a statement exists, link it through
   `lu_ccss_reconciliation_document_id`, set `lu_ccss_reconciliation_status` to
   `reconciled`, retain a substantive comparison/allocation in
   `lu_ccss_reconciliation_note`, and recompute. If CCSS issues the statement only after
   the employer calculation, set the status to `prepared_pending_statement`, explain the
   statutory calculation and any non-periodic/overtime allocation in the note, and
   recompute. This is a disclosed professional-review item. After that payslip is locked,
   never edit these fields: when the later authority email arrives, record the statement
   projection and call
   `hr.payslip.record_lu_ccss_reconciliation(DOCUMENT_ID, NOTE)`. This creates an
   append-only reconciliation; use its supersession-reason argument for a changed later
   comparison. Never leave the default `pending` state for expert handoff or mark a
   statement unavailable when it is already archived.
5. Finalize only supported, evidence-backed internal payroll. The Luxembourg adapter posts
   one balanced entry from the company payroll accounts, snapshots the displayed identities,
   and archives the exact PDF with SHA-256 under
   `/workspace/reports/payroll_social/<fiscal-year>/YYYY-MM/`. The period segment is
   required, not optional. Store generated monthly CCSS declarations with that same period
   and annual generated salary certificates/ECSP under
   `/workspace/reports/payroll_social/<fiscal-year>/annual/`. A CCSS annual statement or
   account recap is received evidence, not an employer-generated filing; received documents
   use the matching `archive` paths. Use `undated` instead of guessing when the fiscal year is
   genuinely unknown. Do not configure debit/credit accounts on the `LU_MONTHLY` salary
   rules, which would create a second payroll entry.
6. After the complete batch is final, prepare DECSAL from immutable slips when its
   identifiers and component split are complete, and prepare the RTS control CSV. During
   the current reference month, prepare the strict `DECSAL_REVIEW` preview and retain its
   explicit **not submission-eligible** label; prepare `DECSAL` only after the month has
   closed. For December, prepare the
   annual ECSP control JSON from the finalized annual slips. RTS CSV and ECSP control JSON
   are review workpapers only; the ECSP artifact is not an annual certificate or authority
   XML.
7. Do not claim payment, filing, CCSS/ACD acceptance, or human review without matching
   external evidence.

## Select the applicable document generators

Read [payroll-documents.md](payroll-documents.md) when preparing authority submission
files or an annual employee certificate. Select each generator from the actual case:
DECSAL for salaries, DECMAL for reportable incapacities, DECAFF for entry/exit events,
RTS XML at the evidenced declaration frequency, ECSP XML for annual reporting, and
the employee salary certificate. Do not generate every document for every payroll run.
Keep the existing calculation workpapers as supporting evidence; they do not substitute
for these document outputs. Preparation needs no prior professional approval.

## Autonomous preparation cases

Use one `eisledger.lu.payroll.case` per employee-period. Prefer the installed
`ensure_period_cases` adapter to manually assembling runs and cases:

```text
eisledger-odoo call eisledger.lu.payroll.case ensure_period_cases --args-json '["2026-08-01","2026-08-31","<actual-preserved-message-id>"]'
```

Supply `employee_ids`, `structure_id` or `journal_id` through RPC keyword
arguments when evidenced context requires them. Explicit employees supplement the
contract roster; use them for known employees whose contract is not yet entered.
A contract-derived roster alone does not prove that every employee is known.

This API creates/resumes fully linked regular cases without calculating or posting.
Inspect returned `run_id`, `cases` and scoped `issues`. Resolve configuration
issues from existing Odoo/archived facts first. It reuses the original run/case
source identity when a later email arrives. Multiple conflicting runs, audited
unlinked cases or incompatible existing slips require explicit reconciliation;
do not create a parallel ordinary payslip or edit immutable identity to get past
the conflict. Read back the resolved records before preparation. Existing lower-
level creation APIs remain available for explicit correction workflows.

When the installed addon lacks this API, inspect its version and capabilities.
If using lower-level APIs, fully establish the matching run, company, period,
structure, journal and source identity before the first preparation attempt.
Do not freeze an incomplete case by running it just to discover its missing run.

Missing inputs do not remove the need for a preparation case. This also applies
to historical payroll: use the case to record preflight evidence gaps, while
keeping unsupported calculations as `agent_action`; linking a structure for
case tracking does not establish that its rules apply to the historical period.
Run preparation and inspect the resulting issues before drafting client requests.
For `payroll_work: true` with `status: needs_client_input`, the final result must
include the actual case IDs in `summary.payroll_case_ids` and the matching latest
`client_document` issue IDs as `{ "case_id": ID, "issue_id": ID }` entries in
`summary.payroll_client_document_issues`. A prose-only request with empty issue
references fails result verification; it is not a reason to suppress a client
update. Do not invent issues or switch off `payroll_work` to bypass this
requirement; inspect the case and
finish the evidence/configuration work needed to record the actual blocker.

```text
eisledger-odoo call eisledger.lu.payroll.case prepare_maximally --args-json '[[CASE_ID]]'
eisledger-odoo call eisledger.lu.payroll.case inspect --args-json '[[CASE_ID]]'
```

`prepare_maximally` uses an independent savepoint per case, links effective recorded
authority evidence, and retains an immutable attempt. For a supported complete case it
computes the payslip, finalizes and posts the balanced move, and archives the exact PDF and
SHA-256. Once every statutory case in the linked batch is finalized, it prepares the
eligible DECSAL and RTS workpaper; a December case also prepares the annual ECSP control
workpaper. A current-month case retains the strict non-submittable `DECSAL_REVIEW` preview.
The run's immutable expected roster comes from every company contract active in the period;
the batch expands a partial wizard selection and fails closed on an omitted or duplicate
employee. If another employee alone awaits a client document, this employee's completed
package may proceed while aggregate declarations remain disclosed as deferred. Handle
structured issues in this order:

- `client_document`: distinguish an explicit missing source fact from absent Odoo
  configuration. Search retained evidence, apply available facts and avoid asking
  the client to repeat documents. For a genuine source gap, use
  `record_missing_fact` on the case with a stable `code`, `required_fact`,
  natural `client_request`, an `investigation` describing sources checked and the
  precise gap, and the current preserved `source_message_id`. Supply
  `required_document_type` where known. If the investigation establishes that a
  particular current setup issue is caused by this missing source, provide its
  exact `replaces_issue_code`; unrelated setup errors remain agent work.
  This appends an auditable issue/attempt; it does not certify that no document exists anywhere.
  Inspect the returned issue IDs for the result contract. A recorded gap persists
  across retries. When evidence arrives, preserve/project and apply it, call
  `resolve_missing_fact(code, source_message_id, resolution)` with its references
  and the work performed, then rerun preparation. Resolution alone does not make
  payroll ready. Never remove a gap merely to obtain a package.
- `agent_action`: continue autonomous configuration, calculation, reconciliation, or
  implementation. Do not forward an unfinished calculation to the professional.
- `professional_review`: include the disclosed judgment/control in the completed package;
  it is not a client document request.

Only after the first two categories are empty call, as a separate internal expert-handoff
step:

```text
eisledger-odoo call eisledger.lu.payroll.case build_review_package --args-json '[[CASE_ID]]'
```

The resulting canonical, immutable, SHA-256-addressed package snapshots the finalized
payslip and trace, posted move, archived PDF, declaration artifacts, authority projections
and disclosed issues. It says only `ready_for_expert_review`; it never asserts review,
filing, submission or payment. Repeated calls for the same attempt return the same package.
The package belongs to the separate professional-review workflow and must not be attached
to, referenced in, or otherwise exposed through the client document-request email.
The tenant agent must not mark a declaration or workpaper professionally reviewed.

## Corrections

Do not reset, overwrite, cancel, or delete finalized Luxembourg payroll or its move/PDF.
For a current-period correction, use `refund_sheet` to create a draft full reversal, add a
new source Message-ID, request key and evidence-backed correction reason, compute and
finalize it, then create a non-credit replacement linked to the same positive original when
needed. A full reversal cannot itself be refunded or corrected.

For a retroactive correction, first reverse every active later finalized positive payslip in
the same year, working newest-to-oldest. Then reverse the affected period. Prepare and
finalize the evidence-linked replacements oldest-to-newest so each later calculation sees
the rebuilt signed immutable YTD remuneration, CIS/CI-CO2 allocation and CCSS ceiling
history. Do not force a replacement through incomplete or inconsistent correction history.
Retain every calculation digest, accounting move, PDF and correction artifact.

## Fail-closed boundary

- Calculation is rejected for a non-calendar or partial month, a mid-month starter or
  leaver, an overlapping concurrent contract for the employee and company, a pay date
  outside the effective rule pack, a non-EUR Luxembourg company, or an input whose
  statutory classification is unresolved.
- A calculation may be retained as a draft but cannot be finalized when minimum-wage
  classification evidence or prior immutable YTD is missing, a notice indemnity lacks its
  represented-month allocation, annual ordinary semi-net is missing for non-periodic
  withholding, a cumulative CCSS catch-up is still in its default pending reconciliation
  state, or a foreign social contribution and accounting treatment has not been
  calculated.
- Cross-border workday allocation, concurrent-employer excess, CNS payer transitions,
  A1/foreign rates, CBA/POT treatment, occupation/year apprentice tables, and vehicle or
  other employee-specific benefit valuations require retained authority/company evidence
  and further autonomous calculation outside this rule pack. Keep these as `agent_action`
  until the agent has completed an evidenced result. Do not turn a workpaper helper or
  manually classified input into a claim that the addon calculated the underlying case.

An exception affects only that employee or output. Complete supported employees and retain
the exact structured item. Ask through the normal client email only for a genuinely absent
source represented by `client_document`; never send an `agent_action` or
`professional_review` item as a client request. When evidence arrives, preserve the source,
record its Message-ID, archive path and SHA-256, link its effective facts to the
employee-period, and resume preparation without waiting for professional review.

## Controlled deployment and upgrades

Module installation and upgrades belong to the orchestrator, not the tenant agent. A fresh
tenant receives the current modules and data through managed bootstrap. For an existing
assigned database, bootstrap `ensure` mode installs any newly added module and then runs an
explicit update of `eisledger_company_seed`, `eisledger_authority_evidence`,
`eisledger_lu_payroll`, and `eisledger_agent_access`, including canonical salary-structure
data. Never give the tenant
agent Docker or PostgreSQL credentials, use a client database as a template, or apply an
uncontrolled live upgrade. After introducing the minimum-wage evidence flag, existing
contracts remain unconfirmed until their retained evidence is reviewed and the flag is
set; do not alter previously finalized immutable snapshots. Live provisioning remains
explicitly enabled only in the dedicated integration or production environment.

## External boundary

The agent may configure and calculate payroll, render payslips, prepare declaration review
material, and record accounting entries inside its assigned tenant without a prevalidation
gate. The client supplies unavailable source evidence; a separate professional reviews the
maximally prepared immutable package through a separate handoff before external submission
or salary payment. Client email remains only the evidence-acquisition channel and is not
the professional-review handoff. The cases listed
above remain explicit exceptions until an evidenced
calculation outside this module or a future source-reviewed rule-pack version supports
them. The agent cannot send salary payments or submit MyGuichet, CCSS, ACD, or other
authority material. Preparing DECSAL bytes or RTS/ECSP review workpapers is not evidence
of filing, acceptance, payment, or professional review.
