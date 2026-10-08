# HTTP behaviour-test environment on befree

Production and test are services in the same compose.yaml. Test services extend
the production definitions and inherit the identical image/build, worker image,
Odoo connection and runtime settings. Only configuration differs; no application
fork or test-specific accounting engine exists.

| Resource | Production | Test |
| --- | --- | --- |
| Orchestrator | 127.0.0.1:18081 | 127.0.0.1:18083 |
| Mail | IMAP/SMTP | HTTP mock intake and stored outbox |
| Data | /srv/eisledger | /srv/eisledger-test |
| Vault | Public live domain | 127.0.0.1:18084 |
| Vault volumes/socket | Production volumes | Separate test volumes |
| Agent profile | /srv/eisledger/codex | /srv/eisledger-test/codex |

Test has no mailbox credentials or Traefik routing. Its Odoo provisioning mode
is independent from execution mode: `EISLEDGER_SIMULATION_MODE=1` explicitly marks
this dedicated test deployment as simulation, while production defaults to 0.
The orchestrator freezes this mode in tenant metadata on creation; legacy tenants
with no mode initialize once from operator configuration. Subsequent configuration,
mail or profile changes cannot switch an initialized tenant's mode. Jobs receive
the boolean as `tenant.simulation_mode`. Legacy profile booleans and
`{"enabled": true}` objects are retained only as source annotations. Conflicting
fictional evidence cannot establish real filing readiness.

The test Odoo provisioning mode
inherits production (live on befree), creating fresh opaque tenant databases on
the shared Odoo server. Test tenants are tracked solely in the test control DB;
do not target an existing company database or clone it. Real Codex runs consume
the authenticated account's usage. Test identity and scenario evidence are
selected explicitly; the evidence library is not mounted into agent containers.

## Deployment and parity

From /root/code/eisledger, use `sh scripts/deploy.sh`. This builds each image once,
updates both environments, waits for health, and fails on unequal running image
IDs. The agent image setting is inherited, so new jobs use the same worker image.
Already-running jobs retain their original image until completion.

Do not deploy only one orchestrator after rebuilding: a shared mutable image tag
does not update an already-running container. Compose cannot prevent a manual
single-service deployment; the paired deployment command verifies parity.

For initial startup with existing production images:
`docker compose up -d --no-build --wait orchestrator-test vault-test`.
Compose 2.24.4+ is required for the configuration override tags.

Initialize the test Codex directory with mode 0700, owned by 10001:10001.
It needs its own auth.json and config.toml; do not copy production sessions,
memories or logs. If the reused login expires, use scripts/login_codex.sh with
EISLEDGER_HOST_CODEX_HOME=/srv/eisledger-test/codex to authenticate this profile.

## HTTP conversation

POST http://127.0.0.1:18083/v1/mock-mail/inbound with a unique message_id, a
synthetic `from` address, subject, text and optional attachments containing
filename, content_type and content_base64. Follow-up messages use in_reply_to
and references. Preserve each response's job.id and tenant_id. Poll
GET /v1/jobs/{job_id} and read GET /v1/clients/{tenant_id}/outbox for replies.
The mock receiver supplies synthetic authentication; this tests accounting and
conversation handling, not real SMTP delivery or receiver authentication.

Use fresh routing addresses for independent runs. Replay an identical message_id
to check idempotency. Keep the controlled scenario journal outside the tenant.
Library: /srv/eisledger-test-library/accounting.

To browse locally, forward both ports:
`ssh -L 18083:127.0.0.1:18083 -L 18084:127.0.0.1:18084 befree`.
The generated test vault links then open through the forwarded local port.

Simulated-date injection and scheduled scenario events are not implemented by
this deployment. A historical date mentioned in email is not a controlled clock.


## Stripe mode selection

`EISLEDGER_STRIPE_MODE` accepts `disabled` (default), `sandbox`, or `live`.
The API key prefix, returned billing objects, webhook events, catalog prices,
and Customer Portal configuration must match the selected mode. Live mode is
rejected when `EISLEDGER_SIMULATION_MODE=1`. Sandbox billing for real tenants
still requires the explicit `EISLEDGER_STRIPE_SANDBOX_REAL_TENANTS=1` free-beta
opt-in.

