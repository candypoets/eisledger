# Eisledger

Eisledger is a scale-to-zero accounting-agent orchestrator for small Luxembourg companies. Each client has a durable evidence workspace, a fresh Odoo database, and distinct Odoo application credentials. Incoming mail wakes an ephemeral agent container, which performs one bounded accounting job, writes its result, queues a reply, and exits.

The current milestone provides:

- a mocked HTTP mailbox;
- real Odoo 17 database-per-tenant provisioning with no demo data;
- Luxembourg accounting modules `account`, `l10n_lu`, and `l10n_lu_ecdf`;
- an administrator-equivalent, database-specific Odoo agent user per tenant;
- Codex CLI `0.147.0` as the non-interactive accounting agent runtime;
- SQLite control-plane state and real ephemeral Docker workers;
- filesystem evidence and mocked outbound mail.

The mailbox transport is still mocked. Codex can fully operate the assigned Odoo ledger and prepare filing artifacts, but it has no eCDF, LBR, MyGuichet, LuxTrust, bank, or payment credentials for external submission.

## Isolation boundary

```text
landing form / mock email
          |
orchestrator + SQLite + Docker socket
          |
          +-- one-shot bootstrap -- PostgreSQL (temporary DB credentials)
          |
ephemeral Codex agent -- internal network -- Odoo 17
     |                       |
     |                       +-- one fresh database/client
     +-- agent egress network -- Codex service
```

- PostgreSQL credentials are mounted only into the short-lived bootstrap container.
- An agent receives one workspace and one `odoo.json` secret, both bound to its opaque tenant ID.
- Agent containers have no Docker socket and no PostgreSQL route or credentials.
- Each service user has one allowed company and administrator-equivalent access inside only that database. A distinct user preserves Odoo audit attribution.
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

# Create the internal Odoo network, agent egress network, and Codex profile directory.
./scripts/setup_odoo_boundary.sh

docker compose build orchestrator agent-image odoo-bootstrap-image

# One-time interactive login for the dedicated Eisledger Codex profile.
./scripts/login_codex.sh

docker compose up -d orchestrator
curl http://127.0.0.1:18081/health
```

Runtime data lives under `/srv/eisledger` by default. A tenant's Odoo service secret is owned by worker UID/GID 10001 with mode `0400` and bind-mounted one at a time. The separate bootstrap secret is never mounted into an agent. The dedicated Codex profile lives at `/srv/eisledger/codex`; its cached authentication is reused and refreshed across ephemeral jobs. Root's normal Codex profile is not mounted.

## Codex worker lifecycle

For each email job, the orchestrator creates a container with only the assigned workspace, job directory, tenant Odoo secret, and the dedicated Codex profile. The worker joins the internal Odoo network and a separate egress network, verifies its company context, and runs `codex exec` with:

- ephemeral session storage;
- the outer Docker container as the command sandbox;
- JSONL execution events saved with the job;
- a required JSON Schema for the client reply and accounting audit summary;
- `/workspace/AGENTS.md` and the bundled Luxembourg accounting skill;
- the tenant-bound `eisledger-odoo` RPC command.

Check or renew the dedicated login at any time with:

```bash
./scripts/login_codex.sh
```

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
