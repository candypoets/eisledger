# TVA completion work — 8 September 2026

**Historical implementation report:** the custom annual TVA generator was later
removed, then restored on Odoo accounting results. See [current restoration](ANNUAL_TVA_RESTORATION.md).


Source TVA **17.0.6.0.0**, eCDF base **17.0.4.0.0**. No deployment, client ledger
mutation, email or external filing. This report supersedes the earlier annual-core,
monthly-reconciliation and public-XSD availability limitations where stated below.
It does **not** label the whole addon or all client preparation complete.

## Completion task matrix

| Task | Implemented outcome | Remaining boundary |
| --- | --- | --- |
| Annual versus 12 monthly returns | Twelve distinct matching-year TVA_DECM immutable versions; source hashes/IDs, controls 103/104/105, retained differences and explanation notes. Automatic current-version selection or explicit version selection. | Missing/duplicate versions are precise exceptions. Preparation is not evidence that a periodic return was filed. |
| Derive annual return from Odoo | Posted company/year journal items, common rate-tag carry-over, evidenced account/tag classification, annual/annex fields and full contribution snapshot. Unmapped amounts remain visible while classified work is retained. | Annual activity/deduction split, expense classification and non-ledger facts require evidence. No universal default chart or unsupported inferred zero. |
| Annual annexes | Scalar numeric/text fields, employee totals, expense totals, stock hierarchy/splits, private-use calculation, 42-row supplementary expense table and cross-totals. Same snapshot drives XML/PDF. | Source stock splits, staff, use proportions and descriptive fields must be supplied when applicable. No full arbitrary-client source-data coverage claim. |
| Filing regimes | Separate TVA_DECAS profiles, explicit standard annual sales/receipts and year-specific special-regime choices; evidenced manual cash preparation. | DECAS applicability is not inferred from company size. Automatic arbitrary cash extraction and partial-year/cessation cases remain open. |
| Supported cash calculations | RPC `calculate_cash_workpaper` for ordinary EUR single-rate evidenced operations, partial/prior-year settlements and deductible fraction; per-operation exceptions preserve unaffected results. | Mixed-rate/FX/ambiguous allocations, exceptional tax points and entry/exit adjustments need separate supported workpapers. Do not relabel accrual data as cash. |
| Official XML validation | Public official v2 XSD and technical documentation located, pinned unchanged; exact-schema validation with xmlschema 4.2.0. Independent Xerces agrees. | Latest interface-specific test requirements and authority acceptance are unverified; XSD success is not full statutory/client validation. |
| Complete supported-client workflows | Isolated synthetic monthly-to-annual and annex/simplified workflows tested; see final results below. | Coordinator confirms no verified client regime/annex inventory. Population coverage cannot be established without that evidence. |

## Specifications and concrete corrections

The [source manifest](../../odoo_addons/l10n_lu_ecdf_base/resources/forms/sources.json)
records URL, retrieval date, model/year and SHA-256. New resources include four
independent TVA_DECAS fieldlist/rule pairs, the official v2 XSD and technical PDF.
Existing original resources are preserved. Derived JSON now includes conditional
required-field dependencies. Research of dated statutory cash provisions, source
inconsistencies and exact unresolved questions is retained in
[TVA_SPECIFICATION_RESEARCH_20260908.md](TVA_SPECIFICATION_RESEARCH_20260908.md).

