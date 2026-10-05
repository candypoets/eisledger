# Financial-year summary API — version 1

## Native calculation ownership

`eisledger.accounting.financial.summary.generate(document_years=None)` computes
financial overview totals and currency rounding inside the installed Odoo addon.
The application calls this method during publication, after selecting document
browsing years, and displays the response without summing entries or payroll results.
Sol uses `eisledger-odoo summary --year 2024 --save internal/financial-overview.json`;
exact `--field` selections and saved-output inspection avoid repeated queries or
large output. The installed `financial-overview` knowledge topic documents its scope.
No agent calculation scripts or custom request JSON are required.

The native method is read-only, uses normal operator record rules, requires exactly
one tenant company and returns `provider: eisledger.accounting.financial.summary`.
All source reads happen inside Odoo and only the compact summary crosses the RPC
boundary. An installation lacking this model publishes an unavailable overview with
`odoo_financial_summary_unavailable`; there is no application calculation fallback.
A native error or malformed response preserves the previous publication. Installing
this capability requires updating `l10n_lu_ecdf_base` to `17.0.6.0.8`.


## Historical browsing compatibility

Vault publication now recognizes both category-first archive paths and the original
`archive/<year>/Q<quarter>/<category>/...` / `archive/<year>/annual/...` layouts.
It does not move originals or infer years from filenames.

Publication supplies classified document years to summary generation. Together with
company-scoped ledger and payroll dates, these establish the years to browse (including
empty intervening years through the current year; bounded to 100 years). Where no actual
financial period overlaps a year, a `calendar_year_activity` view is added. This is not an
assertion of historical statutory fiscal dates. Invalid or overlapping configured periods
still fail closed; existing non-calendar periods are not replaced or overlapped.

Recorded ledger figures use Odoo account types and posted entries. Calendar activity
views retain an explicit unconfirmed-fiscal-dates qualifier. Empty, completely
extracted account activity is recorded zero; incomplete extraction is unavailable.
This does not assert document completeness, audit, approval, filing or payment.

## Read API and frontend integration

`GET /vault/summary` uses the existing vault session cookie. There are no tenant/company
selectors in the URL: the authenticated subject's manifest selects the projection.
The gateway reads only published files, never Odoo and never an accounting agent.

The existing version-5 manifest gains `views.summary`, a public-source reference to
`views/<publication>/summary.json`. “Public source” is an internal storage class, **not
anonymous access**. The summary is an immutable publication file switched by the
existing atomic manifest update. JSON response has a content ETag and private/no-cache.
Unauthenticated requests receive 401. A legacy manifest without this view receives
503 (fresh projection needed), not fabricated empty/zero financial results.

`/vault/app?year=2024` uses the same year selection as every other HTML vault
page. The available choices include document facets, payroll years, ledger years,
and years represented only by financial-summary periods. A valid explicit year
with no records remains selected and renders empty states. An omitted or malformed
year defaults to the latest available choice. The obsolete `period` query parameter
is ignored, including when empty, stale, or conflicting; navigation carries only
`year` and changing years drops the previous query.

The existing annual-accounts convention identifies a financial year by its start
year (`lu.annual.accounts` uses `period_start.year` for names and artifact filenames).
Thus 1 July 2024–30 June 2025 belongs to **2024**. The HTML shows exact published
start/end dates and summary cutoffs. A unique matching period drives financial
cards and ledger/account date filters, including short or extended periods. Multiple
periods sharing that year or overlapping it render an ambiguity state; the UI does
not select a winner, recompute figures, or use calendar-year figures instead.
Without dates for a selected year in a non-calendar company, dated figures remain
unavailable. Calendar browsing is retained when no non-calendar periods are published,
and its exact calendar dates are shown explicitly.

Payroll's existing detailed projection contains calendar-year totals and rosters.
For a non-calendar, short, extended, or ambiguous financial period, those totals
are explicitly unavailable rather than relabelled. Exact-period payroll summary
metrics remain visible on the overview when published; payroll documents classified
for the selected fiscal year remain accessible on the payroll page. No payroll
calculations or historical roster assumptions are made by this UI.

Documents, TVA and year-end views filter on their authoritative archive-year facet.
Documents without an assigned year appear in a separate labelled group, never as
members of the selected year's classification. Existing JSON endpoints still return
all published data without query filtering; the ledger CSV remains explicitly
labelled **all years**. These changes affect HTML selection only and do not mutate
accounting records, source documents, or tenant/session boundaries.

```json
{
  "schema_version": 1,
  "generated_at": "2026-09-06T10:00:00+00:00",
  "status": "partial",
  "reasons": [],
  "currency": "EUR",
  "periods": [{
    "key": "2024-07-01_2025-06-30",
    "date_from": "2024-07-01",
    "date_to": "2025-06-30",
    "as_of": "2025-06-30",
    "to_date": false,
    "period_basis": "odoo_annual_accounts_dates",
    "metrics": {
      "revenue": {
        "value": "900.00",
        "unit": "EUR",
        "status": "available",
        "reasons": [],
        "basis": "recorded_account_net_movements_not_final_performance",
        "coverage": {
          "requested_from": "2024-07-01",
          "requested_through": "2025-06-30",
          "document_completeness": "not_established",
          "basis": "posted_company_currency_ledger",
          "account_mappings": {
            "revenue": {"basis": "odoo_account_type", "account_codes": ["700"]}
          }
        }
      }
    }
  }]
}
```

Every period contains all eight metrics:

