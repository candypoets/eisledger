---
name: odoo-accounting
description: Execute and verify bookkeeping in the Eisledger tenant-bound Odoo company, including partners, customer invoices, supplier bills, credit notes, journal entries, payments, bank activity, reconciliation, corrections, lock dates, Luxembourg localization, reports, and audit links. Use before any Odoo accounting inspection or mutation.
---

# Odoo accounting

Use Odoo to implement an accounting treatment, not to determine Luxembourg law or tax
treatment. Read the Luxembourg accounting skill and its relevant reference when the
treatment, filing requirement, or evidence classification is not already established.

Prefer the installed ledger, native tax recognition, reconciliation, fiscal-period
helpers and supported generators over independent calculations or duplicated
configuration. Inspect actual models, fields and versions; documented Enterprise
features may not be installed. Use supplementary workpapers for real gaps and
evidenced adjustments, without replacing available Odoo accounting results.

## Start every Odoo task

1. Run `eisledger-odoo context` and confirm the expected company, Luxembourg country,
   currency, and one visible company.
2. Inspect the relevant records and search for duplicates before creating anything.
3. Identify the source evidence, intended accounting treatment, period, journal, partner,
   currency, taxes, and expected control total.
4. Load only the relevant reference:
   - Record creation, posting, correction, and verification: [record-operations.md](references/record-operations.md)
   - Payments, bank activity, and reconciliation: [payments-and-reconciliation.md](references/payments-and-reconciliation.md)
   - Luxembourg localization and filing data: [luxembourg-localization.md](references/luxembourg-localization.md)
   - Luxembourg payroll: [luxembourg-payroll.md](references/luxembourg-payroll.md)
5. Execute the supported work, read the result back, and record the Odoo model, record
   reference, action, and evidence path in the audit summary.

## Fiscal-year report paths

Write generated accounting documents and workpapers to
`/workspace/reports/<category>/<fiscal-year>/`. Use the fiscal year established from the
assigned company's configuration and the supported accounting period. Never guess the
year or rely on a filename to establish it. If it is genuinely unknown, write the output
under `/workspace/reports/<category>/undated/`, record the dating exception, and request
the missing fact when necessary. The vault derives its year facet from this path only.

For payroll, always add the payroll period below the year:
`/workspace/reports/payroll_social/<fiscal-year>/<period>/`. Use `YYYY-MM` for monthly
payslips and declaration outputs and `annual` for the CCSS annual statement. For generated
AGM, dividend-voucher, and dividend-withholding documents, use
`/workspace/reports/annual_accounts/<allocated-fiscal-year>/profit_allocation/`; the AGM's
later signature or meeting date does not change the allocated fiscal-year facet.

## Tenant-bound command

```text
eisledger-odoo call MODEL METHOD --args-json 'JSON_ARRAY' --kwargs-json 'JSON_OBJECT'
```

The command is already bound to the assigned tenant database and validates its mounted
secret. Never read or expose the secret. Never attempt to select a database through an
alternative client.

## Operating rules

- The agent has full accounting access inside this tenant. Post, reverse, reconcile,
  register payments, configure, and lock periods when the evidence and requested workflow
  support those actions.
- Never reduce or remove a company lock date unless an explicit instruction from the
  verified client routing identity requires it. Advance a lock date only when explicitly
  requested and after completed close controls; record the source Message-ID, previous
  value, new value, reason, and requesting identity.
- Do not leave supported work artificially incomplete merely because it changes Odoo.
- Use stable business identifiers and search domains to make repeated jobs idempotent.
- Do not create a second partner, invoice, bill, payment, or statement line when an
  equivalent record already exists.
- Do not create a second payslip for the same payroll request key. Payroll uses the same
  evidence and exception workflow as other accounting work: calculate and complete every
  supported employee, and request only the facts that block the affected employee or
  output. A recorded payroll knowledge version is optional context, never a calculation
  gate.
- Use accounting-safe corrections that preserve history. Do not hide a posted fact by
  deleting or rewriting it when a reversal or credit note is appropriate.
- For bulk work, inspect counts and a representative sample before mutation, then verify
  counts and control totals afterward.
- Never let a convenient Odoo tax, account, or fiscal-position default replace documented
  transaction treatment.
- Record uncertainty as a precise exception; continue other supported work.

Odoo records prove what was entered in the ledger. They do not prove that an external eCDF,
LBR, MyGuichet, bank, or authority submission occurred.
