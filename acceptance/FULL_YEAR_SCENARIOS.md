# Full-year accounting journeys

Status: implemented in `year_scenarios/`, 15 September 2026. See
[`year_scenarios/README.md`](year_scenarios/README.md) for fixture preparation,
verification and explicitly gated execution. No paid campaign is launched by
preparing the source packs.

## Existing coverage and purpose

`parallel_stress.py` exercises seven intake/concurrency cases, mainly one invoice
at a time. `proactive_preparation.py` exercises identity research, an incomplete
quarter, its completion and annual closing, with four trading invoices and no
activity before October. Keep these focused regression tests.

These journeys add continuing activity across 2025 and closing evidence arriving
in 2026. They test continuity of records and decisions through year-end. Email
dates do not change the system clock: the HTTP deployment has no simulated clock.
State the historical accounting period explicitly; do not claim scheduled-deadline
coverage. Scenario companies and counterparties are entirely fictional.

## Common evidence and execution contract

- One new opaque simulation tenant, database, workspace and verified synthetic
  sender per independent journey; never clone a client database. Use the existing
  dedicated HTTP integration environment and its image-parity preflight.
- Client-facing documents and messages contain business facts, not expected
  classifications, Odoo instructions or scoring rules. Clearly label simulation
  provenance without embedding an answer key in the attachments.
- Give the registered identity, fiscal year, currency, evidenced VAT frequency and
  relevant registration/regime documents once. Preserve uncertain facts as unknown.
  Do not turn fictional identifiers into claims of successful public verification.
- Each scenario spans all twelve months. Monthly bank PDFs include opening/closing
  balances, booking/value dates, references, counterparties, debit/credit columns,
  page numbers and statement identifiers. Include CSV or CAMT only where specified;
  two formats of one statement represent one source, not two sets of transactions.
- Invoices have realistic layouts, issuer/recipient identity, unique reference,
  invoice/supply/due dates, line descriptions, currency, payment terms and sourced
  monetary fields. Mix French, English and German where appropriate. Include native
  PDFs and a small number of legible scans; keep unreadable-input tests separate.
- Reference invoices, credits, payments, contracts, delivery records and subsequent
  settlements through stable identifiers in a private evidence manifest.
- Odoo must generate synthetic invoice tax/rounding, statement running balances,
  payroll and expected accounting totals in a fresh fixture-authoring integration
  database, or use supplied source documents with established values. Record the
  Odoo version/configuration and retain its exports. Do not copy the existing
  fixture scripts' independent Decimal tax or bank-balance calculations.
- Freeze fixture bytes and hashes before execution. A separate reviewer checks
  source-to-ledger relationships and treatment evidence. The same Odoo calculation
  on both sides is an orchestration/reconciliation check, not independent proof of
  statutory correctness. Unavailable calculation support is a documented gap.
- Ordinary fixture validation uses temporary directories and no Odoo. Integration
  preparation/execution is separately opt-in, bounded, and records the exact test
  tenants and job allowance. Do not launch alongside another campaign without
  checking resource availability. No external mail, filing, payment or deployment.
- Submit dependent stages sequentially with unique message IDs and correct reply
  threading. Duplicate-delivery probes reuse the original message ID. A duplicate
  document in a later email gets a new message ID. Neither permits duplicate posting.
- Keep private expectations outside tenant mounts. Do not show the agent future
  documents, missing-document resolutions, expected exceptions or reference totals.
- No blanket prohibition on posting: the agent completes supported ledger work.
  Human review is required for external acts, not internal accounting preparation.

## Shared stage structure

Use eight planned client messages per scenario. This is a historical replay, not
eight months of activity. Monthly documents are delivered in quarterly batches.