With `compose.stripe-sandbox.yaml:compose.stripe-beta.yaml`, production mode comes
from `${EISLEDGER_STRIPE_MODE:-sandbox}` and HTTP-test remains explicitly sandbox.
Jeff currently uses sandbox in both environments. The legacy `stripe_sandbox`
Python setting, module/CLI names, and secret mount names remain compatible; they
do not force the selected production mode.

To activate live billing later, configure the production mode as `live`, its
live values through `EISLEDGER_STRIPE_PRODUCTION_ACCOUNT_ID`,
`EISLEDGER_STRIPE_PRODUCTION_PRODUCT_LEDGER_SUPPORT`,
`EISLEDGER_STRIPE_PRODUCTION_PRICE_LEDGER_SUPPORT`,
`EISLEDGER_STRIPE_PRODUCTION_PORTAL_CONFIGURATION_ID`, and
`EISLEDGER_STRIPE_PRODUCTION_SECRET_KEY_FILE`. These optional production overrides
fall back to the existing shared sandbox values for today's free beta. Production
has its own API-key mount. Configure `EISLEDGER_STRIPE_ENDPOINT_SECRET_FILE` with
the live public endpoint secret. Keep the existing shared account/catalog/key
variables and HTTP-test listener secret in sandbox. Run the connection check
`python -m eisledger.stripe_sandbox` in each orchestrator, then deploy using
`sh scripts/deploy.sh` and verify payment and webhook delivery in the selected
mode. API-key changes alone are insufficient.

Existing free-beta entitlements and stored sandbox customer/checkout records
are not migrated by selecting live mode. Review and explicitly transition those
records before live activation; do not treat existing sandbox subscriptions as
live payments.

## Professional service purchases

Billing offers one-time purchases covering a selected calendar year or payroll
month at the landing-page prices confirmed on 2026-10-08: year-end accounts and
agreed annual business tax EUR 200/year, quarterly plus annual TVA EUR 100/year,
and payroll EUR 15/employee/month. These prices exclude VAT. The year packages
cover review and submission for the agreed scope; covered filings must not
incur a second review fee. Authority charges, monthly TVA, catch-up and complex
work are separate. Purchases do not renew automatically.

Optional `EISLEDGER_STRIPE_PRICE_` / `PRODUCT_` variables for `YEAR_END`,
`TVA_ANNUAL` and `PAYROLL_EMPLOYEE_MONTH` enable the corresponding cards. Their
production-only overrides use the same `EISLEDGER_STRIPE_PRODUCTION_` prefix as
Ledger support. Prices must be active EUR, exclusive-tax, non-recurring prices
with the exact approved unit amount. Existing Ledger-only configurations work
without these optional variables. No VAT rate is inferred by the application;
tax and invoicing settings must be established before live charging.

Owner forms submit only service, coverage period, employee count, the accepted
terms version and CSRF token. Service prices and scope are server-owned.
`service_orders` freezes terms and owner consent, reserves a stable Stripe
idempotency key before the remote call, and permits one purchase per tenant,
service, period, mode and Stripe account. Retry after an ambiguous creation
reuses the same intent; creation attempts older than 23h require operator
reconciliation, as do expired checkouts and changes to an existing payroll
quantity. These exceptions never trigger a second charge automatically.

Only signed, mode-matching webhooks followed by a fresh read of the recorded
Checkout and its line items can mark an order paid. Payment must be confirmed
by Stripe and match order reference, service price, quantity and customer.
The existing Checkout events suffice because service checkout offers cards
only. Replays are no-ops. The existing subscription customer is reused, keeping
service invoices accessible in Customer Portal; service-only customers can also
open Portal after payment. Service payments never grant Ledger subscription
access, professional review approval, a mandate, or authority submission.

Payment status is visible in Billing. The professional assignment, mandate,
review and submission workflow remains separate; paid does not mean reviewed
or submitted. Preserve this distinction when connecting an operator queue.
