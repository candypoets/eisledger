# Profit allocation and dividends

Treat the approved AGM minutes as the controlling source document for a dividend workflow.
The ledger, annual profit, shareholder register, ownership percentages, tax rates, prior
minutes, and draft resolutions are context and controls; none of them authorizes the agent
to infer a dividend or dividend-withholding amount.

## Coverage and provenance

The amounts policy below is the existing Eisledger preparation policy. It is not
an assertion that Luxembourg law requires withholding amounts to be written in AGM
minutes. This module has annual-account earnings evidence and ordinary ledger
records, but no dedicated dividend authorization model, withholding calculator or
voucher/declaration generator. Do not claim those capabilities from this topic's
presence. Inspect `lu.annual.accounts.earnings_evidence_json`, its linked
`xml_source_evidence_json`, posted entries and the preserved decisions together.
Retain any unsupported preparation as an explicit capability gap.

Workspace placement follows the application's canonical evidence-archive reference;
the allocated fiscal year and actual meeting date are separate evidenced facts.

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