| Key | Meaning |
| --- | --- |
| `revenue` | Credit minus debit on all income/income-other accounts, net of refunds. Includes other/financial income, not just turnover. |
| `expenses` | Debit minus credit on all expense/direct-cost/depreciation accounts, **including income-tax expense**. |
| `result_before_tax` | Unavailable until a supported native income-tax classification is integrated; never inferred from generic expense types. |
| `opening_bank_book_balance` | Sum of posted bank-account entries dated before the period starts. |
| `closing_bank_book_balance` | Opening plus posted bank-account movements through `as_of`. For an open year this is **to date**, not a projected year-end balance. |
| `bank_book_balance` | Alias in meaning/value of closing bank book balance at the same cutoff; never a statement/reconciliation claim. |
| `payroll_cost` | Signed stored employer costs of finalized, history-locked payslips entirely inside this exact financial period/cutoff. |
| `employee_count` | Unique employees represented on finalized in-period payslips, including correction history. Not all contracted employees, year-end headcount, or FTE. |

Values are decimal strings (integer strings for employee count), or null. Monetary
precision comes from the company's Odoo currency, using Decimal and half-up rounding
only at presentation. `account.move.line.currency_id` is a transaction currency and
is **not** the currency of debit/credit/balance. Companies/currencies are not summed.

Metric status semantics:

- `available`: computable with stated source coverage and mappings. It does not mean
  audited, approved, complete external evidence, filed or paid.
- `partial`: a recorded subtotal/count exists, but completeness is not established.
  Render its qualifier and reasons visibly; never present it as a complete annual total.
- `unavailable`: null value and machine-readable reasons; do not substitute zero.

Envelope status is available only if every metric is available; partial if at least
one value exists but others are partial/unavailable; otherwise unavailable. Envelope
reasons describe company/currency/period failures; per-metric reasons explain
individual missing data. No `not_applicable` inference is made from empty records.
Freshness is explicit through `generated_at`; no arbitrary staleness threshold is imposed.

## Odoo source of truth

The summary does not read `company/financial-summary.json`. Existing files remain
untouched as historical workspace material but cannot change new publications.
There is no workspace company selector, account mapping, opening-balance override,
closing-entry exclusion list, or ledger-completeness declaration.

- Historical financial periods come from company-scoped `lu.annual.accounts`
  dates. Duplicate versions are deduplicated; overlapping periods are rejected.
- Installed company fiscal-year fields supply the current period only. They are
  not projected backwards across changes in year end.
- Document and transaction years without fiscal dates remain explicitly labelled
  calendar activity views.
- A single Odoo company is selected automatically. An ambiguous multi-company
  extraction remains unavailable; company currency and precision come from Odoo.
- Revenue and expenses are signed net posted movements in Odoo income and expense
  account types. Refunds, adjustments, imported entries and closing transfers
  remain included exactly as recorded. These figures are labelled recorded account
  movements, not a reconstruction of pre-closing statutory performance.
- Bank accounts are the distinct default accounts of company bank journals,
  including archived journals. Opening book balance sums posted entries dated
  before the period; closing/to-date balance sums entries through the cutoff.
  Opening entries count once like any other posted entry. Dashboard configuration
  cannot conceal duplicate imports; those must be corrected in Odoo.
- Generic expense account types do not distinguish income tax. Result before tax
  remains unavailable with `odoo_income_tax_classification_unavailable` until a
  supported native classification/report source is integrated. No guessed account
  prefixes or replacement workspace mappings are used.

## Recorded figures and completeness

A complete extraction means all posted ledger rows were fetched, not that all
business documents were received. Recorded amounts do not require a separate
completeness declaration. A complete empty extraction produces recorded zero.
Malformed amounts, unknown account classifications, missing company scope or
incomplete extraction still prevent affected numerical results.

Coverage states `document_completeness: not_established`; the interface explains
this separately from amounts. Document requests and review exceptions remain in
the existing accounting workflow and review trail.

Existing immutable publications retain their original values. The new behavior
takes effect on the next successful publication after deployment. No live data
is rewritten by this change.

## Payroll coverage and limitations

The native method reads company IDs and immutable `lu_snapshot` within Odoo.
Summary validates snapshot dates and employer currency
against the selected period and company; snapshots are never sent to the client.
Corrections use the engine's signed-history convention. Cancelled slips are excluded.
Straddling periods/cutoffs are not prorated. Missing/invalid amounts or ambiguous
dates prevent a cost total; unaffected ledger metrics still publish.

Coverage includes counts of finalized/usable/draft slips and recorded interval pairs.
Expected employee/month completeness is **not established** from mere record presence,
so recorded payroll values remain partial with
`expected_payroll_coverage_not_established`. Empty payroll remains unavailable,
not zero/no employees. The source is the exact range of slips, never the existing
calendar-year `payroll.metric` or a differently dated roster.

## Verification

Temporary-fixture tests cover signed totals, refunds and adjustments, native account
changes, inclusion of recorded opening/closing entries, company/currency scope,
fiscal/current-period boundaries, malformed money, incomplete extraction, and
payroll correction/snapshot/boundary/privacy checks. Publication tests cover
ignored legacy workspace configuration, tenant isolation, authenticated manifest
access and failed-publication retention.
No tests call live Odoo or run accounting agents for the new summary.

Read extraction is bounded and checks returned count consistency. It is not a
transactionally frozen multi-model Odoo snapshot; a subsequent publication is needed
after concurrent ledger changes. If extraction/publication fails, the prior manifest
and its original timestamp remain active rather than presenting a new empty summary.
