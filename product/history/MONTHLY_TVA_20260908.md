# Monthly TVA implementation — 2026-09-08

**Historical implementation report:** the custom annual TVA generator was later
removed, then restored on Odoo accounting results. See [current restoration](ANNUAL_TVA_RESTORATION.md).


Later [annual completion work](TVA_COMPLETION_20260908.md) supersedes earlier
annual-core/reconciliation/XSD-availability exclusions where explicitly stated.


TVA_DECM/model 1 is implemented for published 2023–2026 profiles. No deployment,
client-ledger write, email, authority submission or payment occurred. This extends
[the filing generator report](FILING_GENERATORS_20260908.md); its earlier exclusion
of monthly XML is superseded. Annual reconciliation for monthly filers remains
outside the separate annual generator's supported regimes.

## Source and official specifications

Source TVA version is **17.0.5.0.0**; eCDF base **17.0.3.0.0**; annual accounts
remains **17.0.2.0.0**. Existing serving versions are not changed by these edits.

Eight original monthly resources are newly pinned: fieldlist and arithmetic-rule
PDF for each year. The [source manifest](../../odoo_addons/l10n_lu_ecdf_base/resources/forms/sources.json)
records original URLs, retrieval date, model/year and SHA-256. Original bytes are
preserved; derived text/JSON is reproducible with `scripts/compile_ecdf_profiles.py`.
Official discovery uses the [eCDF form catalogue](https://ecdf.b2g.etat.lu/ecdf/forms)
and its monthly January/model-1 selectors, for example
[2024 monthly form resources](https://ecdf.b2g.etat.lu/ecdf/forms/popup/TVA_DECM_TYPE/2024M01/FR/1/descr).

The compiled monthly fields, arithmetic, aliases, ranges, forbidden/required fields
and rates match the corresponding quarterly profile in each year. Each monthly
profile nevertheless has its own type, original resources and checksum; runtime
never substitutes the quarterly profile. Supported rates use the rate-labelled
fields, including historical 2023 pairs, not a year-only rate switch. Supported
months are 1–12 under the pinned year/model; this does not establish whether a
future period is open for submission or cover a subsequently revised form.

The latest restricted developer XSD and complete conditional/interface contract
remain unavailable. Local tests cover the legacy envelope and implemented public
controls, not complete current form validation or authority acceptance. The
user-confirmed accepted quarterly reference does not prove monthly acceptance or
interface scope. Interface identifiers remain configurable.

## API and lifecycle

Create `lu.vat.declaration` with `filing_frequency='monthly'`, exact calendar-month
`period_start` and `period_end`. `period_number` is the month. The form view exposes
frequency. Default is `quarterly`, preserving existing callers and upgraded records.

`action_generate_xml`, `action_validate_xml` and `action_generate_pdf` select the
monthly form and immutable `ecdf.filing.version`; PDF and XML share calculation
fields and snapshot/XML hashes. Frequency/date/input changes and recomputation
invalidate current artifacts and validation evidence, retaining historical versions.
February requires its actual month end (29 in 2024; 28 in 2023/2025/2026); partial
months, cross-month and cross-year ranges fail. Monthly XML accepts only period
1–12 and monthly type/model; quarterly validation rejects monthly XML and vice versa.

Sales/accrual remains the supported regime. Unknown nonzero fields cannot disappear;
credit-note signs, independent reverse-charge deductions, zero returns, finite
amounts and half-up rounding use shared controls. Cash accounting remains excluded.
Monthly XML does not enable annual monthly reconciliation, simplified annual forms,
annual annexes or any external filing path.

## Validation and reproducible packages

- Full host suite: **806 passed**, one existing Starlette/httpx deprecation warning.
- Focused host suite: **155 passed**, including **141 pure generator cases**.
  Monthly additions exercise 48 month/year combinations, historical rates and credit
  notes, rounding, zero returns, deterministic XML, legacy schema, cross-form/type
  rejection, invalid periods/dates, unsupported fields and tampered amounts/regimes.
- Two added Odoo tests exercise all four monthly year profiles, real QWeb HTML with
  snapshot/XML hashes, mocked PDF storage/filename checks, recomputation/frequency
  invalidation, leap-year rejection and preserved quarterly default. Real renderer
  validation is recorded separately below; mocked output is never a sample PDF.
- Offline monthly example: [monthly-2024-02.xml](../examples/ecdf/monthly-2024-02.xml),
  adjacent snapshot and [validation manifest](../examples/ecdf/validation.json).
  Reproduce with `.venv/bin/python scripts/generate_ecdf_samples.py --output /tmp/ecdf-samples`.

- Isolated Odoo fresh installation and committed-baseline upgrade: **87 tests
  passed each**, zero failures/errors. Baseline database created fresh, never cloned
  from a client. A quarterly baseline record retained frequency, dates, period
  and its exact XML hash after upgrade.
- Four actual monthly PDF packages (2023–2026) were produced via public
  `action_generate_pdf`, without renderer mocks, from posted synthetic ledger
  entries. Posted 100 minus reversal 20 yields base 80; draft and March entries
  are excluded from February. Each PDF is paired with its exact immutable XML,
  snapshot and validation report, plus byte-count/SHA-256 manifest.
- Independent archived-package comparison verifies every emitted XML numeric
  field (65 per year), every PDF snapshot field (161/163/165/165), nonzero omission
  protection and all exported hashes: **zero mismatches**. First-page visual
  inspection is readable. This is a review table, not an official interactive form.

[Matching packages](../examples/ecdf/odoo/monthly/) and
[comparison results](../examples/ecdf/odoo/monthly/comparison.json) are synthetic only.
Reproduce the offline comparison:

```sh
.venv/bin/python scripts/verify_monthly_ecdf_samples.py --packages product/examples/ecdf/odoo/monthly
```

The retained `reproduce_in_isolated_odoo.py` is the actual fixture, with an exact
isolated-database assertion. It creates synthetic ledger/configuration records;
never run it against a client database. Adapt the assertion only for a new explicitly
dedicated test database. PDF metadata is archived, not claimed byte-deterministic.


Full runner/environment/log evidence: [platform validation report](ODOO_MONTHLY_VALIDATION_20260908.md).
Frozen source tar SHA-256:
`259609d21b27130ca8145ee06121f9fde5cf107f49a9958da5144a0501ee689f`.
The temporary test HTTP container is stopped. Source edits remain undeployed.

## Rollout boundary

The [capability matrix](ODOO_READINESS.md) and repository skill references now include
monthly TVA. Deployment remains a separate approved platform action: freeze source,
back up DBs/filestores, align serving addons and bootstrap image, upgrade eCDF base
and TVA in each tenant, verify old records' quarterly frequency and new monthly
preparation, then restore traffic. Restore code+database+filestore together for
migration rollback. Normal application deployment alone does not update Odoo.
