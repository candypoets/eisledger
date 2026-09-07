# Profit allocation and dividends

Treat the approved AGM minutes as the controlling source document for a dividend workflow.
The ledger, annual profit, shareholder register, ownership percentages, tax rates, prior
minutes, and draft resolutions are context and controls; none of them authorizes the agent
to infer a dividend or dividend-withholding amount.

## Financial-year placement

File the complete allocation set under the financial year whose result is allocated:

```text
/workspace/archive/annual_accounts/<allocated-fiscal-year>/profit_allocation/
/workspace/reports/annual_accounts/<allocated-fiscal-year>/profit_allocation/
```

This rule applies to the AGM minutes, dividend vouchers, and dividend-withholding
declarations. AGM minutes commonly carry a meeting or signature date in the next calendar
year; that date remains document metadata and does not change the path's financial-year
facet. If the allocated financial year is genuinely unknown, use `undated` and the normal
Needs dating flow rather than substituting the meeting date.

## Amount authority

- Read the dividend amount and the withholding amount from the preserved, attributable AGM
  minutes. Record the source path, document checksum, meeting date, allocated financial
  year, resolution reference, and exact stated amounts.
- Never derive or back-solve either amount from distributable profit, ledger entries,
  shareholder holdings, an assumed withholding rate, a dividend voucher, a declaration,
  cash paid, or a prior year.
- Use vouchers, declarations, and ledger postings only to reconcile back to the AGM amounts.
  A mismatch is an exception; it is not permission to replace the minutes' values.
- If the minutes are missing, ambiguous, internally inconsistent, or omit a required
  dividend or withholding amount, complete unaffected year-end work and route the precise
  gap through `needs_client_input` or `needs_review`. Do not generate a completed voucher,
  declaration, or posting with an invented value.

Human review follows the ordinary Eisledger workflow. External filing, signature, payment,
or distribution remains outside the tenant agent's authority.
