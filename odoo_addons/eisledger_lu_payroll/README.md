# Eisledger Luxembourg payroll for Odoo 17

This add-on supplies an effective-dated Luxembourg payroll engine on top of the
pinned OCA `payroll` and `payroll_account` modules. It prepares payroll and
review artifacts inside the tenant ledger. It cannot pay salaries, sign a
declaration, or submit anything to an authority.

The companion `eisledger_authority_evidence` add-on stores only immutable Odoo
projections of authority correspondence already received by email and preserved
in the tenant archive. Source bytes remain in the inbox/archive/Vault workflow;
there is no payroll portal, alternate inbox, or Odoo binary-upload path.

## Verified rule-pack boundary

The bundled rule pack accepts pay dates from 1 January 2025 through 31 December
2026 and fails closed outside that range. A new, source-reviewed release must
add a new effective-dated parameter record; existing parameter records are not
edited in place.

The deterministic monthly engine covers:

- ACD monthly withholding for classes 1, 1a and 2, primary and additional
  percentage-rate cards, the official no-card fallback, exempt cards, periodic
  and non-periodic pay, CIS, CI-CO2, CISSM, CIM, and the 2026 AMVP tax-base
  deduction;
- employee and employer health, cash-sickness, pension, dependency, accident,
  Mutualité des employeurs, occupational-health, and explicitly configured
  exceptional family-benefit contributions;
- the CCSS contribution-risk split for ordinary pay, overtime base and premium,
  gratuities, benefits in kind, unemployment income, and exempt components;
- effective-dated index, social minimum, contributable ceiling, qualified and
  youth minimum wages, holiday-student minima, part-time base minima, and
  dependency-abatement proration;
- signed immutable YTD remuneration/credit history, CIS and CI-CO2 presumed-
  annual calculation and final-allocation recovery, plus the CCSS cumulative
  annual ceiling/catch-up formula;
- explicit inputs for overtime, Sunday, public-holiday and night work, leave-pay
  adjustments, benefits, gratuities, reimbursements, notice indemnity and
  statutory severance; and
- standard, apprentice, holiday-student, term-time student, occasional-worker,
  pensioner, and authority-evidenced foreign-social configurations without
  guessing employee-specific classifications.

Pure calculation helpers additionally cover statutory overtime/rest, cumulative
Sunday/holiday premiums, annual-leave accrual and reference pay, statutory
severance, meal vouchers, MDE estimates, paternity reimbursement, and generic
capped State reimbursements. Their evidence-backed results are entered as the
appropriate classified payslip component.

## Configuration

1. For each government or authority attachment received through the verified
   client email, preserve the raw message, archive the scanned document by
   substance, then call `eisledger.authority.document.ingest_document` with its
   exact Message-ID, `archive/` path, lowercase SHA-256, classification and
   extracted facts, including the retained email's received timestamp. Record
   that projection only after checking the employee and effective-date links. A
   later correction is a new linked projection.
2. Set the tenant company to Luxembourg/EUR. Record its CCSS matricule,
   SECUline identifier, ACD employer/debtor identifier, authority-issued accident
   factor and MDE class. A suppressed occupational-health risk or exceptional
   family-benefit rate also requires its own matching authority projection. Link
   each authority-driven value to the applicable recorded CCSS, ACD, AAA or MDE
   email/archive projection whose typed fact exactly matches the value.
   Configure the payroll journal plus gross, employer-cost, net-payable,
   wage-tax-payable, social-payable, and (when needed) benefit-clearing accounts.
   In the staged pipeline the payroll story does this: it creates the journal
   when there is none and fills each empty account from the PCN leaf the
   documents story gives on every payroll result.
3. Record the employee CCSS matricule, legal family/given names, evidenced tax
   residence, and identity-evidence reference/digest.
4. On the contract, choose the employment and minimum-wage classifications,
   applicability of each insurance branch, working calendars, and any required
   classification/A1/CBA evidence. Confirm the minimum-wage classification only
   after retaining its age, occupation and qualification evidence. Existing
   contracts migrate as unconfirmed and remain draft-only until checked. Never
   use a special scheme without its retained evidence. When an A1,
   applicable-law decision or other authority notice controls the social risks,
   link the contract to that employee- and effective-date-matched recorded
   projection.
5. Create the effective electronic tax-card record with the exact validity,
   class/rate/deductions/credits, then link it to the recorded ACD projection for
   that employee and validity period. The tax card's source reference and
   SHA-256 must equal the projection's archive path and source digest; the
   projection retains the originating Message-ID. Then record the card. Later
   electronic cards use `Supersedes tax card`; historical versions remain
   immutable and usable for their uncovered dates.
