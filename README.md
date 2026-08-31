# Eisledger

Eisledger is a scale-to-zero accounting-agent orchestrator for small Luxembourg companies. Each client has a durable evidence workspace and a separate Odoo database. Incoming mail wakes an ephemeral agent container, which performs one bounded accounting job, writes its result, queues a reply, and exits.

This first milestone uses:

- a mocked HTTP mailbox;
- a deterministic onboarding agent inside the real agent image;
- mock Odoo provisioning;
- SQLite control-plane state;
- real ephemeral Docker container execution.

It cannot submit to eCDF, LBR, MyGuichet, a bank, or the live Odoo ledger.

## Architecture

```text
mock email / landing form
          ↓
orchestrator API + SQLite
          ↓ one lease per tenant
ephemeral eisledger-agent container
          ↓
persistent tenant workspace + mock outbox
```

Odoo and the model-powered agent are adapters. The mock Odoo provisioner makes it impossible for this milestone to touch a live ledger accidentally.

## Start on befree

```bash
cd /root/code/eisledger
docker compose build orchestrator agent-image
docker compose up -d orchestrator
curl http://127.0.0.1:18081/health
```

Runtime data is written under `/srv/eisledger` by default. Override it with `EISLEDGER_HOST_DATA_ROOT` before starting Compose.

## Simulate a landing-page enquiry

```bash
curl -sS -X POST http://127.0.0.1:18081/v1/clients \
  -H 'content-type: application/json' \
  -d '{
    "email": "client@example.com",
    "legal_name": "Example SARL",
    "subject": "Accounting service enquiry",
    "message": "I would like Eisledger to review my bookkeeping."
  }'
```

The response includes `tenant.id` and `job.id`. Poll the job, then inspect the mock outbox:

```bash
curl http://127.0.0.1:18081/v1/jobs/JOB_ID
curl http://127.0.0.1:18081/v1/clients/TENANT_ID/outbox
```

## Simulate inbound email

```bash
curl -sS -X POST http://127.0.0.1:18081/v1/mock-mail/inbound \
  -H 'content-type: application/json' \
  -d '{
    "message_id": "<mock-0001@example.com>",
    "from": "client@example.com",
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

## Security boundary

The orchestrator mounts the Docker socket because it creates short-lived agent containers. Consequently it is a privileged control-plane component and must not be exposed directly to the internet. The agent image itself:

- runs as UID/GID 10001;
- receives only one tenant workspace and one job directory;
- has a read-only root filesystem;
- drops all Linux capabilities;
- has no Docker socket or PostgreSQL credentials;
- runs with networking disabled in the mock milestone;
- has memory, CPU, process, and execution-time limits.

## Path to live Odoo

Live provisioning remains deliberately unimplemented. The next adapter will initialize a new database against the existing Odoo 17/PostgreSQL 15 deployment using a one-shot bootstrap operation with no demo data and modules `account`, `l10n_lu`, and `l10n_lu_ecdf`. It must never clone an existing client database.

Before enabling it:

1. create a dedicated Odoo initialization image pinned by digest;
2. add a dedicated network between the orchestrator bootstrap worker and Odoo/PostgreSQL;
3. give the agent only Odoo application credentials for its own database;
4. run isolation tests against a disposable database;
5. require an explicit `live` feature flag.
