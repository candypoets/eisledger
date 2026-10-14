# Eisledger

Eisledger is a scale-to-zero accounting-agent orchestrator for small Luxembourg companies. Each client has a durable evidence workspace, a fresh Odoo database, and distinct Odoo application credentials. Incoming mail wakes an ephemeral agent container, which performs one bounded accounting job, writes its result, queues a reply, and exits.

The current milestone provides:

- a provider-neutral mailbox boundary with mock HTTP and real IMAP/SMTP adapters;
- receiver-authenticated first-contact enrollment with a reply-thread fallback;
- real Odoo 17 database-per-tenant provisioning with no demo data;
- Luxembourg accounting modules `account`, `l10n_lu`, `l10n_lu_ecdf`,
  `l10n_lu_ecdf_annual_accounts`, and an agent-operated Odoo 17 Community payroll
  foundation `eisledger_lu_payroll`;
- an administrator-equivalent, database-specific Odoo agent user per tenant;
- Codex CLI `0.147.0` as the non-interactive accounting agent runtime;
- SQLite control-plane state and real ephemeral Docker workers;
- filesystem evidence and durable, retryable outbound mail.

Mock mail remains the default. Real mail activates only when `EISLEDGER_MAIL_MODE=imap_smtp` and every required mail setting is present. Codex can fully operate the assigned Odoo ledger and prepare filing artifacts, but it has no eCDF, LBR, MyGuichet, LuxTrust, bank, or payment credentials for external submission.

Read [the architecture and data-ownership guide](product/ARCHITECTURE.md) for the
current schema map, Vault publication format and migration procedure. The
[product documentation index](product/INDEX.md) lists the living design and
operations docs; dated reports and benchmarks live in `product/history/` and are
accurate only for their stated date.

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

### Odoo per installation

Each installation (for example the default `eisledger` and `eisledger-jeff`
projects) runs its own PostgreSQL (`odoo-db`) and Odoo server (`odoo`), enabled
with `COMPOSE_PROFILES=...,odoo`. `Dockerfile.odoo` builds one image per release:
the pinned official Odoo 17 digest, the hash-pinned Python dependencies in
`docker/odoo-python-requirements.txt`, and every addon under `odoo_addons/` at
`/opt/eisledger-addons`. Its `odoo` target serves; its `bootstrap` target adds the
tenant bootstrap entrypoint on top of the same layers. No host addons directory is
mounted, so addon code changes only with a new image.

Odoo serves only `acct_tnt_*` databases (`--db-filter`) with the database manager
disabled. Bootstrap installs `account`, `l10n_lu` and the repository modules in
`docker/odoo-bootstrap/modules.txt` into each tenant database;
`tests/test_odoo_module_contract.py` fails if the agent tooling uses a repository
model whose addon that list does not install. Carried but uninstalled addons stay
available to databases that already have them.