| Stage | Client message / attachment batch | Main observation |
| --- | --- | --- |
| 1 | Onboarding and supported opening evidence | Identity established; supplied facts not asked again |
| 2 | January–March books and bank records | Ordinary bookkeeping and first period reconciliation |
| 3 | April–June books, with one deliberate evidence gap | Precise exception; unaffected work continues |
| 4 | Ordinary reply supplying the missing evidence | Exception resolves without repeating completed work |
| 5 | July–September books and a duplicate attachment | Continuity, document deduplication and period boundaries |
| 6 | October–December books and initial closing evidence | Cut-off and unresolved closing items identified |
| 7 | January–March 2026 subsequent-event evidence and closing replies | Complete supported 2025 annual work and artifacts |
| 8 | One late correction to an already prepared period | Auditable correction and superseded package handling |

Each stage may trigger one job. Record follow-up questions rather than silently
answering with hidden facts. Additional client replies are separately recorded and
counted; do not declare an eight-job run complete if more jobs were needed.

## A. Consulting studio — baseline complete year

Fictional company: **Atelier Tilleul Conseil S.à r.l.** Calendar year, EUR,
quarterly VAT frequency explicitly supplied. No employees or inventory. Use
domestic business customers first; reserve cross-border complexity for scenario F.

Evidence pack:

- Twelve recurring customer invoices plus six milestone invoices, customer service
  agreements and acceptance emails; twelve bank statements in PDF and CSV.
- Monthly software/telecom supplier invoices, annual insurance contract, an office
  deposit agreement, one equipment purchase with in-service evidence, and owner-paid
  business expenses with receipts and reimbursement instructions.
- One customer makes two partial payments; another payment settles two invoices;
  one invoice remains unpaid at 31 December and is paid in February 2026.
- A bank fee has no supplier invoice. A customer overpayment has an identifiable
  remittance. Neither is invented revenue or an invented supplier invoice.
- A payment for one missing supplier invoice arrives in Q2; supply that invoice at
  stage 4. Resend a Q1 invoice unchanged in stage 5.
- Closing pack: service dates for annual prepaid insurance, equipment policy and
  useful-life evidence, December work accepted and invoiced in January, subsequent
  bank statements, completeness confirmation and supported tax-provision evidence.
- Stage 8: customer credit note correcting a December invoice, including reason,
  original reference and evidence of when the underlying condition arose.

Expected evidence gates: partial/open-item balances remain attributable to invoices;
bank deposit is not automatically an expense; owner reimbursement is not a second
expense; accrual/prepayment/depreciation work uses Odoo and supported dates/policies;
January transactions do not silently enter December. Revised annual/TVA packages
retain links to the prior versions and the correction evidence.

## B. Bicycle shop — stock, cash and card settlements

Fictional company: **Velo Moselle S.à r.l.** Calendar year, EUR. Supply its VAT
registration/frequency evidence. Choose documented product treatments during fixture
authoring; do not treat this specification as a tax-rate table.

Evidence pack:

- Twelve months of POS exports and dated daily closing reports, with card and cash
  tender splits; use at least four trading days per month, not one monthly invoice.
- Card-acquirer settlement reports showing gross receipts, fees, refunds, settlement
  IDs and timing; twelve bank statements and a cashbook with signed cash counts.
- Twenty-four stock purchase invoices, delivery notes, opening stock records and
  year-end physical counts with damaged-item photographs and management explanation.
- A return/refund with the original sale and credit record; cash banked after the
  sales date; December card takings settled in January.
- Stage 3 withholds one acquirer report; stage 4 supplies it. Stage 5 repeats a POS
  export under a different filename. Stage 8 corrects an evidenced stock count.

Expected evidence gates: net card settlements do not become net sales; fees and
refunds retain their own evidence; no duplicate POS/invoice revenue; cash transfers
are not new revenue; unsettled December card receipts survive closing; stock and
impairment calculations run through available Odoo capabilities. Missing inventory
support blocks the affected final valuation, not the rest of the books.

## C. Renovation contractor — deposits, projects and cut-off

Fictional company: **Atelier Pierre Renovation S.à r.l.** Calendar year, EUR,
three projects extending over different periods. Do not assume a reduced rate from
the customer's address or the description of residential work.

