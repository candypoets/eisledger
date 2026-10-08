"""Stripe-hosted subscription checkout, Customer Portal and verified webhook sync.

Control-plane only: the vault gateway forwards owner actions and raw webhook bodies
over the local control socket and never holds Stripe secrets. Ledger pages link out
to Stripe; nothing here takes card details.

Entitlement changes only after a webhook whose signature verifies AND whose
subscription is then re-read from the Stripe API. Return URLs are display-only.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import time
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .util import utcnow

API = "https://api.stripe.com"
SIGNATURE_TOLERANCE_SECONDS = 300
MAX_WEBHOOK_BYTES = 256 * 1024
ENTITLED = {"active", "trialing"}
ENDED = {"canceled", "unpaid", "incomplete_expired"}
HANDLED_EVENTS = {
    "checkout.session.completed", "checkout.session.expired",
    "customer.subscription.created", "customer.subscription.updated", "customer.subscription.deleted",
    "invoice.paid", "invoice.payment_failed",
}
OBJECT_ID = re.compile(r"(?:cs|sub|cus|evt|in)_(?:(?:test|live)_)?[A-Za-z0-9]+")


class StripeApi:
    """Minimal mode-bound Stripe API client for the few calls billing needs."""

    def __init__(self, sandbox):
        self._key = sandbox.read_key()
        self._livemode = sandbox.livemode

    def call(self, method: str, path: str, params: dict | None = None, idempotency_key: str | None = None) -> dict:
        if not re.fullmatch(r"/v1/(?:checkout/sessions|billing_portal/sessions|"
                            r"(?:checkout/sessions|subscriptions)/[A-Za-z0-9_]+|checkout/sessions/[A-Za-z0-9_]+/line_items)", path):
            raise ValueError("Unsupported Stripe billing endpoint")
        body = urlencode(_flatten(params or {})).encode() if method == "POST" else None
        headers = {"Authorization": "Bearer " + self._key}
        if body is not None:
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        request = Request(API + path, data=body, headers=headers, method=method)
        try:
            with urlopen(request, timeout=20) as response:
                payload = json.load(response)
        except HTTPError as exc:
            raise ValueError(f"Stripe request failed (HTTP {exc.code})") from None
        except (URLError, TimeoutError, OSError, ValueError):
            raise ValueError("Stripe request could not complete") from None
        if path.endswith('/line_items'):
            if (not isinstance(payload, dict) or payload.get('object') != 'list'
                    or not payload.get('data') or any(item.get('price', {}).get('livemode') is not self._livemode
                                                     for item in payload['data'])):
                raise ValueError("Stripe returned line items outside the configured mode")
            return payload
        if not isinstance(payload, dict) or payload.get("livemode") is not self._livemode:
            raise ValueError("Stripe returned an object outside the configured mode or an invalid object")
        return payload


def _flatten(values, prefix=""):
    items = []
    for key, value in values.items():
        name = f"{prefix}[{key}]" if prefix else key
        if isinstance(value, dict):
            items += _flatten(value, name)
        elif isinstance(value, list):
            for index, item in enumerate(value):
                items += _flatten(item, f"{name}[{index}]") if isinstance(item, dict) else [(f"{name}[{index}]", item)]
        elif isinstance(value, bool):
            items.append((name, "true" if value else "false"))
        elif value is not None:
            items.append((name, value))
    return items


def verify_signature(payload: bytes, header: str, secret: str, now: float | None = None) -> None:
    """Stripe-Signature: t=TIMESTAMP,v1=HMAC_SHA256(secret, f"{t}.{payload}")."""
    parts = [item.split("=", 1) for item in (header or "").split(",") if "=" in item]
    stamps = [v for k, v in parts if k == "t"]
    signatures = [v for k, v in parts if k == "v1"]
    if len(stamps) != 1 or not stamps[0].isdigit() or not signatures:
        raise ValueError("Invalid Stripe signature header")
    if abs((now if now is not None else time.time()) - int(stamps[0])) > SIGNATURE_TOLERANCE_SECONDS:
        raise ValueError("Stripe signature timestamp outside tolerance")
    expected = hmac.new(secret.encode(), stamps[0].encode() + b"." + payload, hashlib.sha256).hexdigest()
    if not any(hmac.compare_digest(expected, candidate) for candidate in signatures):
        raise ValueError("Stripe signature does not match")


def period_end(subscription: dict) -> datetime | None:
    """Current period end; newer API versions carry it on subscription items."""
    value = subscription.get("current_period_end")
    if not isinstance(value, int):
        ends = [item.get("current_period_end") for item in (subscription.get("items") or {}).get("data") or []]
        ends = [end for end in ends if isinstance(end, int)]
        value = max(ends) if ends else None
    return datetime.fromtimestamp(value, timezone.utc) if isinstance(value, int) else None


class StripeBilling:
    def __init__(self, vault, usage, api=None):
        self.vault, self.store, self.usage = vault, vault.store, usage
        self.sandbox = vault.settings.stripe_sandbox
        self._api = api

    @property
    def enabled(self) -> bool:
        return self.sandbox is not None and bool(self.vault.settings.vault_base_url)

    def api(self):
        if self._api is None:
            self._api = StripeApi(self.sandbox)
        return self._api

    def _billing_url(self, outcome: str) -> str:
        return f"{self.vault.settings.vault_base_url}/vault/app/billing?checkout={outcome}"

    def record(self, tenant_id: str) -> dict | None:
        with self.store.connect() as db:
            row = db.execute("SELECT * FROM billing_customers WHERE tenant_id=?", (tenant_id,)).fetchone()
        return dict(row) if row else None

    def open_checkout(self, tenant_id: str) -> dict | None:
        now = datetime.now(timezone.utc).isoformat()
        with self.store.connect() as db:
            row = db.execute("""SELECT * FROM billing_checkouts WHERE tenant_id=? AND state='open'
                AND expires_at>? ORDER BY created_at DESC LIMIT 1""", (tenant_id, now)).fetchone()
        return dict(row) if row else None

    def status(self, tenant_id: str) -> dict:
        record = self.record(tenant_id) or {}
        return {"enabled": self.enabled,
                "subscription_status": record.get("subscription_status"),
                "cancel_at_period_end": bool(record.get("cancel_at_period_end")),
                "current_period_end": record.get("current_period_end"),
                "portal_available": self.enabled and bool(record.get("customer_id")),
                "checkout_open": self.open_checkout(tenant_id) is not None}

    def start_checkout(self, tenant_id: str) -> str:
        """One open Checkout per tenant: a second click returns the same session."""
        if not self.enabled:
            raise ValueError("billing_unavailable")
        if self.usage.status(tenant_id)["subscription_active"]:
            raise ValueError("already_subscribed")
        existing = self.open_checkout(tenant_id)
        if existing:
            return existing["url"]
        tenant = self.store.get_tenant(tenant_id)
        record = self.record(tenant_id) or {}
        price = self.sandbox.prices["ledger_support"].price_id
        attempt = hashlib.sha256(f"{tenant_id}:{time.time_ns()}".encode()).hexdigest()[:24]
        params = {
            "mode": "subscription",
            "line_items": [{"price": price, "quantity": 1}],
            "success_url": self._billing_url("returned"),
            "cancel_url": self._billing_url("canceled"),
            "client_reference_id": tenant_id,
            "metadata": {"tenant_id": tenant_id},
            "subscription_data": {"metadata": {"tenant_id": tenant_id}},
        }
        if record.get("customer_id"):
            params["customer"] = record["customer_id"]
        else:
            params["customer_email"] = tenant["email"]
        session = self.api().call("POST", "/v1/checkout/sessions", params, idempotency_key="checkout-" + attempt)
        if not OBJECT_ID.fullmatch(str(session.get("id"))) or not str(session.get("url", "")).startswith("https://"):
            raise ValueError("Stripe returned an invalid Checkout session")
        expires = session.get("expires_at")
        expires_at = (datetime.fromtimestamp(expires, timezone.utc) if isinstance(expires, int)
                      else datetime.fromtimestamp(time.time() + 23 * 3600, timezone.utc)).isoformat()
        with self.store.connect() as db:
            db.execute("INSERT INTO billing_checkouts VALUES (?,?,?,?,?,?)",
                       (session["id"], tenant_id, session["url"], "open", utcnow(), expires_at))
            db.execute("INSERT INTO audit_events(tenant_id,event_type,details_json,created_at) VALUES (?,?,?,?)",
                       (tenant_id, "billing.checkout_created", json.dumps({"session": session["id"]}), utcnow()))
        return session["url"]

    def portal(self, tenant_id: str) -> str:
        record = self.record(tenant_id) or {}
        if not self.enabled or not record.get("customer_id"):
            raise ValueError("billing_unavailable")
        session = self.api().call("POST", "/v1/billing_portal/sessions", {
            "customer": record["customer_id"],
            "configuration": self.sandbox.portal_configuration_id,
            "return_url": f"{self.vault.settings.vault_base_url}/vault/app/billing",
        })
        if not str(session.get("url", "")).startswith("https://"):
            raise ValueError("Stripe returned an invalid portal session")
        return session["url"]

    def handle_webhook(self, payload: bytes, signature: str) -> dict:
        """Verify, then act only on current Stripe state. Returns queued job IDs to resume."""
        if self.sandbox is None or len(payload) > MAX_WEBHOOK_BYTES:
            raise ValueError("billing_unavailable")
        verify_signature(payload, signature, self.sandbox.read_webhook_secret())
        event = json.loads(payload)
        if event.get("livemode") is not self.sandbox.livemode or not OBJECT_ID.fullmatch(str(event.get("id"))):
            raise ValueError("Stripe event does not match the configured mode")
        kind, obj = event.get("type"), (event.get("data") or {}).get("object") or {}
        with self.store.connect() as db:
            if db.execute("SELECT 1 FROM stripe_events WHERE event_id=?", (event["id"],)).fetchone():
                return {"duplicate": True, "resume": []}
        resume, tenant_id = [], None
        if kind in {"checkout.session.completed", "checkout.session.expired"}:
            tenant_id, resume = self._checkout_event(kind, str(obj.get("id")))
        elif kind in HANDLED_EVENTS:
            subscription = obj.get("id") if kind.startswith("customer.subscription.") else _invoice_subscription(obj)
            if subscription:
                tenant_id, resume = self.sync_subscription(str(subscription))
        with self.store.connect() as db:
            db.execute("INSERT OR IGNORE INTO stripe_events VALUES (?,?,?,?)",
                       (event["id"], str(kind), tenant_id, utcnow()))
        return {"duplicate": False, "resume": resume}

    def _checkout_event(self, kind: str, session_id: str):
        from .service_billing import ServiceBilling
        service_tenant = ServiceBilling(self).checkout_event(session_id)
        if service_tenant is not None:
            return service_tenant, []
        # Only sessions this service created are trusted; metadata alone is not.
        with self.store.connect() as db:
            local = db.execute("SELECT * FROM billing_checkouts WHERE session_id=?", (session_id,)).fetchone()
        if not local or not OBJECT_ID.fullmatch(session_id):
            return None, []
        session = self.api().call("GET", "/v1/checkout/sessions/" + session_id)
        tenant_id = local["tenant_id"]
        if session.get("client_reference_id") != tenant_id:
            raise ValueError("Checkout session does not belong to the recorded tenant")
        state = "complete" if session.get("status") == "complete" else "expired" if session.get("status") == "expired" else "open"
        with self.store.connect() as db:
            db.execute("UPDATE billing_checkouts SET state=? WHERE session_id=?", (state, session_id))
        if state != "complete" or not session.get("customer") or not session.get("subscription"):
            return tenant_id, []
        with self.store.connect() as db:
            db.execute("""INSERT INTO billing_customers(tenant_id,customer_id,subscription_id,updated_at)
                VALUES (?,?,?,?) ON CONFLICT(tenant_id) DO UPDATE SET customer_id=excluded.customer_id,
                subscription_id=excluded.subscription_id,updated_at=excluded.updated_at""",
                (tenant_id, str(session["customer"]), str(session["subscription"]), utcnow()))
        return self.sync_subscription(str(session["subscription"]))

    def sync_subscription(self, subscription_id: str):
        with self.store.connect() as db:
            local = db.execute("SELECT * FROM billing_customers WHERE subscription_id=?", (subscription_id,)).fetchone()
        if not local or not OBJECT_ID.fullmatch(subscription_id):
            return None, []  # Not created through this service's Checkout.
        current = self.api().call("GET", "/v1/subscriptions/" + subscription_id)
        tenant_id = local["tenant_id"]
        if current.get("customer") != local["customer_id"]:
            raise ValueError("Subscription customer does not match the recorded tenant")
        status, end = str(current.get("status")), period_end(current)
        with self.store.connect() as db:
            db.execute("""UPDATE billing_customers SET subscription_status=?,cancel_at_period_end=?,
                current_period_end=?,updated_at=? WHERE tenant_id=?""",
                (status, int(bool(current.get("cancel_at_period_end"))), end.isoformat() if end else None,
                 utcnow(), tenant_id))
        reference = "stripe:" + subscription_id
        if status in ENTITLED and end:
            return tenant_id, self.usage.record_subscription(
                tenant_id, provider="stripe", reference=reference, valid_until=end.isoformat())
        if status in ENDED:
            ended = current.get("ended_at")
            when = datetime.fromtimestamp(ended, timezone.utc) if isinstance(ended, int) else datetime.now(timezone.utc)
            self.usage.record_subscription(tenant_id, provider="stripe", reference=reference, valid_until=when.isoformat())
        # past_due / incomplete: entitlement is neither extended nor revoked here.
        return tenant_id, []


def _invoice_subscription(invoice: dict):
    value = invoice.get("subscription")
    if not value:
        details = ((invoice.get("parent") or {}).get("subscription_details") or {})
        value = details.get("subscription")
    if isinstance(value, dict):
        value = value.get("id")
    return value
