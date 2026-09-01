# Eisledger

Eisledger is a scale-to-zero accounting-agent orchestrator for small Luxembourg companies. Each client has a durable evidence workspace, a fresh Odoo database, and distinct Odoo application credentials. Incoming mail wakes an ephemeral agent container, which performs one bounded accounting job, writes its result, queues a reply, and exits.

The current milestone provides:

- a provider-neutral mailbox boundary with mock HTTP and real IMAP/SMTP adapters;
- an email-only verification gate that stages unknown senders before provisioning;
- real Odoo 17 database-per-tenant provisioning with no demo data;
- Luxembourg accounting modules `account`, `l10n_lu`, and `l10n_lu_ecdf`;
- an administrator-equivalent, database-specific Odoo agent user per tenant;
- Codex CLI `0.147.0` as the non-interactive accounting agent runtime;
- SQLite control-plane state and real ephemeral Docker workers;
- filesystem evidence and durable, retryable outbound mail.

Mock mail remains the default. Real mail activates only when `EISLEDGER_MAIL_MODE=imap_smtp` and every required mail setting is present. Codex can fully operate the assigned Odoo ledger and prepare filing artifacts, but it has no eCDF, LBR, MyGuichet, LuxTrust, bank, or payment credentials for external submission.

## Isolation boundary