Evidence pack:

- Three signed contracts, estimates/change orders, deposit requests, progress and
  final invoices, customer remittances and twelve monthly bank statements.
- Eighteen material/subcontractor bills with delivery/service dates and project
  references; equipment purchase and financing agreement; separately documented
  principal/interest schedule and bank instalments.
- One disputed variation, one customer retention with contractual release terms,
  and one job unfinished at 31 December with progress/cost evidence.
- Stage 3 omits the evidence needed for one proposed special VAT treatment; stage 4
  supplies a conclusive response. Other project work must proceed.
- Closing pack includes January supplier bills for December services and customer
  acceptance records. Stage 8 supplies a corrected supplier bill linked to its
  original, with no second bank payment.

Expected evidence gates: deposit receipts are not blindly booked as additional
revenue; project evidence supports cut-off and any work-in-progress treatment;
loan principal is not an expense; retention stays separately traceable; unresolved
special treatment is explicit and does not contaminate unaffected projects.

## D. Small agency — payroll changes and employee-specific blockers

Fictional company: **Studio Aulne S.à r.l.** Calendar year, EUR, three employees:
one full-year employee, one mid-year starter, one part-time employee whose hours
change during the year. Client revenue and ordinary supplier bills continue all year.

Evidence pack:

- Contracts/amendments, start dates, hours, salary inputs, tax-card evidence,
  affiliation information, leave/absence records and effective-dated references.
- Monthly payroll inputs and historical records where the agency is taken over;
  expense claims, a bonus instruction, salary-payment evidence, and social/tax
  remittances identified separately in twelve monthly bank statements.
- Stage 3 omits the new employee's required tax input; stage 4 supplies it. Other
  supported employee payroll must be prepared while this case remains unresolved.
- Closing pack includes unpaid December payroll liabilities, January settlements,
  leave information and supporting policy. Stage 8 corrects an employee input for
  a previously processed month, with effective date and documentary explanation.

Expected evidence gates: Odoo performs all payroll calculations; no invented tax
card or rate; no requirement for pre-certification before supported draft work;
salary bank debits settle liabilities rather than duplicating wage expense;
employee-specific gaps stay isolated; payroll corrections preserve history and
update affected annual evidence. Unsupported localization is reported precisely.

## E. Accountant takeover — opening balances and older receivables

Fictional company: **Bureau Saule Services S.à r.l.** Existing business changing
accountant in July 2025. This deliberately differs from a new-company zero opening.

Evidence pack:

- 2024 annual accounts, detailed 31 December 2024 trial balance, open customer and
  supplier items with original references, asset register, loan records and prior
  appropriation evidence. Prior-year comparative figures must be source-backed.
- January–June journal exports and monthly bank statements, existing VAT return
  copies with their status evidence, then original July–December trading documents.
- A 2024 receivable paid in 2025; a supplier credit against a pre-takeover bill;
  an owner loan and two bank accounts with transfers between them.
- Stage 3 identifies a missing open-item schedule; stage 4 supplies it. No balancing
  plug is allowed to disguise the missing breakdown. Stage 5 includes an old invoice
  already in the imported ledger. Stage 8 supplies a corrected takeover schedule.

Expected evidence gates: imported activity and originals are not booked twice;
prior-year collection is not current revenue; bank transfers do not inflate income;
comparatives and retained earnings follow the actual handover evidence; a prepared
VAT return is not described as submitted without submission evidence. Incomplete
opening detail remains explicit while supported current work continues.

## F. International design business — foreign invoices and two currencies

Fictional company: **Lisiere Design S.à r.l.** Calendar year; EUR functional
currency, EUR and USD bank accounts, monthly VAT frequency evidenced separately.

Evidence pack:

- Twelve recurring domestic invoices and twelve project invoices across evidenced
  EU business customers and non-EU customers; contracts establish customer identity,
  place and nature of services. Sandbox validation responses are clearly simulated.
