# Native event-runner test environment

The host-side controller is `scripts/odoo_test_env.py`. It operates a dedicated
Odoo/PostgreSQL pair, not the production stack or the deployed HTTP test service.
The JS runner executes directly from the current worktree. No production or
HTTP-test image deployment is required to test this development checkout.

## Start and inspect

```sh
uv run python scripts/odoo_test_env.py up --pool 2
uv run python scripts/odoo_test_env.py doctor
```

The default root is `/srv/eisledger-event-tests/<worktree-path-hash>` and Odoo binds
only to `127.0.0.1:18089`. Use `--root PATH` before the command and a different
`up --port PORT` for another checkout's simultaneous environment.

The controller builds `Dockerfile.odoo-bootstrap` under a content-addressed test
tag. Serving and bootstrapping use that exact image ID. PostgreSQL's running image
ID is retained as well. Images, addon contents, installed module versions and
per-tenant ledger identities appear in `doctor.json`; a changed addon build is
rejected until a new environment root is selected. The test bridge and data
volumes are separate from production. PostgreSQL has no published port. Cron is
disabled, and no production mailbox/payment/filing credentials are supplied.
Database listing/management is enabled on this dedicated loopback server because
Odoo otherwise blocks database removal; management requires its private master
password.

The warm pool contains newly bootstrapped databases with no scenario transactions.
Acquiring a tenant consumes it permanently; used databases never return to the
pool. No database cloning or existing client templates are used. `fill --pool 2`
replenishes the pool and can run while already-acquired scenarios execute. Pool
allocation/provisioning is serialized, so acquisition waits if a fill is active.

## Acquire and run

```sh
uv run python scripts/odoo_test_env.py acquire acceptance --company 'Example SARL'
uv run python scripts/odoo_test_env.py run acceptance --acceptance

uv run python scripts/odoo_test_env.py acquire consulting --company 'Atelier Tilleul Conseil S.à r.l.'
uv run python scripts/odoo_test_env.py run consulting --scenario consulting --stage 0 --ocr-root /path/to/local-ocr/root
uv run python scripts/odoo_test_env.py run consulting --scenario consulting --stage 1 --files S-01.pdf B-01.pdf --label invoices --ocr-root /path/to/local-ocr/root
uv run python scripts/odoo_test_env.py run consulting --scenario consulting --stage 1 --files bank-EUR-2025-01.pdf --label bank --ocr-root /path/to/local-ocr/root
```

Acceptance uses explicit scripted decisions for the existing INV-840/INV-841 and
POS-101 synthetic sources. Odoo operations, calculations, posting, reconciliation,
native read-back and event handlers are real. It tests a later bank email resolving
an older invoice, duplicate delivery and a lost response after native posting
commits. The final prose adapter is mocked; the production final event handler
validates and persists it. It never sends mail. The test creates explicit native
fixture revenue accounts and a source-specified tax before execution; this is not
proof of autonomous onboarding or correct tax selection by a live model.

Frozen scenario runs use the existing `full-year-20260915-complete` library and
`release_stage`, actual PDF extraction/OCR, live TypeSafe Jev and native Odoo.
Only selected documents and the original stage message reach intake. Final prose
is still mocked. Model calls have one shared initialization/budget per job, with
300 calls and a $1 reservation bound for this explicit lab driver. Reservations
are not reported billing. The original scenario assertions/expectations are not
fed to the model. Partial stage selections are recorded as such.

Both lanes start at email intake in the new `runTenantJob`, use the kind catalog,
persist the same account registry across email runs, drain accounting and vault,
and execute final correspondence outside those loops. They do not invoke the
old lab workflow scheduler. The harness asserts no ready/in-flight accounting
work remains at final drafting. A settled run can still contain pending/failed
work: inspect its findings, not just the process exit code.

Each run owns an opaque tenant database, workspace and private RPC credential.
Only the host controller receives Docker/PostgreSQL access. The JS runner receives
its tenant's RPC credential. Execution locks prevent concurrent runs or destruction
of the same tenant. Independent tenants can execute concurrently.

## Evidence and cleanup

`runs/<run>/<label>/` retains source manifests, code hashes, Jev requests/responses,
RPC diagnostics, immutable event/bucket snapshots, native snapshots in acceptance,
and final draft artifacts. Keep the failed tenant for inspection. Explicit removal:

```sh
uv run python scripts/odoo_test_env.py destroy acceptance
uv run python scripts/odoo_test_env.py fill --pool 2
```

Destroy drops only the manifest-owned database and removes that tenant's workspace
and secrets. Control-plane reports remain. The warm Odoo/PostgreSQL services remain
running for subsequent tests. These are integration commands, not part of ordinary
unit tests; `tests/test_odoo_test_env.py` checks controller boundaries without Docker
or native database connections.

## Historical foreign-currency fixtures

[Historical FX support](HISTORICAL_FX_SUPPORT.md) documents frozen ECB source
bytes, the native preload command, event-driven acquisition and the foreign
bank-account adapter. Its native harness requires a separate FX environment
root and port; it refuses the reserved port 18089. Preload only an explicitly
acquired test tenant before scenario execution. It never clones a client database.