```text
email via IMAP / mock HTTP email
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
- IMAP/SMTP credentials exist only in the orchestrator environment. They are not written to tenant workspaces, jobs, agent containers, audit details, health responses, or mail artifacts.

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

Compose defaults to `EISLEDGER_ODOO_PROVISIONER=mock` and will not create Odoo databases. Enable live provisioning only in the dedicated integration or production environment by setting it explicitly before startup:

```bash
EISLEDGER_ODOO_PROVISIONER=live docker compose up -d orchestrator
```

## Real email configuration

Put the following in the operator-managed Compose environment (protect any file containing the password with mode `0600`), then start the existing orchestrator. `implicit` and `starttls` validate server certificates using the system trust store; `plain` is available only for explicitly configured trusted test networks.

```dotenv
EISLEDGER_MAIL_MODE=imap_smtp
EISLEDGER_IMAP_HOST=imap.example.com
EISLEDGER_IMAP_PORT=993
EISLEDGER_IMAP_TLS_MODE=implicit
EISLEDGER_SMTP_HOST=smtp.example.com
EISLEDGER_SMTP_PORT=587
EISLEDGER_SMTP_TLS_MODE=starttls
EISLEDGER_MAIL_USERNAME=books@example.com
EISLEDGER_MAIL_PASSWORD=replace-with-operator-secret
EISLEDGER_IMAP_MAILBOX=INBOX
EISLEDGER_MAIL_SENDER=books@example.com
EISLEDGER_MAIL_POLL_INTERVAL_SECONDS=30
EISLEDGER_VERIFICATION_EXPIRY_HOURS=24
EISLEDGER_VERIFICATION_RESEND_COOLDOWN_SECONDS=3600
EISLEDGER_VERIFICATION_MAX_RESENDS=2
```

`EISLEDGER_MAIL_MODE` accepts `mock` (the safe default) or `imap_smtp`. Both TLS mode variables accept `implicit`, `starttls`, or `plain`. Real mode refuses to start if a host, port, TLS mode, username, password, mailbox, or sender is missing or invalid. `GET /health` reports the selected mode, whether the polling loop is running, its last successful poll, and a sanitized error category; it never returns connection settings or credentials.

On each poll Eisledger fetches unseen messages without setting `\\Seen`, parses the MIME `Message-ID`, `From`, `Subject`, plain-text body, and ordinary attachments, and preserves the exact inbound bytes. Each attachment is limited to 25 MiB and stored under a safe generated path. Known routing identities are marked `\\Seen` only after their message and job are committed. A retry with the same Message-ID resolves to that existing job. Malformed or oversized mail is preserved in `control/mail-quarantine` before acknowledgement.

An unknown address never creates a tenant, workspace, Odoo database, job, or agent execution. Its first message is preserved under `control/mail-onboarding`, and the staged inbound row, pending challenge, and exact outbound response are committed together before IMAP acknowledgement. That response simply asks the customer to reply; it contains no code or command. A later message verifies the address only when it comes from the same normalized address and its validated `In-Reply-To` or `References` header names the unpredictable Message-ID of the current Eisledger response. The reply body may contain anything. Subjects and unthreaded second messages are never verification signals.

A valid, unexpired reply provisions one tenant through the guarded provisioning path and releases only the exact preserved first business message into accounting. The verification reply remains control-plane evidence and is not an accounting job; later messages from the verified route follow the normal accounting path. Challenges expire after 24 hours by default. Once the configured cooldown has elapsed, additional pre-verification mail may resend the same preserved response bytes, or rotate an expired challenge to a fresh response, up to the configured resend limit. All such inbound mail is preserved even when it cannot verify or trigger another response.

SQLite upgrades keep the obsolete code-challenge columns for additive compatibility, but tag every pre-existing challenge row as `legacy_code`. Pending or interrupted legacy challenge mail is made terminal as `superseded` and cannot be replayed; a legacy row cannot verify any message. After cooldown, the next message from that address can consume one bounded resend to create a fresh reply-thread challenge. The old outbound Message-ID remains non-authoritative, and already verified routing identities are not changed.

Agent replies are first written as raw `.eml` evidence and recorded with `pending` delivery state. SMTP sends those exact bytes. A failed delivery returns to `pending`; retries reuse the same stored message and Message-ID, and startup recovers any interrupted `sending` record. SMTP cannot prove whether a connection loss happened just before or after remote acceptance, so a rare physical duplicate remains possible after an ambiguous failure, but it carries the same stable Message-ID and is never a second logical reply.

Outbox rows created before real delivery support are retained as historical evidence and migrated directly to terminal `sent` state; enabling SMTP does not replay them.

## Read-only client vault

The first vault backend is deliberately view-only. One shared, unprivileged `vault` service handles every client; a new client adds only SQLite rows and sanitized projection files, never another process, route, vhost, or container. It cannot upload, approve, sign, pay, or submit anything. Clients send every accounting request and action by email.

Set the public HTTPS origin to enable projection refreshes and initial link email after a verified client's first completed job:

```dotenv
EISLEDGER_VAULT_BASE_URL=https://vault.example.com
EISLEDGER_VAULT_HOST=vault.example.com
EISLEDGER_VAULT_MAGIC_LINK_MINUTES=60
EISLEDGER_VAULT_SESSION_HOURS=8
EISLEDGER_VAULT_GRANT_MINUTES=5
EISLEDGER_VAULT_RESEND_COOLDOWN_SECONDS=60
```

Deploying this backend requires building and restarting the two long-running services once for the new code and mounts: `docker compose up -d --build orchestrator vault`. Projection refreshes, new clients, link issuance, and ordinary vault use require no restart and never keep or restart an AI job container.

The orchestrator builds immutable, sanitized projections in the dedicated `vault-public` volume and writes a small atomic current-version pointer. The gateway mounts that volume read-only. It does not mount tenant workspaces, the control database, Docker socket, Odoo or mail credentials, Codex state, or authority credentials. A narrow Unix socket on a private mounted volume allows only token inspection/exchange, session validation/logout, and bounded resend requests; do not expose it over TCP.

Magic-link tokens and session secrets are stored only as SHA-256 hashes. The exact outbound `.eml` is durable and contains the raw link for stable SMTP retry. Redeeming a link exchanges it for a short-lived Secure, HttpOnly, SameSite cookie and removes the token from the URL. Used, expired, superseded, and revoked links offer a **Send a fresh link** button. A recognizable stale link queues a new link only for its stored, still-verified routing identity; an unknown token returns the same generic confirmation without sending mail or revealing whether an address exists.

The backend publishes a vault index, a posted-entry grand livre, opaque account drill-down handles, and a CSV grand-livre download. Mock Odoo produces an honest empty ledger. Agent-generated client documents are published only through the explicit `reports/vault` boundary: `tva/` for TVA artifacts, `year-end/` for annual and closing artifacts, and `other/` for other client-facing reports. Every supported regular file present there is copied into the immutable projection with an opaque handle, size, media type, and SHA-256 digest. TVA and year-end become `available` only when at least one real projected document exists in the corresponding category; no document or status is synthesized.

The supported formats are PDF, CSV, JSON, XML, XLSX, ODS, DOCX, TXT, Markdown, and ZIP, limited to 25 MiB per file, 500 files, and 100 MiB per projection. Downloads are always served as attachments and rechecked against the projected digest. Symlinks, hidden files, unsupported formats, oversized files, raw mail, source attachments, internal status reports, and arbitrary workspace paths are never exposed. Reverse-proxy access logs must redact `/v/*`, TLS is mandatory outside local tests, and public ingress should enforce request-size limits and rate limits for link inspection and resend.

There is no customer login flow. Operator-created tenants and existing routing addresses continue through the normal mail path without a challenge.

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
