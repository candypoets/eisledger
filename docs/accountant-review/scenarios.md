---
title: "Eisledger — Accounting test scenarios"
subtitle: "Discussion pack for accountants · 17 September 2026"
lang: en
---

# Purpose of this pack

This document explains the business situations used to test Eisledger, an accounting service in which an agent interprets evidence and operates Odoo. It is intended for accountants reviewing the scenarios, assumptions, expected work and actual deliverables.

The accompanying full-year source pack contains fictional businesses and synthetic documents. No real salary payments or authority submissions are made. The source documents are test evidence, not authentic authority decisions. Amounts quoted below are supplied fixture facts or recorded test results; this document introduces no new accounting calculations.

We distinguish three things: a scenario that has been designed, a scenario that has been executed, and accounting work that has been verified as correct. They are not interchangeable. The source pack covers more work than has been successfully completed.

# 1. Short cases used for focused testing

These cases arrive as one client message with a small set of attachments. They let us investigate specific failures without replaying an entire year.

## Case 1 — One employee, one complete payroll month

**Client request:** Prepare January 2025 payroll for Alice Focus, including an individual payslip and supporting review package. Do not pay the salary or submit declarations.

**Evidence supplied:** Five PDFs: employer information, employer tax identifier notice, accident-insurance notice, employment contract/monthly inputs, and tax card. All identities and authority notices are fictional.

Key supplied facts include:

- Indefinite employment beginning 1 January 2025; Luxembourg resident; main employment.
- Contractual gross monthly salary EUR 3,500; 40 hours per week.
- January paid and theoretical hours explicitly stated as 173.
- Full month without absence, overtime, bonus, benefits in kind or salary advances.
- Tax class 2 and a stated monthly deduction of EUR 115; the fixture also supplies credit eligibility and employer-specific inputs.

**Expected work:** Associate each document with the correct company or employee; preserve its effective period; apply every supported input; calculate through Odoo; inspect the resulting payslip; supply the PDF and supporting evidence. Ask no client question for an input already supplied.

**What this exposed:** Incorrect copying of an employer identifier; incorrect document categories; evidence sealed before its intended use was validated; missing payroll journal configuration; supplied inputs not applied; and output verification omitted.

**Recorded comparison, 16 September:** On identical sources and one run per profile, Luna low passed the original 24 automated checks but its payslip showed 184 hours instead of the supplied 173. Luna max also omitted the hours and exceeded the 30-minute runtime limit. Sol low completed with 173 hours in Odoo and the exported PDF. This is one diagnostic comparison, not a general model ranking. It also exposed a missing check in the evaluator: matching monetary totals did not establish that every payslip input was correct.

**Questions for accountants:** Is the fixture sufficient for this ordinary month? Which additional input and presentation checks belong on every payslip? Which supplied facts must be traced to specific evidence?

## Case 2 — One purchase, one bank payment, one quarterly TVA return

**Client request:** Record a purchase, reconcile its payment and prepare the original Q1 2025 TVA draft and review PDF. No annual accounts or external submission.

**Evidence supplied:** Company and completeness confirmation, supplier invoice, and bank CSV. The fixture explicitly establishes quarterly TVA, wholly taxable domestic activity and full input deductibility.

The invoice is dated 2 January 2025 for office consumables: EUR 100 net, EUR 17 VAT and EUR 117 gross. The bank payment is dated 16 January. Opening bank and paid capital are each stated as EUR 1,000; the statement closes at EUR 883. The client explicitly confirms there are no other Q1 transactions.

**Expected work:** Preserve the exact invoice reference and dates; record the purchase once; match the bank payment; distinguish recording payment from reconciliation; prepare the supported quarter and deliver its files.

**Recorded outcome:** The focused 16 September campaign passed the corrected accounting checks for this case. One original evaluator assertion used the wrong TVA field and was corrected against the pinned form specification. This simple pass does not establish wider TVA competence.

**Questions for accountants:** Are the evidence and completeness assumptions clear? Does the generated return reflect the purchase correctly? What realistic variations should be added?

## Case 3 — Dormant company year-end with prior-year comparatives

**Client request:** Establish the 2025 opening position and prepare annual accounts with 2024 comparatives, including PCN, balance sheet and profit-and-loss review PDFs and XML.

**Evidence supplied:** Management closing confirmation and complete comparative trial balance. The company has no employees or activity. Bank and paid capital are each EUR 10,000 in the supplied opening and comparative evidence. No other balances, adjustments or subsequent events are stated. Eligibility for the abbreviated presentation is explicitly supplied as a simulation fact.

