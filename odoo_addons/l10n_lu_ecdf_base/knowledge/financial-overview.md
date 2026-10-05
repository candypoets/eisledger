# Financial overview

Use `eisledger-odoo summary --year 2024 --save internal/financial-overview.json`
to retrieve the financial overview directly from Odoo. `--year` selects the start
year of a native returned period. It does not change dates or recompute values.
Use `--field /periods/0/metrics/revenue` to request one metric. Reuse the saved
output with `inspect --saved` and its SHA when further details are needed.
Never sum ledger entries, assemble calculation scripts, or estimate missing totals.

Native API: `eisledger.accounting.financial.summary.generate(document_years=None)`.
One tenant company is required. Normal Odoo operator permissions apply. This is a
read-only method: it does not post, configure accounts, create reports or file.
Optional document years are a bounded list used only for provisional browsing
coverage; omit them for an operator overview of established fiscal periods.

The response is schema version 1, with provider, company ID, generation timestamp,
currency, exact period dates, as-of dates, metric values as rounded decimal strings,
status, reasons and coverage. All aggregation and rounding execute inside Odoo.
Revenue and expenses follow native account types; bank balances follow bank-journal
accounts and include posted opening entries. Foreign transaction currencies do not
replace company-currency balances. Payroll uses finalized stored employer costs,
including signed reversals, and distinct employees on those finalized payslips.

Totals describe recorded activity. They do not establish complete source intake,
reconciliation, expected employee/month coverage, final profitability or filing
readiness. Income-tax classification is currently unsupported: result before tax
stays unavailable with its precise reason. Missing native capability is a
localization/configuration gap, never a reason to calculate in the agent.
