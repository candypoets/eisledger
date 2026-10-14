# Shared eCDF FileReference allocator — source freeze, 2026-09-15

Source implementation complete and frozen for Trust-owned controlled rollout. No deployment,
paid accounting replay or live-client inspection performed by Odoo specialist. Existing synthetic
DB nominated by Trust: `acct_tnt_918eb7909be9c169c76e`; integration not yet run at freeze.

## Contract and guarantees

One internal service (`ecdf-allocator`) and one durable SQLite file shared by production/test
orchestrators and all tenant databases. Tenant-scoped bearer tokens authenticate the caller;
API payload has only `{prefix, request_key}` where request_key is a SHA-256 fingerprint.
No caller-selected tenant ID, accounting values, tenant enumeration or registration API exists.
The orchestrator-only provisioning path registers token hashes and saves each tenant token.
See [platform contract](../ECDF_ALLOCATOR_PLATFORM.md).

`POST /internal/ecdf/references` returns `{reference, request_key}`. Transactional
`BEGIN IMMEDIATE` reservations have unique constraints on the full reference, prefix/second/
sequence, and tenant/request key. The official format is preserved:
`PREFIX` + `XYYYYMMDDTHHMMSS` + sequence `01`–`99`; no random nonce is added.
The timestamp is UTC wall-clock time. On exhaustion or a backwards clock, allocation releases
its transaction and waits for wall time to catch up, bounded by a monotonic deadline (default
2 seconds). It never generates a future timestamp to bypass exhaustion. A retryable 503 is
returned when time/storage cannot satisfy allocation. Committed reservations survive process
restart and lost HTTP responses. Retrying the same tenant/key returns the same reference;
changing prefix under the same key is a conflict. Separate tenants cannot retrieve each other's
reservation by choosing the same key.

Odoo builds the fingerprint locally from source model/record, company, prefix/interface,
calculation snapshot and relevant transport facts. Only the digest leaves the database.
All four exporters use `_lu_reference_for`: monthly/quarterly TVA, annual TVA, annual accounts.
The persisted `ecdf_reference_request_key` distinguishes unchanged retries from changed input.
Identical re-export retains its saved reference; changed generation facts reserve a new one.
A remote reservation surviving a rolled-back Odoo transaction remains reserved and its key is
reusable. Abandoned reservations are deliberately not recycled.

Existing pre-allocator references remain retained, including prior immutable versions. This
change does not repair possible historical database-local collisions or rewrite past files.
Backups must preserve allocator reservations, tokens and tenant state together; never reset or
fork the allocator store into competing production writers. SQLite multi-process guarantees
assume the single local host store defined by Compose, not replicated independent SQLite files.

## Configuration and readiness

`ir.config_parameter`:
- `l10n_lu_ecdf.allocator_mode=shared` (default when absent);
- `l10n_lu_ecdf.allocator_url=http://ecdf-allocator:8080` (base URL);
- `l10n_lu_ecdf.allocator_token=<tenant-scoped provisioned token>`.

Explicit `local_test` exists only for isolated arithmetic/legacy ORM tests. It is never selected
because shared allocation failed. No production bootstrap enables it. Shared client has a
5-second HTTP timeout, rejects redirects, disables proxy discovery, validates response prefix/
request binding and emits sanitized errors without credential/response-body disclosure.

ZILFMC remains operator-selected, not verified CTIE assignment or activation. Prefix 000000
remains synthetic/test-only. Explicit configured prefixes remain intact. Matricules are not
inferred or changed. New immutable version reports continue to say submission_ready=false,
authority_acceptance=false and disclose test-only prefix, unverified mandate/activation.
Allocation supplies no filing authority or external credentials.

## Source and upgrade requirements

Odoo source versions now:
- `l10n_lu_ecdf_base` **17.0.6.0.2**;
- `l10n_lu_ecdf` **17.0.10.0.2**;
- `l10n_lu_ecdf_annual_accounts` **17.0.3.0.2**.

Upgrade **all three**, because periodic TVA, annual TVA and annual accounts gained a persisted
request-key field. Deploy serving addon code and matching bootstrap image. Trust owns
`sh scripts/deploy.sh`, shared service readiness and production/test image parity. Backfill
existing registered tenants through `python -m eisledger.ecdf_allocator_provisioning --tenant
<opaque-id> --apply` from their orchestrator; never print token values. New bootstrap provisions
these settings automatically. Verify fictional fixture matricule before accounting replay.

Odoo-owned source: `src/eisledger/ecdf_allocator.py`, `ecdf_allocator_api.py`;
base `services/reference_client.py`, `models/res_company.py`; all three exporter model files;
all three manifests; base tests, combined annual-accounts shared-exporter ORM test, and explicit
local_test configuration in existing isolated tests; `tests/test_ecdf_allocator.py`.
Platform-owned service/provisioning/config/Compose/bootstrap/deploy changes are documented
in ECDF_ALLOCATOR_PLATFORM.md. Existing unrelated dirty changes preserved. No commit.

## Executed verification

221 selected host tests passed:
`tests/test_ecdf_allocator.py tests/test_ecdf_allocator_platform.py tests/test_ecdf_generators.py tests/test_odoo.py`.
Tests cover multi-process/multi-tenant concurrency, threaded same-key retries, restart persistence,
clock rollover/rollback, bounded exhaustion, lost committed-response retry, auth isolation,
503/private-error behavior, unavailable client and response binding, and real SQLite/API/client
allocation consumed by all four pure serializers. Compile and scoped diff checks passed.
Platform separately reports its wider provisioning/upgrade safety/deployment/service checks pass.
These do not prove deployed network reachability or native ORM installation/upgrade success.

## Native checks for Trust-controlled execution

Do not run until existing serving source/network and the dedicated synthetic schema are ready.
Use the existing controlled Odoo upgrade/test runner (no new Odoo server/container and no client DB):

```text
--database acct_tnt_918eb7909be9c169c76e
--update l10n_lu_ecdf_base,l10n_lu_ecdf,l10n_lu_ecdf_annual_accounts
--test-enable
--test-tags /l10n_lu_ecdf_base:TestEcdfInterfaceDefault,/l10n_lu_ecdf_annual_accounts:TestSharedReferenceExporters
--stop-after-init --no-http
```

Keep connection configuration inside the orchestrator/existing Odoo environment; never give
agents PostgreSQL credentials or Docker sockets. Full optional regression scope is those three
addons after these targeted checks pass.

`TestSharedReferenceExporters` executes actual ORM generation for monthly, quarterly, annual TVA
and annual accounts, shared-mode configuration, repeated-reference identity and changed-input
allocation, test-only provenance and failure refusal. Its external boundary is stubbed; the host
suite separately tests the genuine API/client/SQLite. `TestEcdfInterfaceDefault` covers existing/
fresh defaults, explicit local_test allocation, shared-mode failure with no fallback, and keys.
Both test classes are imported and tagged post_install,-at_install. Requires all three addons.

After deployment/backfill, separately run an actual tenant-bound HTTP allocation through Odoo
with a stable synthetic key and repeat it, check returned reference equality, then generate
synthetic exporter artifacts. No authority acceptance/submission is part of that smoke test.
At this source freeze, **native ORM and deployed network tests remain unrun**. Trust must hold
paid four-job replay until these integration checks and fixture completeness pass.
