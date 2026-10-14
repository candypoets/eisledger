# eCDF software Interface configuration — 2026-09-15

Shared cross-database allocation now supersedes the initial database-local allocator below.
See [shared allocator source/validation/rollout status](ECDF_SHARED_REFERENCE_ALLOCATOR_20260915.md).

The user explicitly selected `ZILFMC` as this integration's default XML Interface.
This is an operator configuration decision, **not evidence of CTIE assignment,
activation, validation scope or filing authorization**. Those checks remain unverified.

The preserved private quarterly TVA reference contains this value and has SHA-256
`a4db6d8c9ae8161dd7cada9a22a37b5add157f556e85727caab6a75eaa3c3e59`.
Its acceptance is user-confirmed, not an independently checked authority receipt.
It has not been copied into fixtures or images. Registration ownership still requires
the developer-validation email or an attributed Developers / Interface management
record linking the identifier to the applicable software, plus separate activation evidence.

Official references inspected 2026-09-15:
- https://ecdf.b2g.etat.lu/ecdf/developers — assignment and manual CTIE activation.
- https://ecdf-developer.b2g.etat.lu/ecdf/formdocs/eCDF_file_v2.0-XML_documentation-01-EN.pdf
  — section 4.3.5: software identifier fixed across companies; distinct from transfer
  organisation FileReference prefix and agent/declarant identifiers.

Implementation: shared base service `resolve_ecdf_interface` uses an explicitly
configured nonblank value, otherwise `ZILFMC`. New companies also receive the field
default. Monthly/quarterly TVA, annual TVA and annual accounts all use the company
resolver, including existing companies with empty fields. Resolving the default does
not write company records or rewrite historical XML/snapshots. Explicit overrides remain
available for a deliberately configured integration; no prefix or matricule is changed.
Missing software Interface is internal integration configuration, never a client fact.
Pure serializers still accept an explicit interface argument.

Source change is not deployment. Rollout requires serving addon code for base, TVA and
annual accounts, bootstrap image parity, and managed base module upgrade for defaults.
Coordinate with the platform/coordinator and scripts/deploy.sh application parity process;
application image deployment alone is not an Odoo addon rollout. No submission, accounting
job replay or filing authorization is supplied by this change.

## Operator-selected submitting-organisation test prefix

The user subsequently selected `000000` as the temporary default file-reference prefix.
It is the official developer-test example, **synthetic/test-only**, not an assigned
submitting organisation identifier. The intended future business model is submission
under client mandate; this decision does not establish any present mandate or give
agents external credentials or submission authority. Matricules remain unchanged.

The base resolver supplies `000000` for existing blank configuration and as the new
company default, preserving explicit nonblank prefixes. All four exporters allocate
full references automatically. A serialized allocation stream per prefix in the tenant
DB prevents same-second collisions across models, including more than 99 allocations
and clock regression (the logical reference second advances). Existing retained
references are reused for their own draft/version identity as before.

Uniqueness is **database-local**, not a distributed submitting-organisation guarantee.
Independent tenant databases using the same temporary prefix may produce matching
references. Before actual multi-tenant submission, the orchestrator must coordinate
organisation-wide references or reconcile them in the external submission workflow.
No cross-tenant database access or central submission service was added here.

Every newly prepared immutable filing version records the actual XML interface/prefix
and configuration provenance in its snapshot and validation report. `000000` is always
marked test-only, even if explicitly configured. Local version preparation forces
`submission_ready=false` and `authority_acceptance=false`; interface assignment,
activation and mandate remain unverified. The generic review PDF displays this report.
These flags describe local preparation and do not change or erase externally retained
review/acceptance evidence. Previously archived versions are not rewritten.

## Validation and handoff

2026-09-15: `tests/test_ecdf_generators.py` passed all 202 host tests, including
10 default/override combinations exercised through monthly TVA, quarterly TVA,
annual TVA and annual-accounts serializers, unchanged matricules, actual test-only
provenance, and 205 same-time reference allocations with rollover/clock regression.
Addon compile checks and scoped diff whitespace checks passed.

Added ORM tests in base `TestEcdfInterfaceDefault` for fresh/existing companies,
overrides, 105 reference allocations, unchanged matricules and persisted test-only
readiness flags. These ORM tests were **not run** in this assignment. No fresh-install,
upgrade, deployment or production-readiness result is claimed. Coordinator and trust
received implementation and rollout requirements; paired application deployment and
Odoo addon lifecycle remain their responsibility.

Changed source: base services/ecdf.py, models/res_company.py, models/filing_version.py,
base manifest (17.0.6.0.1) and new base/tests; periodic models/lu_vat_declaration.py,
annual models/annual_vat.py, annual-accounts models/annual_xml.py; host generator tests.
Unrelated dirty changes remain preserved; no commit was made.

## Coordinator validation and rollout — 2026-09-15

The first native ORM run exposed an allocator defect: 105 calls produced only two
unique references because SQL read an earlier value while the ORM retained a pending
`ir.config_parameter` update. The allocator now flushes `key` and `value` before
its SQL read under the existing transaction lock. The unchanged native test then
passed: two tests, zero failures/errors, including 105 unique allocations and
forced test-only readiness. Host suite: 916 passed. Schema/context checks passed.

The corrected frozen bootstrap candidate is
`sha256:00e7050be3664e34b4ab8c1cf68a0515a4d94a27573d0ce1b1cfcdbc2534fb8d`.
The existing preparation script's historical CANDIDATE constant was overridden in
memory with this exact built image for this run; the old hardcoded image was not used.

Shared rollout completed with verified backups at
`/root/odoo-docker/backups/shared-upgrade-bc2f84228f629cc4fb6a156b`.
All 29 target databases passed upgrade and unchanged accounting-fingerprint checks;
database inventory was unchanged. Base 17.0.6.0.1 was verified in all 29 databases.
Serving source hashes for all three eCDF addons match the frozen candidate, and
`eisledger-odoo-bootstrap:local` points to that candidate. Only the existing Odoo
server was restarted. Native tests used an isolated disposable PostgreSQL database
and a non-serving Odoo process; that temporary infrastructure was removed.

Application/agent/Vault rollout completed through `sh scripts/deploy.sh`.
The first invocation encountered stale Vault unhealthy status during recovery from
the pause; after both recovered, the final invocation passed paired image checks.
Production/test orchestrators and Vaults report healthy; Odoo HTTP returns 200.
Selected agent runner, instructions, payroll skill and allocator hashes match source.
No accounting-job replay, authority submission or ownership/activation verification
was performed. No commit was created in this rollout. Result-layer readiness
propagation remains a separate Trust workstream; these checks establish the local
immutable-version flags, not end-to-end external-submission enforcement.
