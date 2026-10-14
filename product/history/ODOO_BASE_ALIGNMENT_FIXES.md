# TVA and year-end: base Odoo accounting alignment fixes

Source TVA **17.0.9.0.0**, annual accounts **17.0.3.0.0**. Implements the fixes from
[the alignment audit](ODOO_BASE_ACCOUNTING_ALIGNMENT_AUDIT.md). No deployment,
client ledger changes, email or external filing is part of this work.

## Periodic TVA

Monthly/quarterly generation and validation preserve supplied VAT instead of
recalculating tax from period bases. Missing tax leaves are explicit exceptions,
including when a caller must supply zero. Odoo's tax-exigibility domain selects
recognized journal items; native amounts/signs and eligibility IDs are retained.
`accounting_regime` explicitly controls sales/accrual or receipts choices. A
purchase-side cash tax alone does not determine the sales regime.

The limited Odoo report-expression adapter now rejects unsupported engines,
syntax and ambiguous definitions instead of silently returning partial/zero
results. Formula evaluation and form arithmetic remain export responsibilities;
invoice tax and payment allocation remain Odoo responsibilities. See
[periodic implementation evidence](ODOO_PERIODIC_ALIGNMENT_IMPLEMENTATION.md).

## One year-end calculation snapshot

`action_compute`, `action_validate`, `action_prepare_xml_package` and
`action_generate_pdfs` now use the official PCN/tableau mapping snapshot. The older
prefix classifier no longer supplies active statement calculations. Existing
historical outputs and the source service for their reproduction are retained.

All three individual report actions now render `ecdf.filing.version`, using its
frozen numeric fields, comparative values, descriptions, period and hashes.
Their exact PDF bytes/hashes are cached once in `annual_statement_pdfs` on the
immutable version; the familiar annual record PDF fields expose those copies.
The combined version PDF remains available. Input changes reset current links,
and changed facts create a new version rather than replacing prior evidence.
The review table is a read-only projection of the prepared snapshot.

## Earnings and financial-year extraction

- Reads posted Odoo balances and native account income/expense classification.
  Current-period P&L remains separate from prior income/expense balances.
- Carries prior unallocated results into a presentation-only PCN 1411 row. No
  balancing journal entry is created. Actual posted allocations remain included.
- An `equity_unaffected` account type alone does not establish the originating
  year. `earnings_evidence_json` records move purpose, kind, originating dates and
  a reference to retained source evidence before a posted earnings-account
  movement may affect the brought-forward presentation.
- Evidenced P&L-to-current-earnings closing moves can be selected in
  `closing_move_ids` and excluded from presentation, preserving period P&L while
  retaining the posted ledger and a source trace. Their structure, company, state,
  purpose and period are checked. Mixed adjustments cannot be silently excluded.
- Comparative dates come from Odoo's configured fiscal-year helper, fixing leap-day
  loss. Nonstandard current periods or historical fiscal-year changes use explicit
  `previous_period_start`/`previous_period_end`. Current and comparative ranges are
  ordered, nonoverlapping and bounded by the supported two-year form profile.
- The exporter rejects non-EUR company ledgers rather than label another currency
  EUR. Foreign-currency transactions in an EUR ledger retain Odoo's existing
  company-currency balances; no independent conversion is performed.

Current-year appropriations are **not** automatically reclassified as prior profit.
This standard pre-allocation presentation requires an evidenced pre-allocation
source for that case. Audited CSVs still need compatible unclosed PCN inputs;
nonzero closed-result amounts cannot be guessed into missing P&L categories.
These are explicit input/presentation boundaries, not authority validation gates.

## Validation status

- Focused host checks passed before final integration (205 tests).
- Full host suite passed (860 tests); subsequent earnings-origin changes concern
  ORM code and receive separate Odoo regressions.
- Periodic development install: 22 Odoo tests passed, including native cash
  selection and purchase-only cash/accrual-regime distinction.
- Year-end focused development install: **8 Odoo tests passed**.
- Final combined isolated fresh installation and upgrade: **100 tests passed each**.
- Preservation checks passed: **53 immutable versions**, all captured scalar
  inputs, and **three legacy year-end PDFs** unchanged. Existing periodic records
  retained their backward-compatible accrual default.
- Real export checks passed: **five packages / eleven PDFs**, **289 XML numeric/choice
  fields** and **6,696 PDF rows**, zero mismatches; hashes and public v2 XSD checks
  passed. Annual current/comparative columns and PDF cache reuse were checked.
- Temporary HTTP stopped. A first-page balance-PDF visual spot check found the
  period/comparative/hash header and financial rows readable.
- Controlled accepted-reference recheck: **58 numeric fields matched**, no extra
  fields or transport changes, choices matched. Original SHA-256 verified; original
  private bytes untouched. The retained [sanitized result](ODOO_BASE_ALIGNMENT_REFERENCE_CHECK.json)
  contains no company amounts or identifiers. Acceptance remains user-confirmed,
  not an independently authenticated authority receipt.

Two development issues were corrected: an Odoo view domain needed the hidden
company field, and the February fixture needed Odoo's supported day 29 setting
instead of invalid day 31. No live environment changed.

The source/profile and previous acceptance evidence remain distinct from deployed
versions and authority acceptance. Deployment stays with platform/coordinator and
requires a separately approved serving-addon/bootstrap/database rollout, backups
and rollback plan. Ordinary application deployment is not an Odoo addon upgrade.


Detailed frozen-source, migration and artifact evidence:
[platform validation report](ODOO_BASE_ALIGNMENT_VALIDATION_20260908.md).
Reproducible synthetic examples: [base-alignment packages](../examples/ecdf/base-alignment/README.md).
The final preservation result covers the recorded available payloads; unrelated
pre-existing missing file-backed attachments in the inherited synthetic filestore
are explicitly excluded by the platform report, not claimed recovered.
