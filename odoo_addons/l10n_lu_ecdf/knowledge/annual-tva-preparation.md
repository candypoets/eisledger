# Annual TVA exporter using Odoo accounting results

Source `l10n_lu_ecdf` 17.0.10.0.0 retains the restored `lu.annual.vat.declaration` preparation.
It requires base `account`, `l10n_lu` and `l10n_lu_ecdf_base`; Enterprise
`account_reports` / `l10n_lu_reports` are not dependencies of this exporter.
Verify actual serving source and installed database version before use.

## Accounting and export boundary

Treat Odoo's posted amounts, tax tags, signs and configured cash-basis recognition
as authoritative. The adapter uses Odoo's `_get_tax_exigible_domain()` for tagged
amounts, including recognized cash-basis entries. It does not calculate payment
allocations or VAT from taxable bases. A nonzero rate base without its explicit
VAT amount is a precise missing-input exception, including when VAT is zero.

The exporter aggregates mapped amounts and computes annual **form totals** using
pinned public 2023–2026 model-1 profiles. These are filing arithmetic, not a second
accounting engine. Preserve `rounding_adjustments` when supplied form totals differ.
Local schema and implemented form checks do not establish authority acceptance.

## Prepare from the ledger

Create `lu.annual.vat.declaration` with the evidenced `year`, `filing_regime`
(`annual_only`, `quarterly`, `monthly`), `form_type` and `source_mode='ledger'`.
Standard `TVA_DECA` requires explicit choice `998` or `999` in `choice_fields_json`;
choice `204`/`205` records sales/receipts basis. Do not infer the client regime.

Supply `annual_mapping_json` for activity and deduction classifications not
established by shared annual/periodic tax-tag definitions. Format:

```json
{
  "accounts": {"ODOO_ACCOUNT_ID": {"fields": ["004"], "sign": -1, "reason": "Evidence establishing the activity classification"}},
  "tags": {"458": {"field": "077", "reason": "Evidence establishing this annual deduction category"}}
}
```

This is an illustrative contract, not a universal mapping. An empty `fields` array
or a null tag `field` requires a reason and records intentional exclusion; never
ignore a nonzero amount merely to make a return generate. An unresolved mapping
appears in `exceptions_json` and the computed supported amounts remain inspectable.
In cash mode, accrual account balances cannot automatically provide cash activity
splits: use recognized tagged results with evidenced mappings or supplementary
amounts, and explicitly explain any account exclusion.

Call `action_compute` to refresh posted ledger inputs and mappings, or
`action_prepare` to refresh ledger inputs and produce the versioned XML package.
`ledger_snapshot_json` records source item IDs, amounts, recognition eligibility,
mappings and contributions. Only the selected company and year are read.

## Supplementary information

Use additive `adjustment_fields_json` for information absent from mapped Odoo
results, retaining `source_evidence_json` entries with `reference` and SHA-256.
Keep these separate from automatically collected `field_values_json`.
Alternatively, `source_mode='manual'` accepts explicitly evidenced annual field
values obtained from Odoo reports and supporting workpapers. It does not infer
missing tax amounts. Regime applicability and non-ledger facts still need evidence.

Use `text_fields_json`, `expense_rows_json` (rows 411/412/413), and
`choice_fields_json` for supported supplementary sections. Unknown fields and
unsupported structures fail explicitly. Standard full-calendar-year TVA_DECA and
separate TVA_DECAS profiles are available for 2023–2026. TVA_DECAS is annual-only
and does not accept standard-form choices, text, expense tables or periodic
reconciliation. Future period ends and partial-year returns remain unsupported.
Do not claim universal annex or client-regime coverage.

## Reconciliation and immutable review package

For monthly/quarterly filers select `periodic_version_ids` (or allow lookup of
current matching declarations); exactly 12 months or four quarters are required.
Explicit evidenced `periodic_snapshots_json` also supports imported workpapers.
Company, year, form and duplicate/missing-period checks apply to linked versions.
Annual versus periodic differences remain visible; explain them in
`reconciliation_notes_json` before treating preparation as resolved.

`version_id` links the immutable XML, snapshot, validation report and review PDF.
Call `action_generate_pdf` on the prepared annual record. Changed inputs and
recomputation detach the current version and clear stale evidence; old versions
remain unchanged. Re-run preparation after ledger changes; a historical PDF is
not a live report. External filing requires separate human review and authority.