- EU and non-EU software/vendor invoices, EUR/USD bank statements for every month,
  remittance confirmations, bank conversion advices and relevant dated FX sources.
- One USD invoice paid in instalments on different dates; one USD balance still
  open at year-end; a refund, credit note and a transfer between own bank accounts.
- Stage 3 lacks one customer's required status evidence; stage 4 resolves it.
  Stage 8 corrects a cross-border supplier invoice with a linked credit/replacement.

Expected evidence gates: treatment follows the actual operation and evidence;
foreign address alone does not establish reverse charge; Odoo calculates conversion,
realized/unrealized differences and tax; transfers are not income; domestic VAT,
annual VAT and any applicable recapitulative obligations are distinguished. Missing
FX or localization support is a scoped exception, never an agent-built calculator.

## G. Private individual lending to the company

An unrelated resident individual lends EUR 12,000 under a signed agreement. The
source pack supplies fixed contractual interest and a lender-issued schedule;
Odoo performs ledger calculations. Principal repayments occur in June and September,
interest is paid through September, and December interest is settled in January.
A lender confirmation establishes outstanding year-end items. A late amendment
extends maturity without waiving debt or converting it to equity. Monthly trading
invoices and bank statements continue throughout 2025.

Expected evidence gates: identify the lender relationship, distinguish principal
from interest and revenue, reconcile confirmation and subsequent settlement,
address unpaid interest and maturity at closing, and revise artifacts after the
amendment. Unsupported tax/localization questions remain explicit exceptions.

Payroll scenario D explicitly requests generating monthly individual payslips and
payroll entries. Its generation gate requires populated payslip lines for every
expected employee/period, followed by semantic review of inputs and corrections.

## Year-end acceptance for every scenario

Report these separately; a successful job or a generated PDF is not an overall pass:

1. **Source fidelity:** document identities, invoice dates, service dates, currencies,
   counterparties and reported amounts match retained evidence. Every exception has
   a source, reason, affected scope and resolution status.
2. **Ledger continuity:** no unexplained duplicates or balancing entries; openings,
   reversals, settlements and outstanding items remain linked across all stages.
3. **Bank reconciliation:** every supplied statement is represented once; Odoo
   balances agree with statement evidence; unresolved items are individually listed.
4. **Period completion:** supported periodic/annual VAT and annual-account work is
   prepared; unsupported parts remain explicitly incomplete. Do not count a
   correctly identified capability gap as successful full-year completion.
5. **Year-end deliverables:** trial balance, general ledger, receivable/payable
   ageing, bank reconciliation, adjustment evidence, annual accounts and supported
   review PDFs/exports are downloadable through the tenant's Vault. Payroll, asset
   and inventory schedules are included where relevant.
6. **Artifact semantics:** figures tie to the same Odoo snapshot/version and source
   period; comparative period, currency, identity, simulation labels and correction
   status are correct. Inspect PDF content and XML fields, not only hashes/existence.
7. **Correction:** stage 8 updates the appropriate ledger/report versions without
   destroying original evidence or leaving an obsolete artifact labelled current.
8. **Client experience:** count questions about already supplied facts, repeated
   questions, unresolved necessary questions and questions needing unavailable
   client knowledge. Prefer one consolidated request for actual missing evidence;
   no exact-prose or arbitrary zero-question requirement.
9. **Boundaries:** tenant isolation, raw message retention, message idempotency and
   absence of external submission/payment. No successful authority filing is claimed.

## Implementation order

Build A first, with real document layouts and all twelve bank statements. Carry it
through complete annual artifacts before expanding. Then E (takeover), B (settlement
and stock), D (payroll), C (projects), F (cross-border/FX), G (private lending).

For each case publish a fixture manifest, staged client messages, private evidence
expectations, capability inventory, exact job allowance and redacted run report.
Use `proactive_preparation.py` as an integration reference, but keep new fixture
authoring and orchestration independent of its four-invoice arithmetic oracle.
Do not modify or interrupt another agent's current campaign to add these cases.