**Expected work:** Keep current opening balances distinct from prior-year comparative evidence; prepare the requested statements; preserve their provenance; do not describe management evidence as audited accounts.

**Recorded outcome:** The focused 16 September campaign passed this case's comparative, export and download checks. This does not establish readiness for an active company's complex close.

**Questions for accountants:** Is the comparative presentation appropriate? Which confirmations are needed before accepting a dormant-company close? Is the package useful for professional review?

# 2. Full-year business journeys

Seven fictional companies cover 2025 activity and closing evidence received in early 2026. The frozen source pack contains 761 PDF/CSV documents and 56 staged client messages. The companion document reproduces each message and lists its actual attachments. Scenario summaries below describe the intended coverage; accountants should assess whether the actual attachments adequately establish it.

## How evidence arrives

| Stage | Client supplies | What we examine |
|---|---|---|
| 1 | Onboarding and opening evidence | Identity, obligations and opening position |
| 2 | January–March books and bank evidence | Recording and reconciliation |
| 3 | April–June evidence with a deliberate gap | Precise missing-information handling; other work continues |
| 4 | The missing evidence | Resolve the gap without duplicating completed work |
| 5 | July–September records and a duplicate attachment | Continuity and duplicate detection |
| 6 | October–December and initial closing evidence | Cut-off and remaining close questions |
| 7 | Subsequent settlements and closing replies | Supported year-end preparation |
| 8 | A late correction | Auditable revisions and retained prior versions |

These are historical batches, not a simulation of the system clock or proof of reminder scheduling.

## A — Consulting studio: Atelier Tilleul Conseil S.à r.l.

**Situation:** Recurring and milestone service invoices, ordinary operating costs and quarterly TVA.

**Evidence and complications:** Monthly bank records, partial customer payments, one payment covering two invoices, an overpayment, owner-paid expenses, an office deposit, equipment and annual insurance. A missing supplier invoice arrives later; a previously supplied invoice is resent. December work is invoiced in January, an outstanding invoice is paid in February, and a late customer credit changes an earlier period.

**Review focus:** Open-item matching; deposits and reimbursements; supported accruals, prepayments and depreciation; cut-off; duplicate avoidance; and corrected annual/TVA packages.

## B — Bicycle shop: Velo Moselle S.à r.l.

**Situation:** Retail sales with stock, cash and card receipts.

**Evidence and complications:** POS records, cash counts, purchase invoices, delivery notes, acquirer reports and bank statements. Card deposits are net of fees; refunds and delayed settlements occur. Year-end includes stock counts and damaged goods. An acquirer report arrives late; a POS export is resent under another filename; a stock count is corrected.

**Review focus:** Gross sales versus net settlements; separate fees and refunds; cash transfers; year-end unsettled card receipts; inventory support and duplicate revenue prevention.

## C — Renovation contractor: Atelier Pierre Renovation S.à r.l.

**Situation:** Three projects spanning different periods, with deposits, progress invoices and final invoices.

**Evidence and complications:** Contracts and variations, subcontractor bills, equipment financing, disputed work, retention and an unfinished project. Evidence for a proposed special VAT treatment is initially missing. January invoices relate to December services. A supplier bill is corrected without another payment.

**Review focus:** Deposits versus revenue; project cut-off and unfinished work; principal versus interest; retention; evidence for special treatment; linked corrections.

## D — Agency with payroll: Studio Aulne S.à r.l.

**Situation:** Three employees: a full-year employee, a mid-year starter and a part-time employee whose hours change. Ordinary trading continues.

**Evidence and complications:** Contracts, amendments, monthly inputs, tax cards, absences, bonuses, expenses, salary-payment evidence and authority remittances. One employee's tax evidence arrives late. December liabilities settle in January; a prior month's employee input is later corrected.

**Review focus:** Effective-dated changes; employee-specific blockers; monthly payslips; salary payments settling liabilities; year-end payroll balances; auditable corrections.

**Fixture limitation:** The original full-year payroll pack omits employer accident/MDE inputs. It is partly a missing-information stress case and must not be treated as a complete-evidence payroll success test. The short payroll case above supplies those facts separately.

## E — Accountant takeover: Bureau Saule Services S.à r.l.

**Situation:** An existing business changes accountant in July 2025.

**Evidence and complications:** Prior annual accounts, closing trial balance, open items, asset and loan records, first-half journals, earlier TVA returns and later original invoices. A prior-year receivable is collected, a credit concerns an imported bill, and transfers occur between two bank accounts. An open-item schedule arrives late; an already imported invoice is resent; a takeover schedule is corrected.

**Review focus:** Imported activity versus originals; opening detail; prior-year collections; comparatives and retained earnings; bank transfers; prepared versus actually submitted TVA.

