# Ordinary 2023 domestic TVA invoice regression — 2026-09-08

## Outcome and defect fixed

The actual standard Odoo LU taxes already support temporary 16% domestic sales
and purchases; no replacement tax/rate/tag records were needed. Both ordinary
2023 and 2024 invoice regressions initially failed XML generation because the
addon discarded Odoo's derived **472 (other sales)** when passing tagged inputs
to the official arithmetic engine. Consequently 012/022 were zero while 037 was
80. This was a genuine mapping defect, not a missing client fact or incorrect
2023 statutory rate.

`l10n_lu_ecdf` is now **17.0.5.0.1**. `action_compute` retains Odoo report-derived
472 only when no explicit tagged/manual 472 exists, records its provenance in
`odoo_report_derived_fields`, and still uses pinned official profiles for totals
and rates. Existing explicit inputs retain precedence. No global 17→16 rewrite,
tax template mutation, fiscal-position remapping or serializer field injection.

The repository Luxembourg-accounting and Odoo-accounting skills guided the
evidenced treatment, explicit historical tax selection, normal credit-note
workflow, verification and separation from authority acceptance. This is a
host-side isolated integration test, not a tenant job.

## Pinned evidence and treatment

- AED [Circular 812, 6 December 2022](https://pfi.public.lu/dam-assets/pdf/circulaires/tv/2022/20221201-circulaire-812.pdf),
  pages 2 and 4: temporary standard rate 16%, 2023-01-01 through 2023-12-31;
  tax-point/invoice timing rules. Pinned under
  `examples/ecdf/ordinary-domestic-rates/references/circulaire-812.pdf`;
  SHA-256 `d951623b3b3d49f9f1c409adb1a1fe95a24e59d8e6b0a445e4816763ddae2b7d`.
- AED [27 December 2023 restoration notice](https://pfi.public.lu/fr/actualites/2023/ttva24.html):
  temporary reduction expires on 2023-12-31. Pinned HTML in the same references
  folder, SHA-256 `6a0e8e9d38d4dceaf62f95016a56f1428825a7a2ceb21962c888de788427651c`.
- Official pinned `TVA_DECM` and `TVA_DECT` model-1 2023/2024 fieldlists/rules:
  `odoo_addons/l10n_lu_ecdf_base/resources/forms/`; exact URLs, retrieval dates,
  hashes in `sources.json`. New host tests verify fieldlist bytes against pins.
  Domestic 16% = **901/902**, domestic 17% = **701/702**, deductible domestic
  goods/services = **458**. Fields **751/752 concern non-EU received services**,
  not this ordinary domestic sale; earlier synthetic monthly fixtures using that
  pair were consistency tests, not proof of ordinary domestic rate selection.
- Published controls: 012=454+455+456; 454=471+472; 022=012−021=037. Standard
  Odoo LU report computes 472=021+022−456−455−471, with 022 referring to 037.
  These explain the retained report-derived input without inventing turnover.

Fixture goods are ordinary standard-rated domestic business goods, supplied and
invoiced on February 10; supplier goods supplied/invoiced February 12, wholly for
taxable business use and explicitly fully deductible. Partial return/credit on
February 20 reverses part of the same February sale, not a pre-2023 transaction.
Repeat independently in 2024. No advances, exempt activities, mixed use, imports,
reverse charge, special schemes, cash accounting or rate-transition adjustments.

## Exact Odoo configuration and normal workflow

Fresh LU companies/EUR charts loaded through `account.chart.template.try_loading`.
Records below are IDs from the retained **synthetic real-PDF run**, not production:

| Year/use | Tax XML ID | ID / name | Rate | Invoice → refund tags |
| --- | --- | --- | --- | --- |
| 2023 sale | account.7_lu_2015_tax_VB-PA-16 | 775 / 16% G | 16% | +901,+902 → −901,−902 |
| 2023 purchase | account.7_lu_2015_tax_AB-PA-16 | 625 / 16% G | 16% | +458 → −458 |
| 2024 sale | account.8_lu_2015_tax_VB-PA-17 | 973 / 17% G | 17% | +701,+702 → −701,−702 |
| 2024 purchase | account.8_lu_2015_tax_AB-PA-17 | 823 / 17% G | 17% | +458 → −458 |

Selection is **explicit**, based on the evidenced tax point and domestic goods
treatment. Archived 16% taxes are activated normally. In this chart the 17% goods
sales tax also starts archived and is explicitly activated for the control;
the 17% goods purchase tax starts active. No date-driven automatic tax selection
is claimed. Company defaults are not globally switched.

`account.move` customer invoices and supplier bills use normal `invoice_line_ids`
with these existing `tax_ids`, quantity and price. Credit note uses
`_reverse_moves` and changes the draft returned quantity/value to a partial €20
before posting. Odoo creates tax repartition lines/tags/signs automatically.
The fixture does not attach tags, change `tax_tag_invert`, inject declaration
fields or mock extraction/rendering. Tags/inversion flags are only read/exported.

## Expected versus actual

Both monthly February and Q1 quarterly returns agree:

| Figure | 2023 expected / actual | 2024 expected / actual |
| --- | --- | --- |
| Customer invoice net / tax | 100 / 16 | 100 / 17 |
| Partial credit net / tax | 20 / 3.20 | 20 / 3.40 |
| Supplier bill net / tax | 50 / 8 | 50 / 8.50 |
| Net domestic sales base | 80 / 80 | 80 / 80 |
| Output TVA, fields 076/103 | 12.80 / 12.80 | 13.60 / 13.60 |
| Deductible TVA, fields 458/104 | 8 / 8 | 8.50 / 8.50 |
| Net payable, field 105 | 4.80 / 4.80 | 5.10 / 5.10 |
| Wrong-year rate pair | 701/702 zero | 901/902 zero |

Posted invoice tax-line balances independently reconcile to output/input totals.
€1000 draft February sale and €1000 posted April sale are excluded from both
February and Q1. Dates/type/period: TVA_DECM February (period 2, leap day in 2024),
TVA_DECT January 1–March 31 (period 1).

## Validation and exact package locations

Before fix: isolated fresh run **89 tests, 2 errors**, both new ordinary-invoice
cases fail turnover equality. After fix: fresh install **89 tests, zero errors or
failures**; committed-baseline upgrade **89 tests, zero errors or failures**.
Baseline is `f08060069b90f84417503c2aaf35e16832a7f873`, never a client DB clone.
Focused host tests: **151 passed** (generator, reference-pin and addon contracts).
Agent-context validation and diff checks passed. Full host suite: **808 passed**,
with one existing Starlette/httpx deprecation warning.

Actual public `action_generate_pdf` produced four real review PDFs using isolated
HTTP Odoo and wkhtmltopdf. Comparator checked **276 emitted XML numeric fields
and 648 PDF snapshot rows**, zero mismatches; date/type/title, complete digests,
computed fields, ledger values and wrong-rate zeros verified. Additional zero
snapshot fields not emitted by the XML profile must be zero, not silently ignored
when nonzero. All artifacts come from the SAME immutable version per package.

Repository packages:
`product/examples/ecdf/ordinary-domestic-rates/{2023,2024}/{monthly,quarterly}/`.
Each contains `review.pdf`, exact `xml_content.xml`, `snapshot_json.json`,
`validation_report.json`, `computed_fields.json`, full synthetic `ledger.json`
and hash/size/provenance `manifest.json`. Version IDs: 12/13 for 2023, 14/15 for
2024. Comparison output: sibling `comparison.json`.

Reproduction: ORM tests in `odoo_addons/l10n_lu_ecdf/tests/test_invoice_rates.py`
use reusable `invoice_rate_fixture.py`; run with `/l10n_lu_ecdf` test tags in a
fresh dedicated Odoo environment. Real rendering:
`scripts/odoo_domestic_rate_regression.py` via isolated Odoo shell while a separate
test-only HTTP server serves its database. Guard accepts only `eisledger_invoice_*`
databases. Host verification:
`python3 scripts/verify_domestic_rate_samples.py product/examples/ecdf/ordinary-domestic-rates`.

Audit logs/runner/snapshots: `/tmp/eisledger-invoice-rates-YcOXSOHn/`.
Network `eisledger-payroll-test-20260904-a`; PostgreSQL
`eisledger-payroll-pg-20260904-a`; test databases
`eisledger_invoice_ycoxsohn_fresh_fixed` and `eisledger_invoice_ycoxsohn_upgrade`.
Same Odoo image as prior audits:
`sha256:dee58cfee7b0e452a99a8c2751092a7c023dde9ff1e3cfbb5e4ca0949bdae583`.
Normalized frozen addon archive SHA-256:
`ae3ca290fc59dcb0613feef2ce78adc501d61a7366cd01f93fa78df1ca1af4cd`.
Bundled Odoo LU tax CSV SHA-256:
`772138199a460c5da35df92a1446009afc6209b36665dce26c91845818e50567`;
LU report section 1 SHA-256:
`356bb82d67b0ea1d9cd77c838b32dc6a46068375561b5223c277d7603d95cfed`.

Logs SHA-256:
- fresh_fixed.log: `9b32096533ec1ba6b2da3c8400d5d56e0011a838d4d634e732792bf8034c76ec`
- upgrade_fixed.log: `de16f0712b43f28a1e87cc424b2051b89ae8bf3056c40bb97edcc133efd8a01b`
- pdf.log: `f06251ef27dd01aaceb3ecbd9e615bce32bc9b407e234b84a0cdf59496d89157`

## Boundaries and remaining limitations

HTTP test container `eisledger-invoice-ycoxsohn-fixed-http` stopped. No production
deployment/addon sync/client-ledger changes/authority submission. Read-only
inspection of bundled Odoo files does not alter production. Tests do not establish
automatic historical tax selection, all transaction categories or authority
acceptance. Local validation remains public controls plus legacy envelope, not
the current restricted authority XSD. Annual reconciliation for monthly filers
remains outside this regression. Shared dirty work was preserved.