6. Use the installed `LU_MONTHLY` structure. Put the preserved inbound Message-ID
   on the payroll run. The batch wizard creates deterministic employee-period
   request keys, snapshots every company contract active for the period, expands
   an underspecified employee selection to that objective roster, resumes safely,
   and records one employee's failure without rolling back unaffected employees.
   Every generation attempt and employee
   exception is retained as an immutable, digest-addressed audit record.
7. Create an `eisledger.lu.payroll.case` for each employee-period and run
   `prepare_maximally`. Matching recorded correspondence is linked automatically;
   every attempt and structured issue is immutable. For a supported, complete
   case, the operation computes the payslip, finalizes and posts it, and archives
   the exact PDF with its SHA-256. Once every case in the payroll batch is final,
   it also prepares an eligible DECSAL and the RTS review workpaper; a December
   run additionally prepares the annual ECSP control workpaper. For the current
   reference month it prepares a strict `DECSAL_REVIEW` preview labelled **not
   submission-eligible**; an eligible `DECSAL` is created only after the month closes.
8. Treat `client_document` only as a request for source evidence that the client
   genuinely has not supplied. That request goes through the next ordinary
   client email. `agent_action` means the agent must continue configuration,
   calculation or reconciliation; `professional_review` is a disclosed item for
   the completed expert package. No payroll calculation, package reference or
   package digest is sent to the client as a substitute for the separate expert
   handoff.
9. Reconcile the canonical input/output trace, calculator source digest, journal
   entry, archived PDF and declaration artifacts. Only after all client-document
   and agent-action items are resolved, build the immutable
   `ready_for_expert_review` package in Odoo for the separate professional-review
   workflow. The package is not client correspondence and never records approval,
   filing, submission or payment.

When the cumulative CCSS ceiling formula creates an in-period catch-up, search
the correspondence archive before stopping. If the CCSS statement is present,
link its recorded projection, set the payslip reconciliation status to
`reconciled`, and retain the agent's comparison/allocation work note. If the
statement is issued only after the employer calculation, use
`prepared_pending_statement` with a substantive note explaining the statutory
calculation (and any non-periodic/overtime allocation); this becomes a disclosed
professional-review item and must be reconciled when the later email arrives.
After that payslip is locked, record the newly archived statement projection with
`hr.payslip.record_lu_ccss_reconciliation(authority_document_id, note)`. This
appends a digest-addressed reconciliation version without changing the original
calculation, accounting entry, PDF, status, or snapshot. If CCSS later corrects
the statement, record the authority document as a correction and call the same
method with the corrected document, updated note, and a substantive
`supersession_reason`; the prior reconciliation remains immutable. An exact retry
returns the existing reconciliation ID. The next `prepare_maximally` attempt and
expert-review package include the complete reconciliation chain.
The default `pending` state remains a finalization blocker and cannot be used as
an expert handoff. Only the active recorded correction in an authority-document
chain may support the applicable payroll period. Historical ancestors remain for
audit, but a corrected A1, tax card, configuration notice, or CCSS statement
displaces its ancestor for the correction's effective interval.

For an in-year migration, import the preceding immutable employee-period
payroll snapshots before finalizing the next month. The engine detects missing
months instead of treating an incomplete local history as zero. An optional
evidenced presumed annual gross can replace automatic CIS/CI-CO2 annualisation;
December, a full-month contract end, or an explicitly marked final allocation
reconciles the eligible monthly fractions against credits already granted.

Known component codes receive a fixed classification. A custom input is rejected
until its tax/social/cash/gross treatment is explicitly confirmed. Legally
sensitive time, leave, termination, benefit, exemption, and reimbursement inputs
also require a retained evidence reference and SHA-256. Time-related components
require positive hours. Leave or incapacity worked-day lines require the paid
base hours to be stated explicitly instead of inferred. Every socially relevant
input also carries an explicit CCSS DECSAL remuneration bucket; an unresolved
bucket is an agent action when the retained evidence is available. Request a
client document only when the source needed to determine the component's nature
is genuinely absent. The unresolved bucket excludes that employee from the
DECSAL artifact, not from the payroll calculation.

## Finalization and corrections

