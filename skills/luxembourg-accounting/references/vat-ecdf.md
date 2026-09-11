# Luxembourg TVA and eCDF

Use exact period dates. Calendar quarters are Q1 January–March, Q2 April–June, Q3
July–September, and Q4 October–December, but determine the company's actual filing
frequency and requested period from its Odoo company setting and authority evidence.
The source of truth is res.company.l10n_lu_vat_filing_regime (annual_only, quarterly,
monthly; unknown means Needs confirmation). Resolve unknown during company setup
and VAT work, or record the exception and request explicit confirmation in the
client reply. Save supported changes in Odoo and retain evidence and effective
dates in the workspace; do not duplicate the setting in profile.json.
New declarations default from the company; historical declarations retain their
own evidenced regime.

An annual TVA return proves the period covered by that return, not an annual-only filing
regime: quarterly and monthly filers also submit annual returns. Do not set
`l10n_lu_vat_filing_regime` from an annual return, its filename, or the absence of periodic
returns in the inbox. Establish the applicable regime and effective period from an AED
notification or other explicit, attributable regime evidence; retain its source and date.
If unknown, leave it unresolved, request the missing confirmation, and continue supported
bookkeeping and annual-return analysis. A prior-year regime does not silently establish
the current year's regime. See the official
[VAT filing guidance](https://guichet.public.lu/en/entreprises/fiscalite/impots-benefices/tva/declarations/declaration-tva.html).

Luxembourg commonly uses 17%, 14%, 8%, and 3% VAT rates. Verify the official rate and its
effective period before a filing-ready conclusion. A zero amount does not by itself
distinguish exemption, outside-scope treatment, or reverse charge.

## Determine treatment

Establish, from evidence:

- supplier and customer identities, countries, and VAT identifiers;
- goods or services and the facts relevant to place of supply;
- invoice date, tax point, currency, net amount, and VAT amount;
- domestic, intra-EU, or non-EU context;
- reverse-charge, exemption, import, or outside-scope basis;
- business purpose and input-VAT deductibility;
- required recapitulative reporting for cross-border transactions.

Do not infer treatment from the VAT rate, supplier country, or invoice wording alone. Put
uncertain transactions in the exception report while completing the supported remainder.

## Period workflow

1. Classify all period evidence and identify missing invoices or credit notes.
2. Ensure sales, purchases, expenses, and tax adjustments are complete in the ledger.
3. Import bank activity and reconcile supported payments.
4. Review drafts and late documents that affect the period.
5. Reconcile sales and purchase totals to the relevant VAT grids.
6. Review domestic VAT, intra-EU acquisition/supply, reverse charge, imports, exemptions,
   outside-scope items, credit notes, and non-deductible VAT separately.
7. Produce a grid summary, assumptions, exceptions, and the applicable eCDF artifact
   through the tested Odoo localization module. Do not hand-compose a filing XML in the
   agent prompt when a versioned generator exists.
8. Validate the artifact locally against the pinned official schema and form version.
   Record the validator, schema identifier and checksum, module version, validation output,
   artifact checksum, generation inputs, and control totals.
9. Keep preparation outputs under `/workspace/reports/vat_tva/<fiscal-year>/`; archive only
   genuine submitted artifacts and acknowledgements under
   `/workspace/archive/vat_tva/<fiscal-year>/` when external evidence is supplied. Use
   `undated` instead of guessing when the fiscal year is genuinely unknown.

## Regression against accepted XML

A company XML with genuine authority acceptance evidence is a valuable golden fixture.
Use it to test a new Odoo eCDF/TVA module only in a controlled, non-production test run:

1. Record the artifact's origin, company, filing period, form/schema version, and the
   external evidence that establishes acceptance.
2. Preserve the original evidence; use a sanitized test copy when the fixture is added to
   reusable repository resources.
3. Reconstruct the same ledger state, company filing facts, module version, configuration,
   and period before comparing output.
4. Compare ledger-to-grid totals and every semantically relevant XML element. Require
   byte-identical canonical XML when the format has no permitted volatile values; otherwise
   exclude only documented transport fields such as a generated file reference or timestamp.
5. Run the generated result through the pinned local schema validator independently of the
   comparison.
6. Report any unexplained difference as `needs_review`; do not update the golden fixture
   merely to make the test pass.

Matching an accepted fixture demonstrates deterministic compatibility for those controlled
inputs. It does not establish that a later-period form is current, and it does not create
`authority_platform_validated` or `externally_submitted` evidence for the new output. A
verified client's statement that filing occurred may create `client_reported_submitted`,
but only a matching checked authority receipt or acknowledgement creates
`externally_submitted`.

## Readiness checks

- Sales and collected-VAT totals reconcile to posted sales evidence.
- Deductible VAT reconciles to eligible purchase evidence.
- Credit notes have the correct sign and period.
- Cross-border transactions have documented VAT identifiers and treatment.
- Draft items are posted or explicitly excluded with a reason.
- Bank and ledger exceptions are listed.
- The filing frequency, form/schema version, and period are verified.
- `locally_schema_validated` is used only after successful local validation against the
  recorded pinned schema.
- `client_reported_submitted` records an attributed verified-client statement without a
  checked authority receipt.
- `authority_platform_validated` and `externally_submitted` are used only when the matching
  external evidence exists and has been checked against the company, period, authority, and
  filing reference.

## Source and Odoo accounting boundary

Monthly, quarterly and annual TVA XML/PDF use the Eisledger addon. Annual
TVA_DECA/TVA_DECAS preparation is restored in source 17.0.8.0.0 using base Odoo
accounting results plus evidenced supplementary inputs. Enterprise report modules
are not required. See [annual workflow](../../odoo-accounting/references/annual-tva-preparation.md).

Treat Odoo accounting and configured cash-basis results as authoritative. Annual
export preserves supplied VAT rather than recalculating it from a taxable base.
Odoo selects recognized tagged entries; unclassified cash activity splits remain
explicit supplementary work. Source facts, regime and configuration need evidence.
Full calendar-year profiles 2023–2026 are supported; partial years and universal
annex/regime coverage are not established. Missing information must remain visible.

Retain prior annual XML/PDF snapshots unchanged. New XML and PDF share an immutable
preparation version. Public v2 schema/form checks are not authority acceptance.
