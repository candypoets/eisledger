---
name: luxembourg-accounting
description: Apply Luxembourg accounting and filing workflows for companies, including new-client onboarding and accounting takeovers, evidence and authority-correspondence classification, bookkeeping treatment, Luxembourg TVA/eCDF, ACD and CCSS support, annual accounts, LBR preparation, period close, filing-readiness review, and official-source verification. Use for any job involving Luxembourg invoices, receipts, bank evidence, tax or social-security documents, accounting periods, annual accounts, or filing artifacts.
---

# Luxembourg accounting

Use this skill for accounting treatment, required evidence and domain procedures.
AGENTS.md defines the mission and shared run workflow. Inspect existing Odoo facts
and calculations before reconstructing them; use the Odoo skill for execution and
verification. Odoo defaults are useful configuration, not substitutes for evidence
or the applicable Luxembourg requirements.

## Start each job

1. Read `/run/job/job.json`, `/workspace/company/profile.json`, relevant prior evidence,
   reports, and correspondence.
2. Identify the legal entity, fiscal period, document type, authority, requested outcome,
   and facts that remain uncertain.
3. Load only the references relevant to the job:
   - New client, accountant takeover, missing historical books or opening balances: [client-takeover.md](references/client-takeover.md)
   - Evidence filing or scanned correspondence: [evidence-archive.md](references/evidence-archive.md)
   - Laws, official guidance, forms, or changing requirements: [official-sources-and-forms.md](references/official-sources-and-forms.md)
   - TVA, VAT grids, recapitulative statements, or eCDF: [vat-ecdf.md](references/vat-ecdf.md)
   - Quarterly or annual close: [period-close.md](references/period-close.md)
   - Annual accounts or LBR package: [annual-accounts-lbr.md](references/annual-accounts-lbr.md)
   - Profit allocation, AGM minutes, or dividends: [profit-allocation-dividends.md](references/profit-allocation-dividends.md)
   - Payroll treatment and completeness: [payroll.md](references/payroll.md)
   - ACD direct tax or CCSS/payroll evidence: [direct-tax-and-social.md](references/direct-tax-and-social.md)
4. Record uncertainty as an exception and continue all work supported by available facts.

## Newly onboarded company or accounting takeover

Distinguish a newly incorporated company from an existing business changing
accountants. Establish the takeover date and recover available evidence before
asking for documents. Read [client-takeover.md](references/client-takeover.md) for
opening balances, assets, missing history and a consolidated client request.
Configure supported company facts in Odoo, including the VAT filing regime; keep
sources and unresolved items in the workspace. Missing historical records must
not stop supported current work or the client reply.

## Fiscal-year filing contract

File classified evidence under `/workspace/archive/<category>/<fiscal-year>/` and generated
accounting reports under `/workspace/reports/<category>/<fiscal-year>/`. Use the fiscal-year
identifier established from the company's fiscal-year definition and the supported document
or accounting period. The path is the authoritative year facet used by the vault; do not
expect the vault to infer a year from filenames or document contents.

When the fiscal year is genuinely unknown, use `undated` instead of inventing a year and
record the missing dating fact through the ordinary `needs_review` or `needs_client_input`
workflow. Complete unaffected classification and accounting work. The vault presents these
items in its **Needs dating** group.

Payroll is the required period-granular exception to the generic leaf layout: use
`archive/payroll_social/<fiscal-year>/<period>/` and
`reports/payroll_social/<fiscal-year>/<period>/`. Profit-allocation documents use the
financial year whose result is allocated, not the AGM document's calendar year. The
specific rules are in the payroll and profit-allocation references.

## Accounting principles

- Treat Odoo as the ledger and the filesystem as evidence, workpapers, and filing history.
- Link every material conclusion to source evidence and, where applicable, a bank movement,
  Odoo record, official source, and generated artifact.
- Classify a document by what it is, not by the email subject or sender alone.
- Choose the ledger account from the economic nature described by the invoice lines, not
  from the supplier name, filename, product default, or a single keyword. Inspect prior
  posted treatment for the same recurring service and prefer a consistent, specific PCN
  account when it remains supported by the current evidence. Do not force a residual
  `Other` account when a more specific account is clearly supported; when multiple
  defensible accounts lead to the same statutory presentation, document the choice and
  preserve consistency rather than blocking the work.
- Treat supplier mappings as company context, not universal truth. For example, a recurring
  invoice explicitly covering coworking access and a business address should be compared
  with the company's prior premises/coworking treatment before choosing between a specific
  building-rental account and a residual rental account. Split materially different invoice
  components only when the document provides reliable amounts and the distinction matters.
- Never convert an estimate, order confirmation, reminder, or payment proof into an invoice
  without invoice evidence.
- Determine VAT from the complete transaction: parties, countries, VAT identifiers,
  supply type, place-of-supply facts, exemption or reverse-charge basis, and deductibility.
- Keep overall work `status` separate from each `filing_preparations[].state`.
  Generated artifacts belong only to that preparation's `artifacts` list; local
  validation belongs in its evidenced checks. Supplied expert review, authority
  validation and submission evidence belongs in `external_evidence`. Distinguish
  `client_reported_submitted` from `externally_submitted` supported by a checked
  receipt; neither observation grants external authority.
- Use the requirement and official form applicable to the relevant period. Do not rely on
  a remembered rate, deadline, threshold, or prior-year template when it could have changed.
- Treat a previously accepted company XML as a regression fixture only when its origin,
  filing period, form/schema version, acceptance evidence, and sanitization are recorded.
  It can prove compatibility for a controlled test; it is not the legal or technical
  specification for a different period or company.

## Completion standard

Complete the requested bookkeeping or preparation when the evidence supports it. Produce
a concise exception list for unresolved facts. A period or filing package is ready only
when its evidence is classified, ledger impact is complete or explicitly excepted,
control totals are reproducible, required artifacts exist, and submission has not been
implied without external proof.
