# Financial-year summary API — version 1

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

These provisional views may expose partial net movements in income and expense accounts,
with basis `recorded_account_net_movements_not_final_performance`. Opening and closing
transfers have not necessarily been identified; the UI labels this distinction explicitly.
Malformed rows, unsupported mappings and company/currency ambiguity still disable values.
No records means unavailable, not zero. All available provisional values carry
`financial_year_dates_unconfirmed` and partial status. Bank balances and final profit retain
their existing stricter controls. Established financial-period calculations are unchanged.

Implemented backend contract; no deployment or production refresh is part of this work.
TVA, dividends, review questions, filing, approval and payment status are deliberately absent.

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
  "policy_sha256": "<sha256 of the company metadata file, or null>",
  "periods": [{
    "key": "2024-07-01_2025-06-30",
    "date_from": "2024-07-01",
    "date_to": "2025-06-30",
    "as_of": "2025-06-30",
    "to_date": false,
    "period_basis": "workspace_company_financial_period",
    "metrics": {
      "revenue": {
        "value": "900.00",
        "unit": "EUR",
        "status": "available",
        "reasons": [],
        "basis": "posted_income_all",
        "coverage": {
          "requested_from": "2024-07-01",
          "requested_through": "2025-06-30",
          "ledger_from": "2023-01-01",
          "ledger_through": "2025-06-30",
          "basis": "posted_company_currency_ledger",
          "account_mappings": {
            "revenue": {"basis": "explicit_account_codes", "account_codes": ["700"]}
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
| `result_before_tax` | Revenue minus expenses plus the explicitly mapped income-tax expense subset. Never inferred from generic account types alone. |
| `opening_bank_book_balance` | Aggregate mapped bank book balance before the first day's operating movements. |
| `closing_bank_book_balance` | Opening plus mapped bank movements through `as_of`. For an open year this is **to date**, not a projected year-end balance. |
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
reasons describe company/currency/period/policy failures; per-metric reasons explain
individual missing data. No `not_applicable` inference is made from empty records.
Freshness is explicit through `generated_at`; no arbitrary staleness threshold is imposed.

## Financial-period and company source

1. `company/financial-summary.json` may supply explicit, nonoverlapping financial
   period dates. They support changed year ends, short first years and extended years
   (maximum 732 inclusive days per period, maximum 100 periods). The stable key always
   contains both dates; no calendar-year coercion occurs.
2. Without configured periods, existing `lu.annual.accounts` records supply their
   company-bound `period_start`/`period_end`; duplicate versions are deduplicated.
   Only the dates are used, not any implied filing/approval/completeness status.
3. Where installed, Odoo `res.company.fiscalyear_last_month/last_day` also supplies
   the **current** period. That setting is never projected backwards over history.
   Overlapping annual-account dates prevent an automatic current-period addition.
4. Without a dated source, `financial_periods_missing` is returned. Free-text
   `profile.json.fiscal_year_end` is not guessed into historical dates.

An unambiguous single Odoo company can be selected automatically. Multiple companies
require `company_id` in the metadata. Ledger/payroll rows must carry matching company
IDs; a transaction currency or email address never identifies the company.

## Company metadata and coverage facts

The accounting operator can maintain this ordinary tenant workspace file from the
available company records. No new privileged service, independent certification,
human approval prerequisite, or Odoo write operation is introduced. Missing facts
remain unavailable/partial; do not invent assertions just to light up dashboard cards.
Nothing creates this metadata in existing tenants or refreshes their vault automatically
as part of this change.

Example (account codes/move IDs are illustrative, **not Luxembourg defaults**):

```json
{
  "schema_version": 1,
  "company_id": 1,
  "periods": [{
    "date_from": "2024-07-01",
    "date_to": "2025-06-30",
    "mappings": {
      "revenue": ["700"],
      "expenses": ["600", "680"],
      "income_tax": ["680"],
      "bank": ["513"]
    },
    "coverage": {
      "ledger_from": "2023-01-01",
      "ledger_through": "2025-06-30",
      "classifications_complete": true
    },
    "opening": {"mode": "full_history", "date": "2023-01-01"},
    "imported_opening_move_ids": [7],
    "pnl_closing_move_ids": [8]
  }]
}
```

- Optional revenue/expense mappings default to explicit Odoo account types:
  `income`, `income_other`; and `expense`, `expense_direct_cost`,
  `expense_depreciation`. Explicit mappings must cover all those accounts, including
  unused accounts, so adding an unmapped account cannot silently shrink totals.
- PBT additionally requires explicit complete revenue/expense mappings and an
  explicit `income_tax` subset (`[]` is a supported explicit no-tax-account mapping).
  No PCN prefix, tax name, or journal-name heuristic is used.
- Bank defaults to the distinct default accounts of the company's `type=bank`
  journals, including archived journals. Cash journals, outstanding-payment accounts,
  and bank suspense are not automatically counted. Explicit bank mappings may use
  `asset_cash` or `liability_current` accounts (e.g. an evidenced overdraft mapping).
- `classifications_complete` asserts the listed imported-opening and P&L-closing
  move IDs are exhaustive for the source history used. Both arrays are required,
  even when empty. IDs must exist in the selected company's posted extraction and
  cannot overlap. Ordinary refunds, reversals and year-end adjustments stay included.
- `ledger_from`/`ledger_through` assert continuous supported ledger coverage, not
  merely the first/last date with a transaction. Missing/incomplete flow coverage
  yields a visibly partial recorded subtotal, or null if no relevant records exist.
- `full_history` means bank history from a known zero-origin date. Imported opening
  duplicates are excluded; a non-opening bank entry before that claimed origin is
  a conflict, not silently discarded.
- Alternatively use `opening: {"mode":"opening_snapshot", "date":"2024-07-01",
  "move_ids":[7]}`. This asserts a complete bank opening snapshot at the beginning
  of the anchor day; its move IDs must be among `imported_opening_move_ids` and dated
  exactly on the anchor. Add it once, ignore preceding history, then add subsequent
  non-opening bank movements (including operating movements on the anchor day).
  The anchor must precede or equal the requested period start. Other imported
  opening duplicates are never added again.
- Bank balances require continuous history from the origin/snapshot through the
  requested cutoff. Unknown origins/gaps produce null, not a partial sum pretending
  to be a balance. Opening and closing are evaluated independently.

Metadata is size-bounded, rejects symlinks/invalid JSON/version, and is hashed in
the response. It contains accounting facts only; there are no executable expressions.
No workspace paths, raw payroll snapshots, personal names or internal move IDs are
published in the summary. Per-metric coverage exposes the account codes/basis used.

## Payroll coverage and limitations

The existing read-only extraction now also supplies company IDs and immutable
`lu_snapshot` internally. Summary validates snapshot dates and employer currency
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

Temporary-fixture tests cover signed trial-balance totals, income-tax mapping,
refunds and adjustments, ignored P&L closing transfers, full-history versus imported
opening snapshots, bank opening-plus-movements reconciliation, company/currency
scope, fiscal/leap/current-period boundaries, missing coverage and malformed money,
payroll correction/snapshot/boundary/privacy checks, bounded metadata loading,
authenticated manifest API, raw selection forwarding and failed-publication retention.
No tests call live Odoo or run accounting agents for the new summary.

Read extraction is bounded and checks returned count consistency. It is not a
transactionally frozen multi-model Odoo snapshot; a subsequent publication is needed
after concurrent ledger changes. If extraction/publication fails, the prior manifest
and its original timestamp remain active rather than presenting a new empty summary.
