> Historical findings, now addressed by [base-alignment fixes](ODOO_BASE_ALIGNMENT_FIXES.md). Original audit evidence remains below.

# TVA and year-end alignment with base Odoo LU accounting

8 September 2026. Audit of current working-tree TVA 17.0.8.0.0 and annual-accounts
17.0.2.0.0. Source inspection and isolated host service checks only; no client
connection, generator changes, deployment or filing. Existing dirty work preserved.

## Conclusion

Both addons use `account` and `l10n_lu` as their ledger foundation. Necessary
filing mappings, form totals, XML serialization and immutable review snapshots
belong above that foundation. However, the periodic TVA exporter still overwrites
Odoo VAT amounts, and year-end has concrete extraction/presentation gaps. Passing
existing examples does not establish faithful handling of all Odoo ledger states.

## Findings

### High: monthly and quarterly TVA replace supplied Odoo VAT

`l10n_lu_ecdf/models/lu_vat_declaration.py:266` and
`services/tva_form.py:84` call `calculate_fields(..., rates=True)`. They calculate
VAT again from aggregated bases, including when the tax amount was already supplied.
The same normalizer is used during XML generation and local XML validation.

Reproduced offline for both TVA_DECM and TVA_DECT, year 2024: fields
`472=100, 701=100, 702=16.99` export **702=17.00**. This tests preservation of a
supplied amount, not whether Odoo should have calculated 16.99. Ordinary invoice
fixtures with amounts that multiply exactly do not catch this defect.

Fix direction: preserve native tax leaves; require explicit missing tax amounts;
calculate only form totals. Adapt the shared periodic serializer, model and
validator together. Retain the working generators rather than remove them.

### High: legacy year-end PDFs and official-mapping XML can disagree

`lu.annual.accounts.action_generate_pdfs` uses `services/annual_profile.py`, a
separate hardcoded prefix classifier. `action_prepare_xml_package` uses
`services/annual_xml.py` and pinned official PCN mapping resources. The immutable
filing-version PDF uses the XML snapshot correctly, but the older three-PDF action
remains independently callable.

Reproduced from identical synthetic balances: capital `101=-100`, receivable
`4021=100`, zero comparatives. The official-mapping XML snapshot puts 100 in
balance-sheet field **205** (after one year), 0 in **203** (within one year).
The legacy PDF calculation puts 100 in **203**, 0 in **205**. Its balance helper
explicitly assigns all receivables to current and zero to noncurrent.

Fix direction: route all review PDF actions through the same versioned official
mapping snapshot as XML. Preserve historical PDFs; do not silently rewrite them.

### High: year-end extraction loses prior unallocated results

`models/annual_accounts.py:161` reads cumulative balance-sheet balances but reduces
6/7 accounts to current-period activity. It does not add prior unallocated earnings
to the balance-sheet presentation. Odoo does not require a closing entry that
zeros the P&L accounts: see the official [Odoo 17 year-end documentation](https://www.odoo.com/documentation/17.0/applications/finance/accounting/reporting/year_end.html),
retrieved 2026-09-08.

Synthetic source ledger: capital -100, bank +300, cumulative income -200,
of which -100 belongs to the prior year. This is balanced. The current extractor
produces capital -100, bank +300, current income -100. Passing that shape to the
actual PCN service reproduces **Unbalanced current PCN: debit 300.00, credit 200.00**.
It rejects rather than generating an unbalanced statement, but cannot represent
this ledger state faithfully. This is a source/service reproduction; a fresh
multi-year Odoo ORM regression is still needed.

Fix direction: preserve Odoo's current/prior earnings and allocation semantics in
the presentation adapter. Do not post invented closing entries to make an exporter
balance. Add real multi-year, allocated/unallocated and closing-entry integration
fixtures. The XML service also explicitly rejects nonzero account 142; closed
trial-balance support remains a stated coverage limit.

### Medium: periodic TVA does not use native tax exigibility selection

`models/account_move_line.py:_get_lu_vat_tag_values` filters posted tagged lines by
company/date, but does not apply Odoo `_get_tax_exigible_domain()`. This differs
from the restored annual adapter. It should not be relied upon for native cash
recognition. The periodic serializer always emits sales/accrual choices 204=1,
205=0; there is no cash-regime option or explicit detection of cash-configured
inputs. Exact incorrect amounts were not reproduced in an Odoo cash fixture during
this audit; absence of the native selection and regime guard is source-confirmed.

Fix direction: use native eligibility and make supported regimes explicit. The
existing annual cash integration fixture provides a pattern for adapter tests.

### Medium: limited report-expression and period adapters

- Periodic `_evaluate_report_fields` interprets a subset of Odoo report expressions
  with a regex. Unsupported engines return cached/zero values; unsupported formula
  terms are not rejected. Only localization-derived 472 is explicitly carried into
  the final raw inputs; most totals are recalculated from pinned form definitions.
  This is a limited adapter, not execution of the full Odoo report engine. Fail
  precisely on unsupported definitions instead of returning incomplete results.
- Annual ORM `_check_financial_year` requires exactly twelve months, although its
  pure XML service accepts a broader date range. Comparative dates are obtained by
  independently subtracting a year: a current 2024-03-01–2025-02-28 period yields
  prior 2023-03-01–2024-02-28, omitting leap day. Use evidenced fiscal-year boundaries
  consistently; no client period should be guessed.
- XML year-end snapshots label values EUR; no explicit ledger-currency rejection or
  conversion is present in this adapter. LU/EUR fixtures cover the intended setup,
  not foreign-currency ledgers. Make that boundary explicit.

## What is sound

- Both addons depend on base Odoo accounting and Luxembourg localization; no
  Enterprise report installation is required for these custom exporters.
- Periodic TVA reads posted tax-tag balances and Odoo tag inversion signs; native
  LU report definitions supply turnover information absent from direct invoice tags.
- Year-end reads posted Odoo balances with a company filter and keeps comparative
  inputs. Audited-source mode retains supplied CSV hashes instead of pretending
  those values came from Odoo.
- The newer annual XML path uses pinned official PCN/tableau mappings, rejects
  unmapped nonzero accounts and runs cross-statement controls. These are legitimate
  presentation/export responsibilities, not duplicate invoice accounting.
- Immutable filing-version XML/PDF packages preserve evidence correctly within
  their tested scope. The separate legacy PDF route is the inconsistency above.

## Checks and next work

`pytest tests/test_ecdf_generators.py tests/test_payroll_addon.py -q`:
**165 passed**. Additional offline service reproductions confirmed VAT overwrite,
prior-profit failure and the 4021 XML/legacy-PDF classification discrepancy.
No new installation/upgrade checks or serving-instance audit were run this turn.
Prior 92/92 installation runs remain evidence only for their recorded fixtures.

Priority: preserve periodic VAT amounts; unify year-end output snapshots; correct
multi-year extraction and fiscal-year boundaries; add native recognition and
unsupported-expression guards. Test these against Odoo outputs, not independent
recalculations of Odoo accounting. None of these findings calls for deleting a
working generator or making Enterprise reporting a prerequisite.