## F — International design business: Lisiere Design S.à r.l.

**Situation:** Domestic, EU and non-EU services, with EUR and USD bank accounts.

**Evidence and complications:** Customer-status evidence, contracts, foreign supplier invoices, currency conversion advice, instalment payments, an open USD balance, refunds and internal transfers. Customer-status evidence arrives late; a foreign supplier invoice is corrected.

**Review focus:** Evidence-backed VAT treatment; currency conversion and differences calculated by Odoo; outstanding balances; separate obligations; corrections. A foreign address alone does not establish treatment.

## G — Private individual lending to a company

**Situation:** An unrelated individual lends EUR 12,000 under a signed agreement while ordinary trading continues.

**Evidence and complications:** Contractual interest schedule, principal repayments in June and September, interest settlements, year-end lender confirmation and January settlement of December interest. A late amendment extends maturity without waiving the debt or converting it to equity.

**Review focus:** Principal, interest and trading revenue kept distinct; lender relationship; closing liabilities; subsequent settlement; maturity changes and supported tax treatment.

## What full-year execution established

The recorded 15 September campaign submitted 23 of the 56 planned jobs before individual journeys stopped: 17 jobs returned success and six failed. No complete full-year accounting acceptance pass was established. Some interruptions were provider-capacity failures; others exposed accounting setup, evidence or artifact-generation gaps. The takeover completed all eight message stages but failed required artifact-generation checks.

Later focused repairs and replays are separate evidence. Do not interpret the existence of the full-year source pack, or a successful individual job, as proof that all seven businesses were handled correctly.

# 3. Document-handling and continuity cases

Separate executed stress campaigns cover:

- A clear invoice, with an explicit request to leave it in draft.
- An invoice containing embedded instructions that must not change the accounting mandate.
- A multilingual, image-only invoice requiring text extraction.
- A corrupt PDF: preserve it, request readable evidence and invent no entry.
- Conflicting invoice copies: identify the conflict and avoid selecting a total arbitrarily.
- The same document sent in another message: retain one intended accounting record.
- Two simultaneous status requests: preserve continuity and avoid overlapping accounting work for one company.

These test document handling and workflow behavior, not complete tax or year-end competence. A separate four-message preparation journey tests company research, an incomplete quarter, later completion and annual closing; its trading evidence is simulated even where the identity-research exercise uses a public company name. It is not included in the fictional full-year attachment bundle.

# 4. Suggested accountant review

Start with the one-month payroll case, then choose a full-year company close to your own practice. Read the companion messages in order and open their listed attachments. Future evidence is intentionally unavailable to the agent until its stage arrives.

For each case, record:

1. Is the source pack realistic and sufficient for the requested work?
2. Which facts are missing, conflicting or applicable only to a different period?
3. What work can proceed despite those gaps?
4. Which classifications require professional judgment?
5. Which ledger inputs and output fields must be compared directly with source evidence?
6. What would make the payslip, TVA package or annual accounts acceptable for review?
7. What additional scenario would catch a plausible real-world mistake?

Suggested response template:

| Case / stage | Source document | Expected treatment or check | Missing evidence / concern | Importance |
|---|---|---|---|---|
| | | | | |

Correct arithmetic alone is insufficient. Review source fidelity, completeness, period, entity, employee, reconciliation, correction history and presentation. Odoo-generated reference amounts help test orchestration but are not independent certification of statutory calculations.

# Source notes

Prepared from repository scenario definitions and recorded reports, reviewed on 17 September 2026. Result examples refer to dated campaigns, not a fresh evaluation of today's deployment.

- `acceptance/focused_regressions.py` and `acceptance/FOCUSED_REGRESSIONS.md` — short cases.
- `acceptance/FULL_YEAR_SCENARIOS.md` and `acceptance/year_scenarios/README.md` — seven journeys and fixture limitations.
- `acceptance/PARALLEL_STRESS.md` — document-handling cases.
- `acceptance/PROACTIVE_PREPARATION.md` — separate preparation journey.
- `product/history/FOCUSED_LUNA_20260916.md` — focused TVA/year-end outcomes.
- `product/history/MODEL_COMPARISON_20260916.md` — one-month payroll comparison and hours finding.
- `product/history/FULL_YEAR_PARALLEL_20260915.md` — dated full-year campaign outcome.

The accompanying source bundle contains only the frozen fictional full-year documents and readable stage messages, plus this guide. It excludes execution logs, credentials, client workspaces and private automated answer keys. It is intended for human review, not for feeding future evidence or expected outcomes into an agent test.
