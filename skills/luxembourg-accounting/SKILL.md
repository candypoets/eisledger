---
name: luxembourg-accounting
description: Perform Luxembourg accounting and filing preparation using the tenant Odoo instance, its installed localization guidance, and retained evidence. Use for bookkeeping, TVA, payroll, annual accounts, and accounting correspondence.
---

# Luxembourg accounting

Establish the facts and classifications from the evidence, fill the appropriate
Odoo fields, invoke its operations and verify the returned results. Odoo owns all
accounting calculations, rate application, rounding and report totals. The agent
must not calculate independently, including through scripts or spreadsheets.
AGENTS.md defines the operating mandate and authority boundary.

Consult localization guidance to identify required inputs, category/product choices,
fiscal context and available operations. Routine entry does not require studying
rate tables or formulas. Read deeper implementation guidance only to diagnose a
specific discrepancy or unsupported operation.

## Discover before deciding

This skill supplies localization guidance, not a second execution loop. Reuse
the workbench's prepared context and contracts. For an unfamiliar treatment:

1. Use the request, trusted preparation clock and retained evidence. Query
   `eisledger-odoo context` only for a missing or changed tenant detail.
2. Use the supplied knowledge catalog, or `eisledger-odoo knowledge` if absent.
   Read a needed topic with `eisledger-odoo knowledge TOPIC`. The response
   includes module versions, document hashes, scope and live field/method metadata.
   Start with `bookkeeping` for account selection, `vat-regime` for company setup,
   and the listed TVA, payroll or annual-account topics for those workflows.
3. Inspect the relevant company, transaction, period or employee records and prior
   source evidence. Use the Odoo skill for queries and mutations. Distinguish
   module documentation from tenant facts: neither an available tax/account nor
   an old posting proves that its treatment applies to the new transaction.
4. Populate evidenced product/category, counterparty, period, quantity, price and
   other required inputs. Let configured Odoo taxes and fiscal-position mappings
   determine the calculated result. An account/category label alone may not supply
   all required transaction facts. If classification is uncertain, consult the
   relevant guidance and [official-source reference](references/official-sources-and-forms.md).
   If Odoo lacks the mapping or calculation, retain supported inputs and record a
   localization/configuration exception; never substitute an agent calculation.

If the knowledge endpoint is absent, inspect installed `ir.module.module` records
and actual model fields before using the source guidance under
`/opt/eisledger/odoo_addons/<module>/knowledge/`. Its `index.json` identifies topic
resources, including coverage documentation. In Odoo 17, `latest_version` is the
version recorded in the database and `installed_version` is the version on disk.
Do not describe a bundled source copy as verified deployed capability. Continue
unaffected work and record the deployment gap; do not ask the client to fix it.

## Execute and verify

Use the accounting-workbench skill for execution and handoff.
[Completing accounting work](../odoo-accounting/references/completing-work.md)
supplies outcome checks and dependency boundaries when needed; it is not another
mandatory read. Use the references below for the applicable accounting question.

Use the localization's supported operations and inspect their results. Retain the
applicable guidance/module version, source evidence, actual Odoo references and
Odoo-computed control totals in the workpaper. Use Odoo calculations and generators
for every derived amount. Transcribe amounts explicitly stated in evidence as source
facts; do not derive a missing net, tax, gross, rate or adjustment yourself. Compare
Odoo's returned amounts with the document and investigate differences through Odoo
inputs/configuration. Preserve an unresolved mismatch rather than forcing agreement.

Read structured diagnostics in context and assign blockers using the shared
method. Document ordinary accounting judgment instead of turning every reasonable
choice into a client question.

## Application references

These describe Eisledger's evidence and communication workflow, rather than
maintaining a second localization manual:

- [Client takeover](references/client-takeover.md): recover company context and prior books.
- [Public company research](references/company-research.md): STATEC lookup, matching,
  pagination and source provenance; read when establishing identity or retrieving history.
- [Evidence archive](references/evidence-archive.md): canonical paths, source preservation,
  document completeness and authority-correspondence linkage.
- [Period close](references/period-close.md): coordinate ledger completeness and preparations.
- [Unsupported bank lines](references/unsupported-bank-lines.md): ask by email and classify
  undocumented lines as salary, dividend or withdrawal.
- [Direct tax and social correspondence](references/direct-tax-and-social.md): investigate
  obligations beyond the installed generators.

Load only the reference needed for the current work. Filing results use the shared
preparation contract in AGENTS.md. Local generation or validation does not establish
external review, filing, signature or payment.
