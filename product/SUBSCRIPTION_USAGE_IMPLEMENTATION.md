# Subscription usage metering

The orchestrator records tenant usage durably and can require the sole EUR 99/year
AI-augmented Ledger support subscription after a lifetime USD 1.00 estimated usage
allowance. An admitted job finishes even if it exceeds the allowance. Later jobs
remain queued, preserving inbound messages and attachments. Human reviews remain
separate one-time purchases.

This implementation adds metering, subscription visibility and admission control.
It does not create Stripe checkout, collect payment or implement human review
purchases. Enforcement defaults off so deployment cannot pause tenants before a
working payment adapter exists. No live deployment has been performed.

## Cost policy

`subscription_usage.py` preserves input, cached-input and output counters. The
initial estimate uses the requested GPT-6.1 Sol model and standard text rates:
USD 2.00 per million uncached input tokens, USD 0.10 per million cached input tokens,
and USD 10.00 per million output tokens. Rates were fetched 5 October 2026 from
[official model documentation](https://developers.openai.com/api/docs/models/gpt-6.1-sol).
Each thread stores its rate version and integer nano-USD rates; later rate changes
cannot reprice recorded threads. Cached input is subtracted from total input and
priced once at its own rate.

This is an API-equivalent estimate, not the actual cost of the current Codex plan.
It excludes separately priced tools, cache-write premiums, long-context premiums,
processing-tier and regional adjustments. All observed threads use the worker's
requested-model metadata; distinct actual model/tier costs are not available in
the current counters. The allowance is therefore an explicit product proxy rather
than an invoice reconciliation. Extend the rate registry and telemetry before
using another model for an enforced allowance; unsupported models remain unpriced.

Failed work retains observed usage. Incomplete, missing or malformed telemetry
remains unknown, and pauses new unsubscribed work when enforcement is enabled.
It never silently becomes zero. Verified capacity refusals before any work are
explicitly zero. Retries and native/CLI snapshots are deduplicated using cumulative
maxima per tenant/thread. A thread cannot be reassigned to another job.

## Integration

Migration `004_subscription_usage.sql` adds thread counters, job attempt receipts,
subscription entitlements and persistent admission blocks. Existing migrations
are unchanged. Legacy jobs are reconciled lazily before a tenant's next job;
unobserved historical model usage remains unknown. Crash-recovered attempts are
reconciled before admission. A deterministic mock runtime explicitly consumes no
model tokens.

`SubscriptionUsage.claim` checks the budget and claims the single active tenant
job in one SQLite transaction. Runtime receipts are imported before releasing the
running job. Admission blocks preserve the queued status and generate a durable,
idempotent owner email with Ledger access when configured. Existing record access
is independent of subscription state.

Ledger navigation always includes Subscription. `/vault/app/subscription` displays
the offer and current state; `/vault/subscription` returns the owner-scoped status.
The gateway reads through the existing control socket and holds no billing secrets.
These GET routes cannot grant an entitlement or take payment. Checkout is explicitly
shown as coming next, with an email contact option.

A future Stripe adapter must verify provider state, then call
`service.subscription_usage.record_subscription(tenant_id, provider=..., reference=...,
valid_until=...)`. Supply a timezone-aware expiry and retain the verified event
reference. The hook records an audit event and returns queued job IDs; the adapter's
scheduler must invoke `service.process_job` for those IDs. Expired entitlements do
not bypass admission. Cancellation can retain access until the paid period ends;
apply provider changes from current verified state rather than stale event snapshots.
No owner HTTP route or agent tool can invoke this hook.

## Activation and merge

`EISLEDGER_FREE_USAGE_BUDGET_USD` defaults to `1.00`.
`EISLEDGER_SUBSCRIPTION_ENFORCEMENT=1` enables enforcement; it defaults to `0`.
Budget input must be finite, nonnegative and exactly representable to nine USD
decimal places. Keep enforcement off until subscription payment and queued-job
resumption are connected. Invalid configuration is rejected at service construction.

Most code is in new files. Shared integration changes are limited to Settings,
service job admission/runtime completion, control dispatch, gateway registration,
and one Ledger navigation item. Existing navigation and migration assertions are
updated. Marketing changes from the earlier conversation remain in the original
worktree and are not part of this branch. If another branch consumes migration
number 004, renumber this unapplied migration and update tests before deployment.
Use the repository's coordinated deployment script for any later authorized rollout.

Tests use temporary workspaces and mock Odoo. They cover cached costs, threshold
crossing, preserved mail, invitation deduplication, paid resumption, tenant and
owner isolation, concurrent claims, subscription expiry, missing telemetry,
failed work, recovery/backfill, immutable rates and capacity retries.

The targeted subscription, service, telemetry, Ledger, handoff and migration tests
passed. Subscription page states were browser-checked at 320, 390, 768 and 1440
pixels with no page overflow; the mobile screenshot was visually reviewed.
