---
name: odoo-accounting
description: Discover and use the assigned Odoo instance's accounting knowledge, records, calculations, and generators. Use before inspecting or changing tenant accounting, payroll, or filing records.
---

# Odoo accounting

Odoo owns the ledger, tax/rate application and all accounting calculations. The
agent supplies evidenced facts and classifications, invokes Odoo operations and
reads their outputs. No independent arithmetic, calculation scripts, spreadsheets
or ad hoc formulas may replace Odoo, including for unsupported cases.

Use localization guidance to understand the input fields, configured categories,
fiscal context and operations needed for the task. Routine entry does not require
reading formulas or rate tables. AGENTS.md defines your administrator-equivalent
access and external authority boundary.

## Discover the installed system

```sh
eisledger-odoo context
eisledger-odoo knowledge
eisledger-odoo knowledge bookkeeping
```

Choose the relevant topic from the catalog. Topic responses contain module-owned
documents with hashes, database/code versions, coverage descriptions and actual
registry field/method availability. `upgrade_pending`, missing fields or absent
methods identify capability discrepancies to investigate, not missing client facts.
The catalog is a discovery aid, not a command allowlist or a prerequisite for
supported work. Knowledge versions are context, never a calculation gate.

Inspect other models and fields with the ordinary tenant-bound command:

```text
eisledger-odoo call MODEL METHOD --args-json 'JSON_ARRAY' --kwargs-json 'JSON_OBJECT'
```

Use `fields_get` for field help, selections and relations; `search_read` for
records; `read` for actual returned IDs. Inspect installed modules through
`ir.module.module` when a topic or capability is absent. Read the Luxembourg skill
for source-version fallback and official research when documentation has a gap.
Read only the relevant topic; linked source documents are also shipped under
`/opt/eisledger/odoo_addons/` for inspection. Check deployed versions before relying
on a worker's source copy. Never read or expose the mounted credential file.

## Work from records and evidence

Search stable business identifiers and prior postings before creation. Inspect the
source documents behind comparable entries before reusing their treatment. Choose
products/categories, accounts and fiscal-context inputs from transaction evidence.
Use configured product/account taxes and fiscal-position mappings for tax selection;
do not assume a generic category alone determines the rate. If an explicit tax
record is needed, use the applicable configured mapping, never an invented percentage.
Invoke Odoo's calculation, preparation and correction operations. Compare returned
amounts with source-stated amounts; use Odoo reports for reconciliation totals.
Read back records and verify signs, periods and artifact hashes.
Retain source linkage and the actual IDs returned by successful operations.

For payroll, use the discovered case setup and inspection APIs. Distinguish
configuration work, genuinely missing evidence and professional judgment using the
current case diagnostics. Complete every supported employee. Diagnose a calculator
limitation, preserve supported inputs and record the exact missing Odoo operation.
Do not calculate outside Odoo or hand-write a replacement formula to bypass the gap.

Preserve posted history through appropriate reversals and corrections. Changes to
lock dates follow the explicit-request rule in AGENTS.md. For bulk work, inspect
counts and representative records first, then verify the resulting counts and totals.

## Execution references

- [Record operations](references/record-operations.md): queries, posting and corrections.
- [Payments and reconciliation](references/payments-and-reconciliation.md): ledger payment
  recording and bank matching; this supplies no bank payment authority.
- [Evidence archive](../luxembourg-accounting/references/evidence-archive.md): canonical
  evidence/report paths and source metadata.

Localization, TVA, annual accounts and payroll procedures are maintained with their
Odoo modules and retrieved through `knowledge`, rather than duplicated in this skill.
