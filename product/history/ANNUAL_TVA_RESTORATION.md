# Annual TVA exporter restored on Odoo accounting results

Source release: `l10n_lu_ecdf` **17.0.8.0.0**, 8 September 2026.
This reverses the functional regression introduced by the 17.0.7.0.0 retirement.
No deployment, client-ledger mutation, email or filing is part of this work.

## Implemented

- Restored annual `TVA_DECA` and separate simplified `TVA_DECAS` XML serialization,
  preparation model, monthly/quarterly reconciliation and versioned review PDF path.
- Retained base `account`, `l10n_lu`, `l10n_lu_ecdf_base` dependencies. No Enterprise
  reporting module is required; its absence is not an annual-export blocker.
- Posted Odoo balances and tax-tag signs feed an explicit annual field mapping.
  Odoo's `account.move.line._get_tax_exigible_domain()` selects recognized tax-tag
  entries, including native cash-basis results. No invoice tax or payment allocation
  is independently recalculated by the annual exporter.
- Fixed the old annual serializer's rate recalculation: it previously replaced
  supplied VAT with aggregate taxable base × rate. It now preserves supplied VAT,
  including credit/rounding amounts and explicit zero; a missing tax amount for a
  nonzero base is an input exception. Annual form arithmetic totals remain computed.
- Supplementary additive fields, descriptions, choices and supported expense rows
  retain separate source references/digests. Unmapped activity/deduction categories
  remain explicit exceptions rather than guessed classifications.
- Input changes and recomputation invalidate current artifacts, ledger snapshots
  and validation evidence. Historical immutable versions remain unchanged.
- The custom cash workpaper engine is not restored. Its compatibility method
  directs callers to Odoo cash-basis entries and reconciliations.

Source restoration used the preserved pre-retirement addon snapshot
`/tmp/eisledger-annual-v2-EISDor83/final/odoo_addons/l10n_lu_ecdf`, then changed the
accounting/export boundary above. Original historical samples were not overwritten.

## Supported scope and limits

| Capability | Scope |
| --- | --- |
| Standard annual TVA | TVA_DECA model 1, pinned 2023–2026 profiles, full calendar year |
| Simplified annual TVA | Separate TVA_DECAS model 1 profiles; annual-only regime; evidenced applicability |
| Periodic reconciliation | Exactly 12 monthly or four quarterly snapshots; differences retained and explained |
| Accounting source | Selected company's posted Odoo entries, explicit mappings and source item trace |
| Supplementary source | Evidenced field inputs/adjustments, choices, text and supported expense rows |
| Cash recognition | Reuses Odoo eligibility and recognized tags; no custom settlement calculation |
| Review package | XML and PDF from one immutable snapshot, not a live report |

Partial-year returns and future period ends remain explicitly unsupported. Cash
activity splits that cannot be derived from recognized tags require supplementary
facts; accrual income-account balances are not automatically treated as receipts.
Universal annex/client-regime coverage is not established. Annual-only status,
activity/deduction classification and other company facts cannot be inferred from
an installed localization or an old return. Odoo accounting results are trusted;
our checks concern selection, mapping, export preservation and evidence lifecycle.

Local validation covers the pinned public v2 XSD and implemented form controls,
not complete authority validation or interface acceptance. No new private client
reference was used or copied into fixtures/images in this restoration.

## Validation

- Focused host suite: **171 passed** (157 pure generator tests plus Odoo adapter,
  payroll-addon and skill checks). Includes all four profile years, supplied VAT
  preservation, deterministic XML, missing tax inputs, reconciliation completeness,
  supplementary expense rows, unknown fields and partial-year rejection.
- Offline CLI produces four synthetic XML/snapshot packages, including restored
  annual TVA: `.venv/bin/python scripts/generate_ecdf_samples.py --output /tmp/ecdf-annual-restored-samples`.
- Full host suite: **826 passed**.
- Additional offline TVA_DECAS 2023–2026 checks: supplied VAT retained,
  deterministic XML, missing VAT rejected.
- Isolated Odoo fresh installation and upgrade rerun: **92 passed each**. The
  initial run caught a test mapping to deduction total 080; corrected the fixture
  to official domestic goods deduction input 077 and reran both environments.
- Native cash regression exercises unpaid, partial payment and later-year payment
  through actual Odoo reconciliation; checks our adapter against native eligibility
  and amounts without calculating tax independently.
- Four historical records/seven artifact versions preserved unchanged across the
  upgrade.
- Final styled review packages: **15 matched packages**, **1,018 XML numeric
  fields** and **2,975 PDF rows**, zero mismatches. XML/snapshot/PDF hashes and
  public v2 XSD checks passed. The initial PDF run had missing stylesheet assets;
  platform recovered the dedicated test assets and produced fresh versions from
  the same addon snapshot. Final rendering had no warnings; temporary HTTP stopped.
- These are dedicated synthetic-database checks, not production readiness or
  deployment evidence. Sample packages and their reproducible driver are in
  [annual-restored](../examples/ecdf/annual-restored/README.md); exact comparison
  results are in [comparison.json](../examples/ecdf/annual-restored/comparison.json).
- `git diff --check` passed.

Frozen source/image hashes, migration details, initial failed test and PDF-asset
recovery evidence: [platform validation report](ODOO_ANNUAL_RESTORATION_VALIDATION_20260908.md).

## Deployment boundary and next action

Platform owns the serving addon image/path and bootstrap image alignment. After
review/approval, roll out the same addon snapshot to serving and bootstrap paths,
back up each target database and filestore, and explicitly upgrade eCDF base/TVA
and relevant dependent modules. Ordinary application deployment does not perform
this Odoo rollout. Preserve pre-upgrade source/image and database/filestore backups
for rollback; do not downgrade a migrated database by swapping Python code alone.
No client database is a test target or template. Validate restoration in dedicated
synthetic databases before requesting production rollout approval.

Operator contract: [annual TVA preparation](../../skills/odoo-accounting/references/annual-tva-preparation.md).