- [Official v2 XSD](https://ecdf.b2g.etat.lu/ecdf/formdocs/eCDF_file_v2.0-XML_schema.xsd):
  `4e82a3e1e34b885bd829bfe09f16405d8bcc77fe3168745369b5dc758c72e466`.
- [Technical documentation](https://ecdf-developer.b2g.etat.lu/ecdf/formdocs/eCDF_file_v2.0-XML_documentation-01-EN.pdf), dated 24 November 2022:
  `2abf6e92731dac51c5aba15f7ed052a631ecbbf3007204951d53d411a6b70b76`.

The official XSD's `[\P{Cc}]+` text pattern contains one backslash. libxml2 rejects
ordinary text against it; xmlschema and Java/Xerces accept ordinary Unicode and
reject controls. This is a validator discrepancy, not a proven schema typo or new
libxml2 regression. No schema modification is shipped. Platform pinned xmlschema
4.2.0/elementpath 5.1.4 and prepared serving/bootstrap dependency changes without
deployment: [dependency plan](ODOO_XMLSCHEMA_DEPENDENCY_PLAN.md).

Concrete defects corrected during expansion:

1. Annual rate extraction previously interpreted stock opening/closing columns as
   VAT base/tax pairs. Only tax-rate pairs before section III are now extracted.
2. The former annual core omitted the computed deduction grouping 179. Its 090/092/
   228 components now flow into annual deductible total 104 correctly.
3. Bidirectional stock split equations are treated as controls with one evidenced
   split, avoiding circular evaluation or fabricated classification.
4. Annual full-year day/month fields 233–236 and explicit RCS deposit choice
   998/999 are now validated. Regeneration of old annual records requires the
   missing fact, while immutable old evidence survives upgrades.
5. Annex totals, descriptive-field dependencies and the documented table row limit
   are checked. Choices, table rows and reconciliation are included in the PDF snapshot.

## Preparation contract

Detailed operator API and examples:
[annual-tva-preparation.md](../../skills/odoo-accounting/references/annual-tva-preparation.md).

`source_mode='ledger'` performs fresh posted-ledger computation on preparation.
Map actual tenant account IDs to annual fields with explicit debit/credit sign and
reason; map periodic tags where their annual category needs classification. Common
pinned tax-rate pairs carry automatically. Duplicate contributions to the same field
from one journal item fail. External adjustments are separately additive and evidenced.
The exact ledger entries, classification and contributions are frozen in the version.

`action_prepare` returns a version ID when XML is generated, or false with retained
`exceptions_json` and `preparation_state='needs_review'`. It no longer relies on an
exception/transaction rollback to represent missing facts. Read the state as well as
the return value: unexplained reconciliation differences retain generated XML but
keep review outstanding. Old versions remain immutable; input changes detach current
artifacts. Repeat preparation with unchanged ledger/periodic facts is idempotent.

Standard full-year DECA requires evidenced deposit status. Sales is default; manual
cash fields require cash calculations and supporting evidence. Ledger-mode cash
preparation explicitly reports its missing allocation/transition workflow. The cash
workpaper helper can complete supported ordinary operations without waiting for
unrelated exceptional cases. It is not a pre-certification prerequisite.

DECAS uses its own definitions and arithmetic, not a trimmed DECA serializer.
The 2025 static preview is V001 while fields/rules are V002; the linked explanatory
notice describes 2019 law. The current field/rule profile and dated legislation take
precedence for implementation; full version equivalence was not established.

## Validation evidence

- Focused host checks: **170 passed**, including **156 pure generator/workpaper cases**.
- Full host suite: **825 passed**, one existing Starlette/httpx deprecation warning.
- Original public XSD is validated offline with entities/resource access constrained.
  Numeric-only and Unicode-text samples pass; control-character text fails.
- New regressions cover four annual years, 12-month reconciliation, missing/duplicate/
  wrong-form snapshots, stock splits, deduction grouping, private-use facts, table
  limits, mandatory descriptions/deposit choices, separate simplified profiles,
  ledger exceptions, PDF snapshot fields and ordinary cash settlement calculations.
- Final-v2 Odoo: **91 fresh-install and 91 upgrade tests passed**, zero failures/
  errors. Upgrade starts from the previous validated source release in a new test
  database; HEAD predates the annual model, so this is not described as a committed-
  baseline annual migration. Prior immutable XML/snapshot hashes survive.
- Public-action invoice-ledger → twelve monthly versions → annual reconciliation →
  real XML/PDF passes. Office expense and input VAT are explicitly classified into
  annex 332/333 and deduction 085. Annual 103/104/105 are 183.60/8.50/175.10;
  monthly differences are zero. Missing mappings/months retain precise exceptions.
- [Sixteen retained packages](../examples/ecdf/annual-expanded/README.md) pass independent
  unchanged-v2-XSD, byte/hash, choice/table and PDF checks: **1,068 emitted XML
  numeric fields and 3,419 PDF snapshot rows, zero mismatches**.
- A later cash-helper-only malformed-input fix was tested separately through the
  public Odoo RPC helper against a final isolated snapshot, with no database mutation.
  Do not claim the earlier 91-test runs covered that later pure-helper delta.
- Original accepted quarterly XML SHA-256 remains unchanged. Controlled private
  quarterly/annual reference comparison reran successfully; no private originals
  were copied into addons or the sample packages.

[Platform validation report](ODOO_ANNUAL_LEDGER_VALIDATION_20260908.md) retains
source/log hashes and exact runner details. The final addon archive SHA-256 is
`d39733e784db14e34798d5db05cacaea3cc96e54b65b1140f42877cae3b0645a`.
The temporary HTTP container is stopped. No deployment or authority action occurred.

## Remaining completion criteria

These are still explicit tasks, not an addon-wide completion claim:

1. Establish each supported tenant's actual regime, effective dates, annex needs,
   source completeness and company identifiers. No verified population inventory
   is available; no client facts or ledgers were inspected/modified in this work.
2. Implement additional automatic cash allocation/transition cases from evidenced
   payment histories and dated treatment, including mixed rates, FX and exceptional
   tax points. Meanwhile prepare supported cases with the supplied workpaper path.
3. Implement partial-year/cessation form dates and related treatment when required.
4. Complete remaining form-specific/statutory controls and resolve documented source
   version/notice discrepancies. Obtain interface-scope/latest-contract confirmation;
   no authority receipt or new-output acceptance has been checked.
5. After review and approval, platform must roll out matching dependencies, serving
   addons, bootstrap image and tenant database upgrades with backups and rollback.
   Application deployment alone is insufficient. No rollout was performed here.
