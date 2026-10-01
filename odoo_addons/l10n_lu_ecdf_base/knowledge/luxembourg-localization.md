# Luxembourg localization in Odoo

The tenant is provisioned with Odoo accounting, `l10n_lu`, the shared
`l10n_lu_ecdf_base` envelope module, the `l10n_lu_ecdf` periodic TVA profile, and the
`l10n_lu_ecdf_annual_accounts` annual review profile.
Inspect installed modules, models, fields, accounts, taxes, fiscal
positions, and tax tags before relying on a particular implementation.

Keep filing profiles separate. The shared base module may provide envelope mechanics and
identifiers, but a TVA serializer must not generate annual accounts or direct-tax forms.
The current implementation keeps these profiles separate:

- `l10n_lu_ecdf` generates deterministic monthly/quarterly TVA XML and a readable TVA review PDF;
- `l10n_lu_ecdf_annual_accounts` computes the PCN, abbreviated balance sheet, and
  abbreviated profit-and-loss account and generates three readable review PDFs;
- neither module claims that a review PDF is an official interactive eCDF form;
- standard-mapping annual-accounts XML remains in its separate addon. Annual TVA
  uses the Eisledger exporter on authoritative base Odoo accounting results.
  Direct-tax XML remains outside these modules.

The annual-accounts profile can use the posted tenant ledger or current/comparative audited PCN
snapshot CSVs. Use ledger mode only when its fail-closed mapping and balance controls pass.
Use snapshot mode for a documented audited closing source that cannot be reconstructed
faithfully from a migrated or neutralized ledger; retain both source filenames and SHA-256
checksums.

## Separation of responsibility

- The installed localization supplies accounting guidance, documented source references,
  configured accounts, taxes, mappings, tags, calculations and report data.
- The agent checks applicability to the evidenced transaction and period, consulting
  official sources when coverage is missing, uncertain or outdated.
- A configured record name or percentage is not legal authority and does not establish that
  it applies to the transaction.

## Mapping workflow

1. Establish the treatment and applicable period from evidence and current official sources.
2. Inspect the configured Luxembourg taxes, accounts, fiscal positions, and report tags.
3. Select or configure the mapping that implements the established treatment.
4. Test the effect on a controlled record or inspect computed lines before bulk posting.
5. Reconcile VAT grids and annual-account mappings to ledger control totals.
6. Record the Odoo identifiers used and the official/form mapping reference in the workpaper.

Review separately:

- domestic output and deductible input VAT;
- reduced rates and their eligible supplies;
- intra-EU goods and services;
- reverse-charge and import treatment;
- exemptions, outside-scope transactions, and non-deductible VAT;
- credit notes and corrections;
- PCN/annual-account mappings;
- eCDF form or XML field mappings and schema version.

## Structured filing generators

Keep deterministic XML construction in the versioned Odoo module or a repository-owned
validator/generator, not in free-form agent reasoning. Before relying on a custom module:

1. Identify the exact installed add-on path and version; reject duplicate or ambiguous
   deployed copies until the active code is established.
2. Verify its supported filing type, period, form identifier, namespace, and schema version.
3. Reconcile its inputs and tax-grid output to the ledger control totals.
4. Validate its XML locally against the matching pinned official schema when one is
   available. A legacy generic-envelope XSD proves structure only and must be labelled as
   such.
5. Run regression fixtures covering domestic sales and purchases, credit notes, reverse
   charge, intra-EU transactions, rounding, zero returns, unmapped tags, and repeat runs.
6. When a known authority-accepted XML exists for the same company and period, follow the
   accepted-XML comparison workflow in the Luxembourg TVA reference.

Review PDFs are generated from the same locally controlled data to support client and
expert review. They do not receive `locally_schema_validated` merely because PDF rendering
succeeded, and they must not be described as authority-platform-valid or submitted.

Require deterministic output for identical ledger state, company filing facts, module
version, configuration, period, and schema. Compare canonical XML when documented transport
fields are allowed to vary; do not tolerate unexplained changes in amounts, signs, mappings,
identifiers, structure, or namespace.

Store generation inputs, module and schema versions, period, control totals, assumptions,
artifact checksum, and local validation evidence under `/workspace/reports`. A successful
local check creates `locally_schema_validated`, not authority validation or submission.

## Versioned preparation API (source release 2026-09-08)

First verify deployment: source `l10n_lu_ecdf` 17.0.10.0.0, eCDF base 17.0.5.0.0 and annual
accounts 17.0.3.0.0 do not prove those versions are running in this database.

- Periodic `lu.vat.declaration.action_generate_xml` uses pinned 2023–2026 model-1
  field/rule profiles. `filing_version_id` identifies the immutable input trace,
  XML hash and calculation snapshot. `action_generate_pdf` uses that version.
  Deductions are explicit; reverse-charge tax does not imply deductibility.
  Supplied VAT is retained, never recalculated from a period base. Nonzero bases
  require explicit VAT inputs, including explicit zero. Native Odoo tax eligibility
  selects recognized entries. `accounting_regime` records accrual/cash choice;
  select it from evidenced sales-regime facts, not a purchase tax alone.
  Unsupported Odoo report expressions fail explicitly instead of returning zero.
  `calculation_trace_json` retains source amounts and form-total adjustments.
