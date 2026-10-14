# Luxembourg filing generator implementation and validation

**Historical implementation report:** the custom annual TVA generator was later
removed, then restored on Odoo accounting results. See [current restoration](ANNUAL_TVA_RESTORATION.md).


Later [annual completion work](TVA_COMPLETION_20260908.md) supersedes earlier
annual-core/reconciliation/XSD-availability exclusions where explicitly stated.


2026-09-08 — eis-odoo; coordinated platform validation in the existing workspace.
No production deployment, client-ledger mutation, email, filing or payment was
performed. Existing unrelated working-tree changes are preserved.

## Monthly extension

[Monthly TVA follow-up](MONTHLY_TVA_20260908.md) supersedes this report's earlier
monthly XML exclusion and source versions. TVA_DECM/model 1 is now implemented
for 2023–2026; annual reconciliation for monthly filers remains excluded.

## Status boundary

| Layer | Status |
| --- | --- |
| Source | Quarterly TVA strengthened; separate annual TVA and standard-PCN abbreviated annual-accounts XML preparation implemented; immutable XML/calculation versions and review PDF added. |
| Host tests | 714 host tests passed; 63 focused checks include 49 pure filing-generator cases. One existing Starlette/httpx deprecation warning. |
| Odoo integration | Final frozen snapshot: fresh installation and baseline-to-current upgrade each passed 85 tests, zero failures/errors. Three real wkhtmltopdf PDFs exported with matching immutable XML/snapshots. |
| Deployed | **No.** Platform recheck: serving Odoo remains 17.0-20260504; serving/installed TVA remains 17.0.3.0.0. Source TVA is 17.0.4.0.0; eCDF base/annual accounts are 17.0.2.0.0. |
| Tenant configuration | Distinct from installation. Latest census: annual addon installed in 19 of 23 tenants, absent in the same four as the readiness audit. Prior missing payroll/eCDF settings are not filled by this work. |
| Authority accepted | Only the specified reference TVA XML has **user-confirmed** eCDF acceptance. No independently checked receipt and no new-output acceptance/submission is claimed. |

## Pinned specifications and actual controls

Original official bytes, URL, retrieval date, year/model and SHA-256 are in
[`sources.json`](../../odoo_addons/l10n_lu_ecdf_base/resources/forms/sources.json).
The 45 resources comprise 2023–2026 public fieldlists and arithmetic-rule PDFs
for TVA_DECT, TVA_DECA, CA_PLANCOMPTA, CA_BILANABR and CA_COMPPABR, four standard
mapping XML downloads, and the public eCDF XML v2 example. Extracted rule text
and compiled JSON are retained; `scripts/compile_ecdf_profiles.py` reproduces
JSON without network access. Original downloads are not rewritten.

Official entry points:

