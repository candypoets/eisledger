# Luxembourg localization in Odoo

The tenant is provisioned with Odoo accounting, `l10n_lu`, the shared
`l10n_lu_ecdf_base` envelope module, the `l10n_lu_ecdf` quarterly TVA profile, and the
`l10n_lu_ecdf_annual_accounts` annual review profile.
Inspect installed modules, models, fields, accounts, taxes, fiscal
positions, and tax tags before relying on a particular implementation.

Keep filing profiles separate. The shared base module may provide envelope mechanics and
identifiers, but a TVA serializer must not generate annual accounts or direct-tax forms.
The current implementation keeps these profiles separate:

- `l10n_lu_ecdf` generates deterministic quarterly TVA XML and a readable TVA review PDF;
- `l10n_lu_ecdf_annual_accounts` computes the PCN, abbreviated balance sheet, and
  abbreviated profit-and-loss account and generates three readable review PDFs;
- neither module claims that a review PDF is an official interactive eCDF form;
- annual-accounts XML and direct-tax XML remain unsupported until their current versioned
  form resources and known-good regression fixtures are pinned.

The annual profile can use the posted tenant ledger or current/comparative audited PCN
snapshot CSVs. Use ledger mode only when its fail-closed mapping and balance controls pass.
Use snapshot mode for a documented audited closing source that cannot be reconstructed
faithfully from a migrated or neutralized ledger; retain both source filenames and SHA-256
checksums.

## Separation of responsibility

- The Luxembourg accounting skill determines the transaction treatment, reporting period,
  evidence requirement, and filing artifact.
- Odoo localization supplies configured accounts, taxes, mappings, tags, and report data.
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
