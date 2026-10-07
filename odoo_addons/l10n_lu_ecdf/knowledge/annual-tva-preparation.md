# Annual TVA exporter using Odoo accounting results

Source `l10n_lu_ecdf` 17.0.10.0.4 retains the restored `lu.annual.vat.declaration` preparation.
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
Standard `TVA_DECA` asks whether the annual accounts for the relevant year have
**already been deposited with the Luxembourg RCS**: yes is `998`, no is `999`.
This is an actual filing-status fact, not a request to file accounts together with
the TVA return, a discretionary election, or a plan for a future filing. The 2025
form puts this question in section F, “Comptes annuels”.

Inspect retained client statements, prior work and filing evidence first. An
explicit statement that no previous filing for the relevant year exists supports
“No” (including the synthetic fixture's explicit no-previous-2025-filing fact).
Preparing accounts now does not establish that a deposit has occurred. An absent
receipt by itself does not prove no deposit. Unknown remains unknown; never
blanket-default to No. If genuinely missing, ask in ordinary language: “Have the
2025 annual accounts already been filed with the Luxembourg company register?”
Never ask the client to choose numeric field codes or decide a future filing option.

Record the evidenced fact through the named Odoo operation:
`lu.annual.vat.declaration.action_set_rcs_deposit_status(deposited, reference, sha256)`.
`deposited` must be an actual boolean. The method sets the corresponding mutually
exclusive choice and retains the source reference/hash and year. Alternatively,
explicit `choice_fields_json` uses `{"998":1,"999":0}` for yes or
`{"998":0,"999":1}` for no. Choice `204`/`205` records sales/receipts basis;
it is a separate question. Do not infer the client regime.

Official 2025 source, checked 2026-09-15:
https://ecdf.b2g.etat.lu/ecdf/formdocs/2025/TVA_DECA/2025M1V002/TVA_DECA_FORMSTATIC_FR_2025_2025M1V002.pdf
section F, page 11/13; SHA-256
`d36761a8513338babf0664c4a3ec05d56c6470f95d4d97b032dc2296b02ce1b5`.
The pinned 2025 fieldlist independently labels “Dépôt effectué” and “oui;998;non;999”.

Configure native account overrides (`lu_annual_vat_fields`,
`lu_vat_purchase_category`) with retained reason/evidence. Defaults and explicit
overrides are separate; `lu_reporting_review_required` flags repurposed accounts.
The obsolete report mapping is archived as `legacy_annual_mapping_json` and has
no calculation effect. Never promote a historical report mapping to an account
without evidence establishing its continuing scope. Historical reproduction scripts
in `product/examples/ecdf/annual-expanded` and `annual-restored` target their original
addon schema; they are retained evidence, not current operator recipes.

Inspect installed annual labels and current mapping gaps directly with
`eisledger-odoo annual-context ACTUAL_RECORD_ID --search 'literal label'` or
`--fields ACTUAL_FIELD_ID ...`. The singleton native `mapping_context` method
returns the selected year/form profile and official fieldlist hashes, exact
labels, `computed_total`, `annual_mapping_allowed`, exact `formula_inputs`, current
mappings and unresolved gaps. These flags expose the native numeric-destination
guard; a computed total cannot receive an annual source contribution. Formula
inputs identify installed dependencies without choosing a leaf or tax treatment.
Use `--limit`/`--after` for more
labels. This is read-only; Sol still chooses account/tag treatment from source
evidence. No filesystem search, external fieldlist download or Python writer is
needed for supported installed years. Unsupported profiles stay configuration gaps.

Unresolved native mappings appear in `exceptions_json`; supported amounts remain
inspectable. Explicitly clearing an override is distinct from enabling defaults.
In cash mode, accrual account balances cannot automatically provide cash activity
splits: use recognized tagged results with evidenced mappings or supplementary
amounts, and explicitly explain any account exclusion.

Call `action_compute` to refresh posted ledger inputs and mappings, or
`action_prepare` to refresh ledger inputs and produce the versioned XML package.
`ledger_snapshot_json` records source item IDs, amounts, recognition eligibility,
mappings and contributions. Only the selected company and year are read.

`working_draft_values` inspects the retained native calculation and produces
provisional figures using the same additive evidenced adjustments, expense
annex totals and pinned arithmetic profile as filing preparation. It does not
refresh ledger inputs, allocate an eCDF reference, choose deposit status or
require the calendar year to have closed. Settlement exports these supported
figures even when filing preparation fails after calculation. Calculation gaps,
profile/source hashes and supplementary inputs remain in the working snapshot;
completeness and filing readiness remain unestablished. A failed calculation
without a native ledger snapshot must not reuse old annual figures.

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
reconciliation. Future period ends and partial-year returns remain unsupported
for filing packages; a full-year provisional working scope may remain open.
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


## Exact immutable XML file export

Use `eisledger-odoo export-xml VERSION_ID /workspace/reports/.../annual-tva.xml`.
This writes the stored UTF-8 XML bytes exactly and verifies `xml_sha256` before
writing. It refuses to overwrite an existing path. Use the returned digest in the
artifact record; it must match the immutable version and the review PDF's printed
XML digest. Never use `echo`, `print`, `jq -r` or shell text redirection to reconstruct
XML: these may append a newline. Do not strip or normalize existing bytes either.
Preserve older files; use a new output path when correction is required.