- Monthly TVA_DECM/model 1 uses the same periodic model with explicit
  `filing_frequency='monthly'`; the company VAT regime supplies new declaration defaults. Verify the
  applicable period's regime; unknown or annual-only has no periodic default.
  Supply exact calendar-month `period_start`/`period_end`; February 2024 ends on
  the 29th. `period_number` is 1–12. Monthly field/rule resources are pinned
  independently for 2023–2026, and validation rejects a quarterly declaration
  masquerading as monthly. XML and review PDF use the same immutable version.
  Changing frequency/dates or recomputing invalidates current artifacts.
- Annual TVA `lu.annual.vat.declaration.action_prepare` maps posted Odoo amounts,
  preserves supplied VAT and accepts evidenced supplementary inputs. Base `l10n_lu`
  is sufficient; Enterprise reporting modules are not required. XML/PDF share an
  immutable version. Read [annual-tva-preparation.md](../../l10n_lu_ecdf/knowledge/annual-tva-preparation.md)
  for mapping, cash recognition, reconciliation, evidence and exclusions.
- Annual accounts `lu.annual.accounts.action_prepare_xml_package` uses the pinned
  standard PCN mapping and generates PCN + abbreviated balance/P&L in an eCDF
  `DeclarationGroup` with `MappingTable mapping="standard"`. Require evidenced
  `small_entity_confirmed`, `average_staff` and `average_staff_confirmed`, plus
  `xml_source_evidence_json`. For audited CSV mode retain both current and
  comparative source filenames and hashes. Optional `pcn_account_mapping_json`
  maps nonstandard source account codes to exact official leaf codes, supported
  by evidence. Unknown accounts, parent balances without allocation, and nonzero
  unsupported audited closed-result account 142 fail explicitly. In ledger mode,
  native income/expense balances are preserved in a presentation-only brought-forward
  row. Posted earnings-account movements additionally require originating-period
  evidence; they are not automatically assumed to concern prior years. No closing
  entry is posted by the exporter.
  Explicit `closing_move_ids` may identify posted P&L-to-current-earnings closing
  entries to exclude from presentation. Never exclude actual appropriation entries.
  Do not guess a mapping from a bank account's arbitrary last digits. Notes stay separate.
  Comparative dates default to Odoo's configured fiscal year, including leap days.
  Supply `previous_period_start` and `previous_period_end` for nonstandard periods
  or historical fiscal-year changes. An EUR company is required; foreign-currency
  transactions use their existing Odoo company-currency balances.

`action_prepare_xml_package` returns an `ecdf.filing.version` ID. Call its `action_generate_pdf`
and read `pdf_file`, `pdf_sha256`, `xml_content`, `xml_sha256`, `snapshot_json`,
`snapshot_sha256` and `validation_report`. This combined review PDF contains the
same version's financial fields as the XML. `action_generate_pdfs` now renders
all three individual statement PDFs from that same snapshot and caches their bytes
and hashes on `ecdf.filing.version.annual_statement_pdfs`. The record's existing
`pcn_pdf`, `balance_pdf`, `pnl_pdf` fields expose those artifacts for compatibility.
`action_compute`/`action_validate` use the official snapshot path too; the older
prefix classifier no longer supplies active report calculations. Corrections create new versions; old versions
remain immutable. Never call `write`/`unlink` to replace issued preparation evidence.

The unchanged public v2 XSD is bundled for structural validation with xmlschema.
Latest interface-specific requirements remain unverified. Structural and implemented
public-rule checks are not authority acceptance or exhaustive statutory validation.
Use a configured, evidenced interface identifier. Existing ZILFMC TVA acceptance
neither requires a new identifier nor establishes annual-accounts interface scope.


For year-end earnings-account movements, `earnings_evidence_json` maps each move ID
to `kind` (`allocation` or `closing`), `purpose`, `period_start`, `period_end`, and
`reference`. The reference must identify an entry in `xml_source_evidence_json`.
Use the actual originating period from ledger context and company decisions.
A current/comparative-year appropriation is not brought-forward profit: this
standard pre-allocation presentation requires an evidenced pre-allocation source
for that case. Do not relabel it as prior-year or exclude a genuine adjustment.
Mixed P&L/earnings-account moves with other accounts require separate review.


## Export XML without changing its digest

Use `eisledger-odoo export-xml VERSION_ID /workspace/reports/.../annual-accounts.xml`
for the immutable `ecdf.filing.version` identified by the generator. The command
writes exactly `xml_content.encode("utf-8")`, checks the stored `xml_sha256`, and
refuses to overwrite an existing file. The returned SHA must match the XML SHA
printed by that version's PDF. Do not export XML through `echo`, `print`, `jq -r`
or text redirection that adds a newline; do not strip, format or reserialize it.
Keep previous artifacts unchanged and choose a new path for a corrected export.
This command applies to monthly, quarterly and annual TVA XML too.
