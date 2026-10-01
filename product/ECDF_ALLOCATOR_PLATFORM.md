# Shared eCDF allocator platform contract

The dedicated `ecdf-allocator` service runs the application image and exposes only
the allocator router plus health/OpenAPI. It is not mounted on either orchestrator's
HTTP application. Production and HTTP-test use the same endpoint and SQLite file;
simulation mode never changes the allocator namespace.

- Network: `${EISLEDGER_ODOO_API_NETWORK:-eisledger-odoo-api}`, already shared by Odoo.
- Base URL: `http://ecdf-allocator:8080`.
- Reservation endpoint: `POST /internal/ecdf/references`.
- Host store: `${EISLEDGER_ECDF_ALLOCATOR_ROOT:-/srv/eisledger-allocator}/ecdf.sqlite3`.
- Container store: `/allocator/ecdf.sqlite3`, mounted from that same host directory
  in the allocator, production orchestrator, and test orchestrator.
- Orchestrator configuration: `EISLEDGER_ECDF_ALLOCATOR_URL` (base URL) and
  `EISLEDGER_ECDF_ALLOCATOR_DATABASE` (absolute shared file path), both or neither.
  There is no fallback to either environment's `/data` directory.

Only orchestrators and the allocator mount the shared directory. Odoo and tenant
agents do not receive it. There is no HTTP registration endpoint, shared admin
secret, accounting payload, or body-supplied tenant ID. The orchestrator calls
`register_tenant` directly against the shared store; the HTTP service authenticates
the stored token hash. Protect and back up the whole SQLite state using SQLite's
backup API or a stopped-service snapshot (including WAL), not a live main-file copy.
Do not reset this state between tests or rollouts when prefixes are shared.

## Tenant credentials and bootstrap

Live provisioning creates a distinct random tenant token in the tenant's existing
`bootstrap.json` under `ecdf_allocator: {url, token}`. Atomic writes preserve file
ownership and mode 0400. File locking and persistence before registration make
retries reuse the token. The agent's `odoo.json` does not gain allocator secrets.
The bootstrap container sees only its own existing tenant configuration mount.

On both `create` and `ensure`, bootstrap writes these Odoo parameters:

- `l10n_lu_ecdf.allocator_mode = shared`
- `l10n_lu_ecdf.allocator_url = http://ecdf-allocator:8080`
- `l10n_lu_ecdf.allocator_token = <this tenant's opaque token>`

No platform path enables `local_test`. A registration failure stops that tenant's
provisioning and preserves its token for retry. Bootstrap config is applied in an
Odoo transaction; no credential literal is placed in shell arguments or logs.

## Existing database backfill

Deploying an image does not itself configure existing databases. With explicitly
enabled live Odoo provisioning, run from the appropriate orchestrator:

```sh
docker compose exec -T orchestrator python -m eisledger.ecdf_allocator_provisioning --all
docker compose exec -T orchestrator-test python -m eisledger.ecdf_allocator_provisioning --all
# Apply only when the controlled rollout is ready:
docker compose exec -T orchestrator python -m eisledger.ecdf_allocator_provisioning --all --apply
docker compose exec -T orchestrator-test python -m eisledger.ecdf_allocator_provisioning --all --apply
```

Use `--tenant tnt_...` instead of `--all` for the dedicated synthetic validation
case. Without `--apply`, the command only lists scoped registered tenant IDs and
does not contact Odoo. Application verifies the registered database, the tenant-bound
Odoo secret, and Odoo's stored `eisledger.tenant_id` / `eisledger.database` before
installing credentials. Failures are reported per tenant with a nonzero exit status;
other tenants continue. Raw RPC exception messages are suppressed to avoid echoing
credentials. Retrying completes partial setup with the same token.

## Rollout ownership and validation

Trust owns deployment and the fresh proactive replay. Deploy through
`sh scripts/deploy.sh`: it builds application, agent, vault and bootstrap images,
starts both environments and the shared services, and verifies application-image
parity including the allocator. Coordinate the existing shared Odoo addon upgrade
with its owner: upgrade `l10n_lu_ecdf_base`, `l10n_lu_ecdf`, and
`l10n_lu_ecdf_annual_accounts` together for the persisted request-key fields.
The bootstrap build alone does not replace the existing Odoo server's
addons. No second Odoo instance is needed or authorized by this wiring.

Platform tests use temporary stores and mocked Odoo/Docker, including shared-store
reservations for two environment credentials, provisioning retries, cross-tenant
binding rejection, bootstrap parameter installation, and existing-database backfill.
The Odoo owner separately validates shared-mode exporter ORM behavior on the existing
instance with a fresh synthetic tenant before Trust's end-to-end replay.