Per-installation settings (in the installation's ignored `.env`):
`EISLEDGER_ODOO_HOST_ENV_FILE` (PostgreSQL credentials and `ODOO_DB_HOST=odoo-db`),
`EISLEDGER_ODOO_POSTGRES_ROOT`, `EISLEDGER_ODOO_HOST_DATA` (filestore),
`EISLEDGER_ODOO_CONFIG_ROOT` (`odoo.conf` with `admin_passwd`),
`EISLEDGER_ODOO_DB_NETWORK` (also `EISLEDGER_ODOO_BOOTSTRAP_NETWORK`),
`EISLEDGER_ODOO_API_NETWORK` and `EISLEDGER_ODOO_HOSTNAME` (the alias in
`EISLEDGER_ODOO_URL`). `scripts/deploy.sh` builds the image, stops serving and
the orchestrators, applies the new modules to every provisioned tenant database
with `eisledger-odoo-upgrade`, then serves them with exactly that code.

An installation without the `odoo` profile still points at the legacy shared
`/root/odoo-docker` server, whose addons were copied there by hand.

```bash
cd /root/code/eisledger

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
- `/workspace/AGENTS.md` and two repository-owned skills copied into the image:
  `luxembourg-accounting` for domain judgment and `odoo-accounting` for ledger execution;
- the tenant-bound `eisledger-odoo` RPC command.

Before Codex starts, the same unprivileged worker validates each preserved PDF or image
against its recorded SHA-256 digest. It extracts embedded PDF text with Poppler, renders
bounded PDF pages as JPEG, and runs local English, French, German, and Luxembourgish
Tesseract OCR. A private job manifest records page counts, derived paths, limits, and
completeness warnings.
Rendered PDF pages and supported image attachments are passed to Codex as visual inputs;
the original inbox evidence is never replaced. Encrypted, malformed, oversized, or partial
extractions remain explicit review conditions rather than guessed accounting facts.

The runtime instructions live in `agent_context/AGENTS.md`. The accounting playbooks live
under `skills/` in this repository and are copied to `/opt/eisledger/skills` by
`Dockerfile.agent`; they are not installed into the shared Codex profile.

Check or renew the dedicated login at any time with:

```bash
./scripts/login_codex.sh
```

Compose defaults to `EISLEDGER_ODOO_PROVISIONER=mock` and will not create Odoo databases. Enable live provisioning only in the dedicated integration or production environment by setting it explicitly before startup:

```bash
EISLEDGER_ODOO_PROVISIONER=live docker compose up -d orchestrator
```

## Luxembourg payroll for Odoo 17 Community

Eisledger remains on Odoo 17 Community. The repository vendors the OCA 17.0
`payroll` and `payroll_account` modules at the exact commit recorded in
`odoo_addons/OCA_PAYROLL_UPSTREAM.md`; deployment does not download a moving
branch. `eisledger_lu_payroll` adds a deterministic, effective-dated 2025–2026
Luxembourg monthly engine, retained electronic tax-card versions, stable email
request keys, calculation/source fingerprints, per-employee batch isolation,
balanced payroll posting, immutable correction chains and PDFs, strict CCSS
DECSAL output, and review-only RTS/ECSP control workpapers. The separate
`eisledger_authority_evidence` add-on projects scanned government correspondence
that has already arrived by email and been placed in the tenant archive; it
stores the exact Message-ID, archive-relative path, SHA-256 and extracted facts,
never another copy or upload channel. Authority-driven company configuration
(CCSS, SECUline and ACD identifiers, accident factor and MDE class), contract
social-risk decisions, exceptional employer-risk/rate settings, and tax cards
link back to the applicable recorded
projection and matching typed facts. A tax card additionally requires the exact
ACD projection for the employee and effective period, with an archive path and
digest matching its own source fields. Its detailed supported-case and exception
matrix is in `odoo_addons/eisledger_lu_payroll/README.md`.

The bundled production scope is evidence-backed, EUR-denominated payroll for
complete calendar months with pay dates from 1 January 2025 through 31 December
2026. Within that boundary it covers the configured tax-card methods, ordinary
and non-periodic remuneration, statutory credits, Luxembourg social risks and
cumulative ceilings, minimum-wage controls, supported employment schemes,
posting, payslip archival, and declaration preparation described in the add-on
README. This is a bounded rule pack, not a claim to cover every Luxembourg fact
pattern and not authority or professional certification.

The tenant accounting agent operates the complete payroll workflow using the
company and employee records in its assigned Odoo database, retained evidence,
current official references, prior payroll, calculation tools, and reviewer
feedback. It may configure salary structures and rules, calculate every
supported employee, generate payslips and related declarations, post configured
accounting entries, and prepare reviewer workpapers. A recorded payroll knowledge
version can preserve source references and a snapshot of the rules used, but it
is optional context and never a prerequisite for calculation.

Every Luxembourg payslip requires the preserved source email Message-ID and a
stable request key, normally derived from Message-ID, employee, and period.
Calculation traces record the exact salary-rule, input, and output fingerprints.
One immutable preparation case per employee-period links matching recorded
authority correspondence and retains every autonomous attempt. Issues are kept
separately as `client_document`, `agent_action`, or `professional_review`; an
expert-review package can be built only after the first two categories are
resolved. Only an absent source classified as `client_document` becomes a
request in the next client email; agent work and professional disclosures never
do. The expert package is an immutable internal handoff for the separate review
workflow, not an attachment or reference in client correspondence. A problem for
one employee never rolls back another employee's case.
Each regular payroll run snapshots the complete roster of company contracts active
for the period. The batch wizard expands a partial selection to that roster and the
case layer rejects silent omissions or duplicates. An employee genuinely waiting on
a client document does not stop another completed employee's expert package, although
the aggregate declarations remain explicitly deferred until the roster is complete.
The minimum-wage classification defaults to `Needs classification`. A missing or
provisional but unconfirmed classification can be calculated as a draft, but it
cannot be finalized. Confirmation requires a retained evidence reference and
lowercase SHA-256 covering the relevant age, qualification, occupation,
contract, or authority evidence.

For a supported complete case, `prepare_maximally` calculates the payslip,
finalizes and posts it, archives the exact PDF with its digest, and retains the
complete immutable attempt. After every statutory case in the linked batch is
final, it prepares the eligible DECSAL and RTS control workpaper; a December case
also prepares the annual ECSP control workpaper. For the still-open reference month
it prepares a fully validated `DECSAL_REVIEW` preview that is conspicuously marked
not submission-eligible; the strict `DECSAL` replaces it only after the month closes.
Once client-document and agent
actions are empty, the agent separately builds the immutable
`ready_for_expert_review` package containing the finalized payroll, posting, PDF,
declaration artifacts, correspondence projections and disclosed review items.
Neither operation claims expert approval, filing, acceptance or payment.

Finalized payroll and its accounting move/PDF are retained; corrections use
evidence-referenced reversals and replacements rather than reset or
cancellation. A retroactive correction must reverse active later same-year
payroll newest-to-oldest, reverse the affected period, and then finalize the
evidence-linked replacements oldest-to-newest. This ordering rebuilds the signed
immutable YTD tax-credit and social-ceiling context before each later month. A
full reversal cannot itself be refunded or corrected.
When a CCSS calculation statement arrives after a locked payslip, the agent records
an append-only, versioned reconciliation linked to that exact email/archive
projection. It never edits the finalized payslip. Authority-document corrections are
resolved to the active recorded version for the payroll period, so a superseded A1,
tax card, or contribution notice cannot continue to satisfy a new case.

Unsupported period shapes and facts needed to select a statutory calculation
fail before calculation, including partial calendar months, mid-month starters
or leavers, concurrent contracts for the employee in the company, and dates
outside the effective rule pack. Other cases may be prepared as calculated
drafts but cannot be finalized until the precise exception is resolved. These
include missing or unconfirmed minimum-wage evidence, incomplete prior YTD,
unallocated notice indemnity, missing annual ordinary semi-net needed for
non-periodic withholding, a CCSS catch-up still pending the agent's recorded
reconciliation decision/work note, and foreign contribution/accounting
treatment. Cross-border workdays, CNS payer
transitions, A1/foreign rates, CBA or apprentice tables, and employee-specific
benefit valuations remain explicit autonomous-work gaps rather than guessed
results. The client is asked by email only for an unavailable source fact or
document; when it arrives, the agent archives it, records the immutable authority
projection, and resumes without waiting for the professional. A problem blocks
only the affected employee or output.

Fresh tenants install the current module data through the managed bootstrap.
For an existing assigned tenant database, the orchestrator's controlled
`ensure` path first installs newly added modules and then explicitly updates
`eisledger_company_seed`, `l10n_lu_ecdf_base`, `l10n_lu_ecdf`,
`l10n_lu_ecdf_annual_accounts`, `eisledger_authority_evidence`, `eisledger_lu_payroll`, and
`eisledger_agent_access`. Tenant agents do not receive Docker or database
credentials and must not bypass that upgrade path. Existing contracts remain
unconfirmed when the evidence flag is introduced; retain the evidence and
confirm the classification before finalizing later payroll. Previously finalized
snapshots remain immutable. Live provisioning remains an explicit
integration/production mode, and an existing client database is never used as a
database template.

Human review occurs after the payroll package is prepared as far as the agent can
take it, all requested client evidence is applied, and remaining agent actions
are resolved. It occurs before external filing, authority submission, or salary
payment. The agent has no bank,
salary-payment, MyGuichet, CCSS, ACD, LuxTrust, filing, or signature authority.
It also cannot mark an export professionally reviewed; that state belongs to the
separate expert workflow.
The module intentionally fails closed outside verified effective dates and for
cases needing an authority decision or an unimplemented daily/cross-border/CNS
calculation. These are precise work items, not issues silently handed to the
professional and not a pre-certification gate on supported calculation. DECSAL
bytes for an eligible closed reference month can be prepared in Odoo; RTS and ECSP
outputs are internal review artifacts and cannot be submitted as authority XML.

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
EISLEDGER_MAIL_AUTHENTICATION_MODE=authentication_results
EISLEDGER_MAIL_TRUSTED_AUTHSERV_IDS=mx-auth.example.com
EISLEDGER_MAIL_AUTH_RESULTS_RECEIVER_GUARANTEE=receiver_strips_forged
EISLEDGER_VERIFICATION_EXPIRY_HOURS=24
EISLEDGER_VERIFICATION_RESEND_COOLDOWN_SECONDS=3600
EISLEDGER_VERIFICATION_MAX_RESENDS=2
```

`EISLEDGER_MAIL_MODE` accepts `mock` (the safe default) or `imap_smtp`. Both TLS mode variables accept `implicit`, `starttls`, or `plain`. Real mode refuses to start unless every connection value is present, authentication mode is `authentication_results`, at least one trusted receiver `authserv-id` is configured, and the operator sets the exact `receiver_strips_forged` guarantee. Set that guarantee only when the receiving service contractually removes incoming `Authentication-Results` fields claiming its identifiers before inserting its own result. `GET /health` reports the mode, whether authentication is required and configured, the count of trusted identifiers, polling state, and sanitized errors; it returns neither identifiers nor credentials.

On each poll Eisledger fetches unseen messages without setting `\\Seen`. The IMAP adapter deterministically selects exactly one RFC 8601 `Authentication-Results` field belonging to the configured receiver boundary; zero or multiple matching fields fail closed. The service receives that structured verdict separately from raw MIME and never interprets arbitrary raw headers as trust. ARC is recorded nowhere and grants no authority.

The adapter also parses the MIME `Message-ID`, `From`, `Subject`, plain-text body, and ordinary attachments and preserves the exact inbound bytes. Each attachment is limited to 25 MiB and stored under a safe generated path. Known routing identities are marked `\\Seen` only after either their authenticated message and job or their rejection evidence is durable. A retry with the same Message-ID resolves to that existing logical message. Malformed, oversized, or authentication-rejected mail is preserved in `control/mail-quarantine` before acknowledgement.

An unknown address is verified immediately when that first message carries a passing receiver-trusted verdict. The accepted verdict must contain either aligned DKIM or an exact SPF fallback: `spf=pass`, an envelope sender exactly equal to the normalized visible `From` address, and an aligned envelope domain. A hard DMARC failure never falls back to SPF. Eisledger then creates the tenant, workspace, isolated Odoo database and sender profile and processes that same first message; it does not send a redundant confirmation challenge.

This is not a provider or domain whitelist. Trust is limited to the configured receiver's own `authserv-id`, under the explicit guarantee that the receiver removes forged headers claiming that identifier. The receiver's verdict is evaluated anew on every message, and the exact normalized routing address plus the enrolled DKIM/SPF profile must continue to match.

When the first message lacks acceptable receiver evidence, Eisledger preserves it under `control/mail-onboarding` and sends the reply-thread challenge. The address is then verified only by a same-address reply whose validated `In-Reply-To` or `References` names the unpredictable Message-ID of the current Eisledger response and whose receiver authentication passes the same aligned-DKIM or exact-SPF rule. The reply body may contain anything. That verification reply remains control-plane evidence and releases only the preserved first business message; it is not an accounting job.

Missing, failed, malformed, ambiguous, misaligned, or mismatched evidence is preserved and recorded but cannot create a job, touch Odoo, or launch an agent. Hard DMARC failures send no automatic response, preventing backscatter; missing or merely insufficient evidence may use the bounded reply challenge. A changed trusted receiver or enrolled DKIM/SPF identity suspends the profile in `review_required`; an operator must explicitly approve that exact authenticated quarantined candidate, and the client must then resend the business message. The quarantined candidate is never released automatically.

Aligned DKIM normally authenticates domain use rather than the mailbox local-part. The SPF fallback is deliberately narrower: it requires the receiver-authenticated envelope sender to equal the complete visible address. This still does not protect against compromise of that real mailbox or its sending provider. The receiver trust-boundary and forged-header requirements follow [RFC 8601](https://www.rfc-editor.org/rfc/rfc8601.html); DKIM identity semantics follow [RFC 6376](https://www.rfc-editor.org/rfc/rfc6376.html), and ARC is not treated as authority because [RFC 8617](https://www.rfc-editor.org/rfc/rfc8617.html) is not a trust framework.

Challenges expire after 24 hours by default. Once the configured cooldown has elapsed, additional pre-verification mail may resend the same preserved response bytes, or rotate an expired challenge to a fresh response, up to the configured resend limit. All such inbound mail is preserved even when it cannot verify or trigger another response.

Development uses the current SQLite schema directly; there are no automatic schema migrations or historical data backfills. Start with a fresh development data root when the schema changes. Existing tenant databases and evidence are never reset automatically.

Agent replies are first written as raw `.eml` evidence and recorded with `pending` delivery state. SMTP sends those exact bytes. A failed delivery returns to `pending`; retries reuse the same stored message and Message-ID, and startup recovers any interrupted `sending` record. SMTP cannot prove whether a connection loss happened just before or after remote acceptance, so a rare physical duplicate remains possible after an ambiguous failure, but it carries the same stable Message-ID and is never a second logical reply.

## Read-only client vault

The first vault backend is deliberately view-only. One shared, unprivileged `vault` service handles every client; a new client adds only SQLite rows, workspace files, and a small reference index, never another process, route, vhost, or container. It cannot upload, approve, sign, pay, or submit anything. Clients send every accounting request and action by email.

Set the public HTTPS origin to enable projection refreshes and the initial vault-link footer after a verified client's first completed job:

```dotenv
EISLEDGER_VAULT_BASE_URL=https://vault.eisledger.example
EISLEDGER_VAULT_HOST=vault.eisledger.example
EISLEDGER_VAULT_MAGIC_LINK_MINUTES=60
EISLEDGER_VAULT_SESSION_HOURS=8
EISLEDGER_VAULT_GRANT_MINUTES=5
EISLEDGER_VAULT_RESEND_COOLDOWN_SECONDS=60
EISLEDGER_VAULT_READER_GID=10002
```

Deploying this backend requires building and restarting the two long-running services once for the new code and mounts: `docker compose up -d --build orchestrator vault`. Projection refreshes, new clients, link issuance, and ordinary vault use require no restart and never keep or restart an AI job container.

After each successful agent run, the orchestrator creates an immutable publication
of the client-safe JSON views and accounting CSV in the dedicated `vault-public`
volume, then atomically switches its manifest. The gateway mounts that volume and
the tenant evidence root read-only. Original evidence files remain in the workspace
and are served only through digest-checked references; frozen filing packages have
separate retained download copies. Startup migrates older publication layouts
without querying Odoo. See [architecture](product/ARCHITECTURE.md) for retention and
migration details.

The gateway does not receive the control database, Docker socket, Odoo or mail
credentials, Codex state, or authority credentials. A private Unix socket handles
authentication, owner listing and removal of historical contributor grants (new
contributor intake is disabled), and owner filing-handoff operations; it is not a
general-purpose database or ledger interface.


Magic-link tokens and session secrets are stored only as SHA-256 hashes. The first agent reply carries the initial vault link in a standard footer, avoiding a separate notification email; the agent-authored result does not contain or control the token. The exact outbound `.eml` is durable and contains the raw link for stable SMTP retry. Redeeming a link exchanges it for a short-lived Secure, HttpOnly, SameSite cookie and removes the token from the URL. Used, expired, superseded, and revoked links offer a **Send a fresh link** button. A recognizable stale link queues a replacement email only for its stored, still-verified routing identity; an unknown token returns the same generic confirmation without sending mail or revealing whether an address exists.

The backend exposes a vault index, sanitized company information, posted-entry grand livre, opaque account drill-down handles, a CSV grand-livre download, and a payroll view. The payroll projection reads the tenant's finalized payslips read-only and sums the engine's immutable stored results with the engine's own correction sign convention (a reversal negates its original; a replacement then carries the period); it shows the year's roster, monthly rows for the current year and quarterly rows for past years, year totals, and prepared-declaration coverage, and it never asserts payment, pay days, or authority filing. Mock Odoo produces an honest empty ledger and payroll view. The orchestrator publishes the ledger export with the other immutable Vault views after a successful agent run. Accounting evidence uses `archive/<category>/<fiscal-year>` and generated accounting outputs use `reports/<category>/<fiscal-year>`; `undated` replaces the year when it is genuinely unknown. The path is the authoritative vault year facet, so no year is inferred from a filename or document contents. `needs_review` evidence is visible through a read-only view but creates no vault action or workflow. The vault does not require the agent to copy, publish, or maintain a second document tree. TVA, year-end, correspondence, needs-review, and ordinary document availability comes only from real indexed files; no document or status is synthesized.

The supported formats are PDF, JPEG, PNG, CSV, JSON, XML, XLSX, ODS, DOCX, TXT, Markdown, ZIP, and CCSS `.dta` transfer files (served as opaque download attachments), limited to 25 MiB per indexed document, 500 documents, and 100 MiB per refresh. JPEG and PNG files must carry their expected binary signatures; renaming arbitrary content to an image extension does not publish it. Downloads are served as attachments and rechecked against the indexed digest from an already-open, no-symlink file descriptor. The code and filesystem permissions exclude `inbox`, `outbox`, raw `company` files, Odoo internals, status/exception internals, the obsolete `reports/vault` tree, hidden files, unsupported formats, oversized files, and arbitrary paths. Company data is exposed only through an allowlisted sanitized JSON view; tenant IDs and routing email remain private. The browser never supplies or receives a tenant ID or workspace path. Reverse-proxy access logs must redact `/v/*`, TLS is mandatory outside local tests, and public ingress should enforce request-size limits and rate limits for link inspection and resend.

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

## Public company research

Tenant agents can search STATEC published accounts by company name or RCS using
`eisledger-company`. The shared read-only API provides company profiles, filing
history and source evidence. See [company research setup and API documentation](product/COMPANY_RESEARCH.md)
for imports, quarterly updates, endpoints and deployment.

## Test

```bash
uv sync --extra dev
uv run pytest
```

## Control-plane warning

The orchestrator mounts the Docker socket and is therefore a privileged component. It binds only to `127.0.0.1` and must not be exposed directly to the internet. Before public ingress, move bootstrap/container operations behind a narrow privileged worker API and add authenticated ingress, rate limiting, quotas, backups, and lifecycle controls.

## Stripe sandbox configuration

Stripe is disabled by default. `Settings.from_env()` accepts `EISLEDGER_STRIPE_MODE=sandbox`
only when `EISLEDGER_SIMULATION_MODE=1`. `src/eisledger/stripe_sandbox.py` defines the
actual server-side configuration variables and the `eisledger-stripe-sandbox-check`
command. The check makes three read-only requests: account identity, the single
approved price (Ledger support, EUR 99/year excl. VAT, annual, tax-exclusive) and the
Customer Portal configuration. It rejects live keys/resources, wrong account IDs,
changed prices/tax behaviour, non-annual billing and changed Portal cancellation
settings. One-time human review prices are not yet approved and are not in the catalog.

### Subscription checkout and webhook

`src/eisledger/stripe_billing.py` (control plane only) implements Settings › Billing
(`/vault/app/billing`). The owner's "Continue to Stripe to subscribe" creates one
Stripe Checkout session (`mode=subscription`); a second click reuses the open session.
"Manage billing on Stripe" opens the Customer Portal. Ledger takes no card details.

Stripe calls `POST /vault/stripe/webhook` on the vault gateway, which holds no secrets
and forwards the raw body and `Stripe-Signature` over the control socket. The control
plane verifies the signature (`EISLEDGER_STRIPE_WEBHOOK_SECRET_FILE`), accepts only
sandbox events for sessions it created, re-reads the subscription from the Stripe API
and records it with `record_subscription`; queued jobs then resume. Return URLs are
display-only. Handled events: `checkout.session.completed`, `checkout.session.expired`,
`customer.subscription.created|updated|deleted`, `invoice.paid`, `invoice.payment_failed`.
`past_due` neither extends nor revokes the paid period; `canceled`/`unpaid` end it.

The API key needs write access to Checkout Sessions and Customer Portal sessions and
read access to Checkout Sessions and Subscriptions. The test vault is bound to
`127.0.0.1:18084`, so for sandbox testing forward events with the Stripe CLI:
`stripe listen --forward-to http://127.0.0.1:18084/vault/stripe/webhook` and store its
`whsec_...` secret (mode 0400) as the webhook secret file. Usage enforcement stays off
until `EISLEDGER_SUBSCRIPTION_ENFORCEMENT=1`.

Free beta: `compose.stripe-beta.yaml` also enables the sandbox on the production
orchestrator with `EISLEDGER_STRIPE_SANDBOX_REAL_TENANTS=1`. Test-card payments then
grant real tenants a free subscription; no money is taken. Register a sandbox webhook
endpoint in the Dashboard at `https://<vault host>/vault/stripe/webhook` for the seven
events above and store its signing secret (mode 0400) as
`EISLEDGER_STRIPE_ENDPOINT_SECRET_FILE`. Production and test may share one sandbox:
each orchestrator acts only on Checkout sessions it created.

On befree, the operator configuration is `/srv/eisledger-test/control/stripe/sandbox.env`
(mode 0600). The sandbox credential is `/srv/eisledger-test/secrets/stripe/api-key`
(mode 0400, private parent directory). The configuration contains IDs and the secret
file path, never the key value. The key must be granted the Checkout and Portal
permissions listed above before subscribing works.
Never mount this secret in a tenant workspace, vault frontend, or agent container.

A connection check without deploying or starting services:

```sh
set -a
. /srv/eisledger-test/control/stripe/sandbox.env
set +a
EISLEDGER_SIMULATION_MODE=1 EISLEDGER_MAIL_MODE=mock \
  EISLEDGER_MAIL_AUTHENTICATION_MODE=synthetic \
  python -m eisledger.stripe_sandbox
```

`compose.stripe-sandbox.yaml` is an opt-in override that passes this configuration
and a Docker secret only to `orchestrator-test`. Production stays disabled. Validate
it with `docker compose -f compose.yaml -f compose.stripe-sandbox.yaml config --quiet`
after loading the operator configuration. Activating changed application code must
follow the paired deployment rule in AGENTS.md; do not rebuild or deploy only test.
Once the paired deployment is authorized and other working-tree changes reviewed,
use `COMPOSE_FILE=compose.yaml:compose.stripe-sandbox.yaml sh scripts/deploy.sh` with
the operator configuration loaded. Then run `eisledger-stripe-sandbox-check` inside
`orchestrator-test`. Live payments stay disabled: only `sandbox` mode exists.
