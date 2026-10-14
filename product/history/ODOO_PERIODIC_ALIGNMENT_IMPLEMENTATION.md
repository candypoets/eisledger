# Periodic TVA / base Odoo alignment — development readiness

8 September 2026. TVA addon 17.0.9.0.0. No deployment/client-ledger changes. Annual TVA model/services preserved; year-end fixes belong to the Odoo owner. This report precedes the combined all-addon freeze and is not final release validation.

## Implemented

- Monthly/quarterly normalization, ORM preparation and XML validation preserve explicit VAT leaves. `rates=False`; only published form totals are derived. Nonzero bases require explicit paired tax leaves, including variable-rate fields; variable rates remain explicit form inputs, never used to overwrite supplied tax. Explicit zero VAT stays in XML when needed to distinguish supplied zero from absent tax.
- Native posted tax-tag extraction uses company/date scope plus Odoo `_get_tax_exigible_domain`, English tag identifiers, Decimal balances and native tag inversion. Omitted company argument now scopes to the current company, never all companies.
- `lu.vat.declaration.accounting_regime`: required `accrual` (backward-compatible default) or `cash`, visible on the Odoo form. **Sales-side** cash-tax/native CABA-origin inputs under accrual fail with an explicit request to select cash; purchase-only cash taxes do not imply a receipts regime. Cash requires native Odoo cash accounting enabled. Native recognition filters all sales/purchase lines regardless of regime. No blanket payment-date approximation.
- Immutable traces carry regime/choices, company, eligible journal-item IDs, recognition provider and `tax_recalculated=false`. PDF snapshot rows include the same regime choices as XML. Changing regime invalidates current artifacts without deleting historical versions. Explicit selected company/EUR boundary; no implicit conversion.
- Report adapter parses the complete expression, not matching fragments. Supported: numeric LU tax-tag references, signed sums of canonical `LUTAX_NNN.balance` references (optional `cross_report` subformula), and stock `external/sum/editable` declaration placeholders. Rejects unsupported engines/subformulas/operators/terms, unknown references, cycles, duplicate field definitions, missing/multiple balance expressions, and non-strict-range date scopes. Definitions are validated even when manually overridden. This is explicitly a limited adapter, not execution of the full Odoo/Enterprise report engine; editable placeholders use declared inputs, not a new external-value engine.

## Tests and samples

`tests/test_ecdf_generators.py`: 191 pure tests passed in the recorded development run, including positive/negative/zero supplied tax, one-cent differences, missing leaves, accrual/cash XML and strict parser cases. Wider selected host run: 201 passed (`/tmp/eisledger-periodic-host-final.log`). Existing rate-grid fixtures now supply tax explicitly. `scripts/generate_ecdf_samples.py` likewise supplies periodic VAT; existing archived artifact bytes were not rewritten.

Final dedicated focused Odoo install: **22 tests passed, zero failures/errors**, `/tmp/eisledger-periodic-dev-fy0BKNsf/fresh-final.log`. It includes existing annual-cash/ordinary-invoice tests and new `test_periodic_alignment.py`: unpaid exclusion, actual partial-payment reconciliation, native eligibility/tag values, next-year exclusion, monthly/quarterly parity, explicit regime guard/history, supplied 16.99 preservation, missing leaf rejection and duplicate definitions. The added purchase-only on-payment case proves native deductible recognition without forcing receipts choices: it remains accrual 204=1/205=0. Earlier 21-test pass is retained in `fresh-fixed.log`.

Four offline synthetic packages regenerated successfully in `/tmp/eisledger-periodic-dev-fy0BKNsf/offline-samples` with explicit supplied periodic tax amounts; no archived repository package was overwritten.

The first development run exposed three older at-install fixtures relying on default USD currency. Tests now explicitly set synthetic EUR; no weakening of the runtime guard. First-run logs retained. No HTTP or production environment involved. New synthetic database only; dedicated validation image/network used as in previous platform reports.

## Files owned in this change

- `odoo_addons/l10n_lu_ecdf/models/{lu_vat_declaration,account_move_line}.py`
- `odoo_addons/l10n_lu_ecdf/services/tva_form.py`
- `odoo_addons/l10n_lu_ecdf/__manifest__.py`
- `odoo_addons/l10n_lu_ecdf/views/lu_vat_declaration_views.xml` (regime field only)
- `odoo_addons/l10n_lu_ecdf/tests/{test_periodic_alignment,test_tva_form,__init__}.py` (periodic fixture changes; annual tests retained)
- `tests/test_ecdf_generators.py` (periodic cases only), `scripts/generate_ecdf_samples.py` (periodic explicit amounts only)

Combined fresh/upgrade and same-snapshot real periodic/year-end XML/PDF checks remain pending all-addon readiness. None of the above constitutes authority acceptance or independent certification of Odoo's underlying tax calculation.
# Final combined validation

Completed isolated fresh/upgrade and real XML/PDF checks: see [final validation report](ODOO_BASE_ALIGNMENT_VALIDATION_20260908.md) and [retained synthetic artifacts](../examples/ecdf/base-alignment/README.md). Temporary HTTP stopped; no deployment.