Finalization requires complete accounting configuration, posts one balanced
entry, snapshots the displayed identities and calculation, and archives the exact
PDF bytes with SHA-256. The finalized payslip, its lines, archive, and material
journal-entry fields cannot be edited or cancelled. A correction is a new,
evidence-referenced record. If later months exist, reverse them newest-to-oldest;
then reverse the affected original and calculate replacements oldest-to-newest so
every signed YTD input is rebuilt. The original remains intact.

An affected payslip remains a calculated draft when prior YTD months are
missing, a notice indemnity lacks its represented-month allocation, an annual
ordinary semi-net reference for non-periodic withholding was inferred, or a
CCSS catch-up is still in the default pending reconciliation state. A
missing/evidence-unconfirmed minimum-wage classification and a foreign
social-security scheme without calculated foreign deductions are also draft-only.
These barriers do not stop calculation or another employee's payroll.

Existing tenant databases must run the managed module-update lifecycle; merely
restarting Odoo does not apply schema or canonical salary-structure changes. The
bootstrap `ensure` path updates `eisledger_company_seed`,
`eisledger_authority_evidence`, `eisledger_lu_payroll`, and
`eisledger_agent_access` after resolving their
installed state.

## Declaration preparations

- After every statutory payslip in the linked batch is finalized and immutable,
  `prepare_maximally` creates a deterministic, strict `DECSAL.dta` artifact using
  the CCSS trace version dated 18 February 2026. During the current reference month
  it instead creates a byte-complete `DECSAL_REVIEW` using the same strict validation,
  but labels it not submission-eligible. This timing disclosure does not turn
  completed payroll back into client or agent work.
- The same completed-batch step creates a canonical `RTS review` control CSV with
  cadence and due-date data.
- `ECSP control workpaper` creates canonical internal JSON grouped by evidenced
  tax residence, keeps gross tax and each credit separate, excludes dependency
  insurance from CSTO, isolates non-deductible overtime social contributions,
  and preserves correction/annulment references. It is prepared automatically
  for a December case from the finalized immutable annual slips. It is not an
  annual salary certificate and deliberately omits authority facts the payroll
  snapshot does not prove.

RTS CSV and the ECSP control JSON are explicitly **not authority submission files**. All
artifacts are immutable, hash-addressed, versioned, and review-gated. Invalid
employees are listed precisely and do not suppress valid records.

### Independent document generators

The agent can now explicitly select `DECMAL`, `DECAFF`, `RTS_XML`, `ECSP_XML`,
or `SALARY_CERTIFICATE` on `eisledger.lu.payroll.export`. These supplement the
existing DECSAL and payslip generators. The separate pure services validate the
published CCSS traces, ACD XML schemas, or employee certificate fields; they do
not submit documents. RTS XML pre-fills the official MyGuichet workflow.

Supply `document_payload_json`, `document_evidence_json` (source references and
SHA-256 digests), the evidenced employer identifier, and the document date range.
`action_prepare` retains source facts and an immutable generated attachment.
Independent event documents do not require a payslip. Use
`describe_document_generator(TYPE)` to inspect the installed contract via RPC,
or `prepare_document_package([{key, values}, ...])` to prepare explicitly chosen
documents independently, preserving supported results when another document
fails. Stable message/document keys provide retry safety; new facts use a new
key or explicit version. No prior professional approval is required to prepare.

ECSP XML supports the published 2025 format, including corrections and
annulments. The employee PDF supports Model 160 for 2025. A later year's
unpublished format remains an explicit exception while its calculation
workpapers can still be completed. The current employee PDF uses Windows-1252;
unsupported text is reported rather than silently altered. See
`resources/README.md` for XML sources and schemas. The staged pipeline's
payroll story (`src/eisledger/pipeline/stories/payroll.py`) writes the inputs.
The tenant accounting agent cannot call the professional-review transition; expert
attestation is deliberately reserved for the separate human-review workflow.

## Cases that must remain exceptions

The pack does not guess authority- or company-specific facts. Partial pay periods
and mid-month starters/leavers are rejected until the official daily-withholding
workflow is implemented. Concurrent-employer excess refunds, retroactive
authority assessments, unreconciled multi-bucket CCSS catch-up allocations, CNS payer
transitions, CBA/POT classifications, occupation/year apprentice tables, vehicle
and other benefit valuations, cross-border workday allocation, foreign
contribution rates, A1 decisions, and notice-indemnity allocations require their
source evidence and further agent calculation or a new rule-pack version. They
remain `agent_action` and do not become professional-review items merely because
the current engine cannot calculate them.

External CCSS/ACD/CNS reconciliation and human review remain mandatory before
submission or payment. Passing the included tests is an engineering control, not
government certification or professional advice.
