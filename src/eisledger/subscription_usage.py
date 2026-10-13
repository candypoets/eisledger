"""Control-plane usage metering and job admission; no payment credentials or accounting.

The allowance is a lifetime USD-equivalent estimate, not an OpenAI invoice.
Preserve separate cached counters and snapshot the rate used per model thread.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

from .codex_usage import FIELDS, summarize
from .util import new_id, review_now, utcnow


# Standard API-equivalent text rates, fetched 2026-10-05. Not actual Codex plan billing.
# https://developers.openai.com/api/docs/models/gpt-6.1-sol
RATE_VERSION = 'openai-standard-text-2026-10-05-v1'
RATES = {'gpt-6.1-sol': (2000, 100, 10000)}  # nano-USD per token


def budget_nano_usd(value):
    try:
        number = Decimal(value)
        nanos = number * 1_000_000_000
        if not number.is_finite() or number < 0 or nanos != nanos.to_integral_value() or nanos > 2**63 - 1:
            raise ValueError('Invalid budget')
        return int(nanos)
    except (InvalidOperation, TypeError, ValueError, OverflowError) as exc:
        raise ValueError('Free usage budget must be a finite nonnegative USD amount with at most nine decimal places') from exc


def usage_status(db, tenant_id, budget, enforce=False):
    limit = budget_nano_usd(budget)
    row = db.execute('''SELECT COALESCE(SUM(input_tokens),0),
        COALESCE(SUM(cached_input_tokens),0),COALESCE(SUM(output_tokens),0)
        FROM tenant_usage_threads WHERE tenant_id=?''', (tenant_id,)).fetchone()
    unknown = db.execute("SELECT COUNT(*) FROM job_usage_attempts WHERE tenant_id=? AND state!='complete'",
                         (tenant_id,)).fetchone()[0]
    subscription = db.execute('SELECT * FROM tenant_subscriptions WHERE tenant_id=?', (tenant_id,)).fetchone()
    active = bool(subscription and datetime.fromisoformat(subscription['valid_until']) > datetime.now(timezone.utc))
    prices = db.execute('SELECT * FROM tenant_usage_threads WHERE tenant_id=?', (tenant_id,)).fetchall()
    unpriced = sum(item['input_nano_usd'] is None for item in prices)
    cost = sum((item['input_tokens'] - item['cached_input_tokens']) * item['input_nano_usd']
               + item['cached_input_tokens'] * item['cached_nano_usd']
               + item['output_tokens'] * item['output_nano_usd']
               for item in prices if item['input_nano_usd'] is not None)
    reason = None
    if enforce and not active:
        if cost >= limit:
            reason = 'subscription_required'
        elif unknown or unpriced:
            reason = 'usage_unknown'
    return {'input_tokens': row[0], 'cached_input_tokens': row[1], 'output_tokens': row[2],
            'unknown_attempts': unknown, 'unpriced_threads': unpriced, 'usage_complete': not unknown and not unpriced,
            'estimated_cost_nano_usd': cost, 'free_budget_nano_usd': limit,
            'enforcement_enabled': enforce, 'subscription_active': active,
            'subscription_offer': {'price_eur': 99, 'interval': 'year', 'available': True},
            'admission_reason': reason, 'policy': 'lifetime_standard_text_estimate_v1'}


class SubscriptionUsage:
    def __init__(self, store, workspaces, budget='1.00', engine='codex', enforce=False):
        budget_nano_usd(budget)
        self.store, self.workspaces = store, workspaces
        self.budget, self.engine, self.enforce = budget, engine, enforce

    def status(self, tenant_id):
        with self.store.connect() as db:
            if not db.execute('SELECT 1 FROM tenants WHERE id=?', (tenant_id,)).fetchone():
                raise KeyError(tenant_id)
            return usage_status(db, tenant_id, self.budget, self.enforce)

    def record_subscription(self, tenant_id, *, provider, reference, valid_until):
        """Internal adapter hook, called only after verified payment/provider state.

        No client or agent route grants this entitlement. Scheduler must invoke
        process_job for queued IDs returned here after provider confirmation.
        """
        expires = datetime.fromisoformat(valid_until)
        if expires.tzinfo is None or not provider or not reference:
            raise ValueError('Provider evidence and timezone-aware expiry required')
        with self.store.connect() as db:
            db.execute('''INSERT INTO tenant_subscriptions VALUES (?,?,?,?,?)
                ON CONFLICT(tenant_id) DO UPDATE SET provider=excluded.provider,
                reference=excluded.reference,valid_until=excluded.valid_until,updated_at=excluded.updated_at''',
                (tenant_id, provider, reference, expires.isoformat(), utcnow()))
            db.execute('INSERT INTO audit_events(tenant_id,event_type,details_json,created_at) VALUES (?,?,?,?)',
                       (tenant_id, 'subscription.updated', json.dumps({'provider': provider,
                        'reference': reference, 'valid_until': expires.isoformat()}), utcnow()))
            return [row[0] for row in db.execute("SELECT id FROM jobs WHERE tenant_id=? AND status='queued' ORDER BY created_at", (tenant_id,))]

    def claim(self, job_id):
        """Atomically check the meter and claim the single running tenant job."""
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            job = db.execute('SELECT * FROM jobs WHERE id=?', (job_id,)).fetchone()
            if not job:
                raise KeyError(job_id)
            if job['status'] != 'queued':
                return 'finished', None
            if db.execute("SELECT 1 FROM jobs WHERE tenant_id=? AND status='running'", (job['tenant_id'],)).fetchone():
                return 'busy', None
            # A professional reviewer's open edit session is the tenant's active
            # accounting operator; the job stays queued and resumes on release.
            if db.execute("SELECT 1 FROM review_sessions WHERE tenant_id=? AND state='open' AND expires_at>?",
                          (job['tenant_id'], review_now())).fetchone():
                db.execute('INSERT OR IGNORE INTO review_held_jobs VALUES (?,?,?)',
                           (job_id, job['tenant_id'], utcnow()))
                return 'review_hold', None
            status = usage_status(db, job['tenant_id'], self.budget, self.enforce)
            if status['admission_reason']:
                db.execute('''INSERT INTO job_admission_blocks VALUES (?,?,?)
                    ON CONFLICT(job_id) DO UPDATE SET reason=excluded.reason,updated_at=excluded.updated_at''',
                    (job_id, status['admission_reason'], utcnow()))
                return status['admission_reason'], None
            now, attempt = utcnow(), new_id('usage')
            db.execute("UPDATE jobs SET status='running',started_at=? WHERE id=?", (now, job_id))
            db.execute('DELETE FROM job_admission_blocks WHERE job_id=?', (job_id,))
            db.execute('INSERT INTO job_usage_attempts VALUES (?,?,?,?,?,?)',
                       (attempt, job['tenant_id'], job_id, 'pending', now, now))
            return 'running', attempt

    def ingest(self, attempt_id):
        with self.store.connect() as db:
            attempt = db.execute('SELECT * FROM job_usage_attempts WHERE id=?', (attempt_id,)).fetchone()
        if not attempt:
            raise KeyError(attempt_id)
        directory = self.workspaces.job_directory(attempt['job_id'])
        events = directory / 'codex-events.jsonl'
        native = directory / 'codex-rollout-usage.json'
        paths = sorted(directory.glob('codex-*-events*.jsonl'))
        # The aggregate repeats pass receipts. Prefer originals when available.
        if not paths and events.exists():
            paths.append(events)
        threads, complete, model = {}, False, None
        try:
            metadata = directory / 'codex-model.json'
            model = json.loads(metadata.read_text()).get('requested_model') if metadata.is_file() else None
            if model is not None and not isinstance(model, str):
                raise ValueError('Invalid model identity')
            counters = json.loads(native.read_text()) if native.is_file() else None
            if paths or counters:
                from .codex_workflow import _rejected_before_work
                billable_paths = [path for path in paths if _rejected_before_work(path, None) is None]
                if paths and not billable_paths and not (counters and counters.get('usage_observed')):
                    complete = True  # Explicit capacity refusal before any work.
                else:
                    report = summarize(billable_paths, rollout_counters=counters)
                    threads = report['threads']
                    complete = report['usage_complete'] and bool(billable_paths) and bool(threads)
            elif self.engine == 'deterministic':
                complete = True  # Explicit non-model runtime, not missing model usage.
            for thread, values in threads.items():
                if (not isinstance(thread, str) or not thread or
                    any(type(values.get(f)) is not int or values[f] < 0 for f in FIELDS) or
                    values['cached_input_tokens'] > values['input_tokens']):
                    raise ValueError('Invalid usage counters')
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            threads, complete = {}, False
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            for thread, values in threads.items():
                existing = db.execute('SELECT * FROM tenant_usage_threads WHERE tenant_id=? AND thread_id=?',
                                      (attempt['tenant_id'], thread)).fetchone()
                if existing and (existing['job_id'] != attempt['job_id'] or
                                 (existing['model'] is not None and existing['model'] != model)):
                    complete = False
                    continue
                db.execute('''INSERT INTO tenant_usage_threads VALUES (?,?,?,?,?,?,?,?,?,?,?)
                    ON CONFLICT(tenant_id,thread_id) DO UPDATE SET
                    input_tokens=MAX(input_tokens,excluded.input_tokens),
                    cached_input_tokens=MAX(cached_input_tokens,excluded.cached_input_tokens),
                    output_tokens=MAX(output_tokens,excluded.output_tokens),
                    model=COALESCE(model,excluded.model),
                    rate_version=COALESCE(rate_version,excluded.rate_version),
                    input_nano_usd=COALESCE(input_nano_usd,excluded.input_nano_usd),
                    cached_nano_usd=COALESCE(cached_nano_usd,excluded.cached_nano_usd),
                    output_nano_usd=COALESCE(output_nano_usd,excluded.output_nano_usd)''',
                    (attempt['tenant_id'], thread, attempt['job_id'], *(values[f] for f in FIELDS),
                     model if isinstance(model, str) else None, RATE_VERSION if model in RATES else None,
                     *RATES.get(model, (None, None, None))))
            complete = complete and (not threads or model in RATES)
            db.execute('UPDATE job_usage_attempts SET state=?,updated_at=? WHERE id=?',
                       ('complete' if complete else 'unknown', utcnow(), attempt_id))

    def reconcile(self, tenant_id):
        """Backfill legacy jobs and recover persisted usage before further admission.

        Never read the files of another process's running job. Attempt receipts
        remain unknown until telemetry actually supports a complete run.
        """
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            for job in db.execute("SELECT * FROM jobs WHERE tenant_id=? AND started_at IS NOT NULL AND status!='running'", (tenant_id,)).fetchall():
                if not db.execute('SELECT 1 FROM job_usage_attempts WHERE job_id=?', (job['id'],)).fetchone():
                    identity = 'legacy_' + hashlib.sha256(job['id'].encode()).hexdigest()
                    now = utcnow()
                    db.execute('INSERT INTO job_usage_attempts VALUES (?,?,?,?,?,?)',
                               (identity, tenant_id, job['id'], 'pending', now, now))
            attempts = [row[0] for row in db.execute('''SELECT a.id FROM job_usage_attempts a
                JOIN jobs j ON j.id=a.job_id WHERE a.tenant_id=? AND a.state!='complete' AND j.status!='running' ''', (tenant_id,))]
        for attempt in attempts:
            self.ingest(attempt)


def _notify_admission_block(service, job, reason):
    """One durable owner notification per blocked job; inbound evidence stays queued."""
    outbound_id = 'mail_usage_' + job['id'].removeprefix('job_')
    if service.store.get_outbound(outbound_id):
        return
    tenant = service.store.get_tenant(job['tenant_id'])
    message = service.store.get_message(job['message_id'])
    if reason == 'subscription_required':
        body = ('Your free AI support allowance has been used. Subscribe to AI-augmented '
                'Ledger support for €99/year excluding VAT to continue: open Ledger, then '
                'Settings › Billing. Payment happens on Stripe’s own page. Human reviews '
                'are separate one-time purchases. Your request and documents are saved; '
                'you do not need to resend them, and work resumes once Stripe confirms. '
                'Existing records remain available.')
    else:
        body = ('Your request and documents are saved. We need to check usage records '
                'before starting further AI work. This does not mean your free allowance '
                'has been used. You do not need to resend your documents.')
    access = service.vault.after_job(tenant, outbound_id)
    delivered = body + ('\n\nOpen Ledger:\n' + access[0] if access else '')
    sender = service.settings.mail_sender or 'books@eisledger.invalid'
    subject = message['subject']
    if not subject.lower().startswith(('re:', 'aw:', 'sv:')):
        subject = 'Re: ' + subject
    external = f"<usage-{job['id']}@{sender.rsplit('@', 1)[-1]}>"
    raw = service.workspaces.write_outbound(
        tenant['id'], outbound_id, sender, tenant['email'], subject, delivered,
        external, message['external_message_id'], (message['external_message_id'],))
    service.store.create_outbound({
        'id': outbound_id, 'tenant_id': tenant['id'], 'job_id': job['id'],
        'external_message_id': external, 'recipient': tenant['email'], 'subject': subject,
        'body': body, 'raw_path': raw, 'created_at': utcnow(),
    }, access[1] if access else None)
    service.store.audit('job.admission_blocked', {'job_id': job['id'], 'reason': reason}, tenant['id'])


def notify_admission_block(service, job, reason):
    # Also serialize notification/link creation across orchestrator processes.
    import fcntl
    directory = service.settings.data_root / 'control' / 'usage-notifications'
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / (job['id'] + '.lock')).open('a') as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        _notify_admission_block(service, job, reason)