- [eCDF forms](https://ecdf.b2g.etat.lu/ecdf/forms): per-year fieldlists, form labels and arithmetic rules.
- [Standard tableau de passage](https://ecdf.b2g.etat.lu/ecdf/pcnMappingTables): exact PCN field pairs and statement destinations.
- [XML structure](https://ecdf.b2g.etat.lu/ecdf/xmlstructure) and [public v2 XML example](https://ecdf.b2g.etat.lu/ecdf/formdocs/eCDF_XML_file_example-FR.pdf): declaration groups and standard mapping element.
- [Developer connection documentation](https://ecdf.b2g.etat.lu/ecdf/formdocs/eCDF-Interface_developers_connection_documentation-01-FR.pdf): access to the restricted technical area.

The JSON compiler captures field types, arithmetic totals, aliases, numeric ranges,
forbidden fields and rate-labelled pairs. It does **not** compile all natural-language
conditional rules. The implementation separately enforces supported entity/regime,
periods, identity formats, balanced PCN, cross-statement totals, mapping coverage,
input finiteness and supported annual-field subsets. This is not exhaustive
current-form validation. The latest developer XSD and full interface test contract
remain unavailable; the legacy envelope XSD is not promoted to a current schema.
Annual versions therefore remain `generated` with explicit partial-control scope.

## Implemented filing profiles and exclusions

### Quarterly TVA

2023–2026, TVA_DECT/model 1, exact calendar quarters, sales/accrual regime.
All pinned numeric field IDs can be retained, including previously unsupported
nonzero fields. Unknown fields fail explicitly. Domestic sales, signed credit
notes, EU/reverse-charge bases/taxes and independent deductions are covered by
regressions. Odoo `tax_tag_invert` is now honored; previously sales balances could
have the wrong sign. Unrecognized nonzero LU tags fail with the journal-item/tag
IDs rather than disappearing.

Rate pairs come from the effective form definition: 16% uses 901/902, while
701/702 remains 17%, including on the 2023 form for old-rate cases. This is not a
year-only rate switch. Tax-point/treatment evidence must select the appropriate
pair; the generator does not infer tax points from the requested return year.
Other-rate fields require explicit percentage inputs and support fractional rates.
Rounding uses Decimal and half-up cents. Supplied/calculated differences are
retained in the calculation trace. Deductions are never automatically equal to
reverse-charge liability; the previous unconditional field-461 assignment was
removed.

Recompute, declaration input edits and field-line create/write/unlink detach current
XML/PDF/validation evidence. Historical versions survive. The PDF for a generated
quarterly XML reads its immutable snapshot rather than mutable current lines.
Monthly TVA, cash accounting and special-regime choices remain excluded.

### Annual TVA

Separate `lu.annual.vat.declaration` and `TVA_DECA` serializer, 2023–2026/model 1.
Supports standard full-calendar-year sales/accrual core returns for evidenced
annual-only or quarterly filing regimes. Annual sales by activity, annual
input-VAT components and adjustments use annual formulas, not quarterly field
aliases. Four matching, digest-referenced quarter snapshots are required for
quarterly reconciliation; annual/periodic totals and differences are retained.
Differences are disclosed for explanation/review, not silently erased.

Excludes monthly reconciliation, TVA_DECAS, cash accounting, partial-year/cessation
returns, repeated annex tables and unsupported annex-specific inputs. The source
`CORE` field subset and precise exceptions are the executable boundary. The new
model requires explicit annual field inputs and source evidence; automatic
classification of an entire ledger into annual activity/annex fields is **not**
implemented. Existing annual PDFs found on befree are retained evidence, not an
assumed annual-only regime or a validated XML reference.

### Annual accounts

2023–2026/model 1, EUR, evidenced small-entity abbreviated presentation and the
standard PCN2020 mapping. Generates CA_PLANCOMPTA, CA_BILANABR and CA_COMPPABR in
one DeclarationGroup, followed by `<MappingTable mapping="standard"/>` as in the
public v2 example. The exact standard mapping XML and checksum accompany the
source profile; narrative notes and other LBR attachments remain separate.

PCN uses net debit/credit balances at official leaf accounts and aggregates the
published hierarchy. An optional evidenced source-account-to-PCN-leaf map handles
nonstandard chart codes. Unmapped nonzero codes, ambiguous parent balances,
sole-proprietor 106 detail and nonzero closed-result account 142 fail explicitly.
P&L remains unclosed; current result derives from classes 6/7. Both current and
comparative statements are calculated independently, with balance-sheet equality
and P&L/current-result controls. Average staff, including zero, requires explicit
confirmation/evidence. CSV duplicates, nonfinite values, negative sides and
simultaneous debit/credit net balances are rejected; raw CSV hashes are retained.

The Odoo annual-account model retains its twelve-month financial-year constraint,
including shifted years; future year-end generation is rejected. Custom tableau
mappings, IFRS/exemptions and other presentations are excluded. Legacy three-PDF
annual reports remain available; for an XML package use the **new version's PDF**,
which shows the same fields and snapshot/XML hashes. Do not mix a legacy PDF
calculated by the older prefix mapper with the new XML and claim consistency.

## Private regression evidence

The specified original is Git-ignored and unchanged; SHA-256 verified:
`a4db6d8c9ae8161dd7cada9a22a37b5add157f556e85727caab6a75eaa3c3e59`.
The controlled reconstruction matches all **58 numeric fields**, both regime
choices, and has no additional fields or changed transport fields. Numeric
formatting is compared semantically (integer zero and decimal zero); the selected
reference field set is preserved. Production generation never uses client-derived
amounts or identifiers as defaults.

A broader befree search located 2024–2025 deposited-labelled PCN, balance/P&L PDFs,
entry sheets and final PCN CSVs under the private reference library. Direct official
PCN-to-statement comparisons match every extracted current-year financial field:
32 balance and 29 P&L fields in 2024, and all 64 balance/58 P&L fields including
comparatives in 2025. **183 annual fields compared, zero mismatches.** The 2024
comparatives could not be independently derived without the 2023 PCN. These
comparisons validate mapping against supplied documents, not their receipt authenticity.
Legacy CSV codes are not assumed to be current official PCN leaves.

Annual TVA PDFs from 2024 and 2025 yielded 402 and 401 numeric fields respectively,
including 15 nonzero fields each. All supported core calculations match; excluded
annex fields are zero in these references. This provides no evidence of annex
support or acceptance of newly generated annual XML.

Reproduction tool: `scripts/verify_private_ecdf_reference.py` accepts explicit
reference paths and expected source hash. It writes only source hashes, field
counts, mismatch IDs and acceptance limitations. Results:
[`private-reference-comparison.json`](../examples/ecdf/private-reference-comparison.json).
No original private XML/PDF/CSV is committed or included in addon resources/images.
Other saved XML drafts are not used as accepted fixtures.

## Reproducible samples and rollout

`python scripts/generate_ecdf_samples.py --output /tmp/ecdf-samples` produces three
synthetic XML/snapshot packages and hashes without network, credentials or Odoo.
Retained samples: [`examples/ecdf`](../examples/ecdf). Render the same snapshots through
`ecdf.filing.version.action_generate_pdf` in dedicated Odoo for the combined review
PDF. XML is deterministic for identical facts and explicit transport values; PDF
bytes can contain renderer metadata, so their archived hash is recorded rather
than claiming byte-identical rerendering.

Platform owns rollout, using the detailed plan in
[ODOO_OPERATIONAL_AUDIT_20260908.md](ODOO_OPERATIONAL_AUDIT_20260908.md): freeze/hash
artifacts; back up tenant DBs and filestores; drain jobs; build the matching bootstrap
image and stage serving addons without deleting unrelated modules; stop stale
registries; install/update each tenant under controlled ensure; restart matching
code; verify versions/configuration/health and resume. Rollback after migrations
requires coordinated DB+filestore+code restoration. Accompanying app changes use
`sh scripts/deploy.sh` for production/test parity; that script alone does not
roll out Odoo addons. **Stop before deployment and request approval for the concrete
rollout.** No approval is required merely to finish this isolated implementation.

## Remaining blockers and exact evidence requests

- Current eCDF developer XSD and detailed v2 XML/form/interface test contract,
  including applicable annual DeclarationGroup/MappingTable requirements. A server
  path to an existing downloaded developer-resource folder is sufficient; do not
  supply authority credentials to the tenant agent.
- Interface-scope confirmation for annual accounts/annual TVA under the intended
  configurable identifier. ZILFMC is evidenced in the accepted quarterly file;
  neither a new identifier requirement nor annual approval is inferred.
- 2023 deposited PCN or audited leaf-level closing snapshot to independently test
  the 2024 comparative column. Already located 2024–2025 documents need not be resent.
- Full annual annex/simplified/monthly/other-regime support and complete current
  schema/conditional-rule validation remain explicit future work.

## Final isolated verification

- Host suite: **714 passed**, one existing deprecation warning; focused suite **63 passed**.
- Frozen Odoo snapshot: **85 passed on fresh install; 85 passed on upgrade**, zero
  failures/errors. Upgrade begins from a fresh committed baseline, never a client
  database/template. Source tar SHA-256:
  `509daa393e4df4896bcb8fe1fbae0e7582eca2136c7480da5fd4e28951e5e8dd`.
- Real PDF rendering uses isolated Odoo HTTP, cron off, no host ports, synthetic
  company/CSV inputs, wkhtmltopdf 0.12.6.1. Temporary HTTP container stopped.
- Matching retained [Odoo packages](../examples/ecdf/odoo/) contain exact XML,
  calculation JSON, validation report, review PDF and verified SHA-256 manifests.
  These differ from independent offline samples; never mix the two sets.
- Annual accounts' exhaustive field-table review PDF is 58 pages for this minimal
  fixture. It works as snapshot evidence but needs a more compact reviewer layout;
  it is not an official interactive form. Existing statement PDFs remain available.

Full integration procedure, retained intermediate failures, final logs and PDF
hashes: [platform validation report](ODOO_FILING_SNAPSHOT_VALIDATION_20260908.md).
No source deployment, tenant upgrades or authority submission occurred.
