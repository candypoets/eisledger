# Eisledger

Eisledger is a scale-to-zero accounting-agent orchestrator for small Luxembourg companies. Each client has a durable evidence workspace, a fresh Odoo database, and distinct Odoo application credentials. Incoming mail wakes an ephemeral agent container, which performs one bounded accounting job, writes its result, queues a reply, and exits.

The current milestone provides:

- a mocked HTTP mailbox;
- real Odoo 17 database-per-tenant provisioning with no demo data;
- Luxembourg accounting modules `account`, `l10n_lu`, and `l10n_lu_ecdf`;
- a restricted, database-specific Odoo agent user per tenant;
- SQLite control-plane state and real ephemeral Docker workers;
- filesystem evidence and mocked outbound mail.

The worker is still deterministic. A model-powered runtime and real mailbox transport come later. Eisledger cannot submit to eCDF, LBR, MyGuichet, a bank, or the live Odoo ledger.

## Isolation boundary

```text
landing form / mock email
          |
orchestrator + SQLite + Docker socket
          |
          +-- one-shot bootstrap -- PostgreSQL (temporary DB credentials)
          |
ephemeral agent -- internal HTTP-only network -- Odoo 17
     |                                      |
one workspace + one read-only secret        +-- one fresh database/client
```

- PostgreSQL credentials are mounted only into the short-lived bootstrap container.
- An agent receives one workspace and one `odoo.json` secret, both bound to its opaque tenant ID.
- Agent containers have no Docker socket and no PostgreSQL route or credentials.
- Each service user has one allowed company and read-only accounting access in this milestone.
- The Odoo client in the worker validates that the secret tenant and database match the job.
- Database names are accepted only in the `acct_tnt_<20 hex characters>` namespace.
- Provisioning refuses to create over an existing database. A failed, known provisioning attempt can resume using its already-bound secret.
- No database is cloned or used as a template.

## Deploy on befree

The bootstrap image is pinned to the same official Odoo 17 image digest used by the existing deployment.

```bash
cd /root/code/eisledger

# Make the generic bootstrap addons visible to the long-running Odoo app.
rsync -a odoo_addons/ /root/odoo-docker/odoo-addons/

# Create the internal HTTP-only worker network and attach only Odoo to it.
./scripts/setup_odoo_boundary.sh

docker compose build orchestrator agent-image odoo-bootstrap-image
docker compose up -d orchestrator
curl http://127.0.0.1:18081/health
```

Runtime data lives under `/srv/eisledger` by default. A tenant's restricted service secret is owned by worker UID/GID 10001 with mode `0400` and bind-mounted one at a time. The separate bootstrap secret contains the administrative bootstrap credential, is owned by the Odoo image UID with mode `0400`, and is never mounted into an agent.

Set `EISLEDGER_ODOO_PROVISIONER=mock` before Compose startup to run without creating Odoo databases.

## Create a synthetic client

```bash
curl -sS -X POST http://127.0.0.1:18081/v1/clients \
  -H 'content-type: application/json' \
  -d '{
    "email": "client@example.invalid",
    "legal_name": "Example SARL",
    "subject": "Accounting service enquiry",
    "message": "I would like Eisledger to review my bookkeeping."
  }'
```

Provisioning creates the database synchronously; the accounting job then runs in the background. The response contains `tenant.id` and `job.id`:

```bash
curl http://127.0.0.1:18081/v1/jobs/JOB_ID
curl http://127.0.0.1:18081/v1/clients/TENANT_ID/outbox
```

The completed job's `summary.odoo_context` proves that the worker authenticated to its assigned database and could see exactly one company.

## Verify two-tenant isolation

Take the protected database list before provisioning synthetic tenants, then run:

```bash
uv run python scripts/verify_odoo_isolation.py \
  /srv/eisledger/secrets/tenants/TENANT_A/odoo.json \
  /srv/eisledger/secrets/tenants/TENANT_B/odoo.json \
  --url http://127.0.0.1:8069 \
  --protected-db-file /path/to/protected-databases
```

The verifier proves both own-tenant connections work, both cross-tenant logins fail, and neither tenant credential authenticates to any protected pre-existing database. It emits only the protected set's count and SHA-256 hash, not its names.

## Simulate inbound email

```bash
curl -sS -X POST http://127.0.0.1:18081/v1/mock-mail/inbound \
  -H 'content-type: application/json' \
  -d '{
    "message_id": "<mock-0001@example.invalid>",
    "from": "client@example.invalid",
    "subject": "Q2 supplier invoices",
    "text": "Please review the attached documents.",
    "attachments": []
  }'
```

Sending the same `message_id` again returns the original job and does not create a second reply.

## Test

```bash
uv sync --extra dev
uv run pytest
```

## Control-plane warning

The orchestrator mounts the Docker socket and is therefore a privileged component. It binds only to `127.0.0.1` and must not be exposed directly to the internet. Before public ingress, move bootstrap/container operations behind a narrow privileged worker API and add authenticated ingress, rate limiting, quotas, backups, and lifecycle controls.
