import hashlib
import hmac
import json
import time
from dataclasses import replace
from pathlib import Path

import pytest
from lxml import html

from eisledger import stripe_billing
from eisledger.service import EisledgerService
from eisledger.stripe_billing import verify_signature
from eisledger.stripe_sandbox import SandboxPrice, StripeSandboxSettings
from test_service import settings, mail
from test_filing_handoff import owner_client
from test_vault import verified_tenant

WEBHOOK_SECRET = "whsec_" + "s" * 32
ORIGIN = {"origin": "https://vault.example.com"}


class FakeStripe:
    """Sandbox API double: records calls, returns objects shaped like Stripe's."""

    def __init__(self):
        self.calls, self.sessions, self.subscriptions = [], {}, {}

    def __call__(self, sandbox):
        return self

    def call(self, method, path, params=None, idempotency_key=None):
        self.calls.append((method, path, params))
        if path == "/v1/checkout/sessions":
            sid = f"cs_test_{len(self.sessions) + 1}"
            self.sessions[sid] = {"id": sid, "url": "https://checkout.stripe.com/c/pay/" + sid,
                                  "expires_at": int(time.time()) + 86400, "status": "open", "livemode": False,
                                  "client_reference_id": params["client_reference_id"]}
            return dict(self.sessions[sid])
        if path == "/v1/billing_portal/sessions":
            return {"url": "https://billing.stripe.com/p/session/test_1", "livemode": False}
        if path.startswith("/v1/checkout/sessions/"):
            return dict(self.sessions[path.rsplit("/", 1)[1]])
        if path.startswith("/v1/subscriptions/"):
            return dict(self.subscriptions[path.rsplit("/", 1)[1]])
        raise AssertionError(path)

    def complete(self, sid, status="active", **extra):
        self.sessions[sid].update(status="complete", customer="cus_test_1", subscription="sub_test_1")
        self.subscriptions["sub_test_1"] = {
            "id": "sub_test_1", "customer": "cus_test_1", "status": status, "livemode": False,
            "cancel_at_period_end": False,
            "items": {"data": [{"current_period_end": int(time.time()) + 365 * 86400}]}, **extra}


def secret(path: Path, value: str) -> Path:
    path.write_text(value)
    path.chmod(0o400)
    return path


@pytest.fixture
def billing(tmp_path, monkeypatch):
    fake = FakeStripe()
    monkeypatch.setattr(stripe_billing, "StripeApi", fake)
    sandbox = StripeSandboxSettings(
        "acct_test", "bpc_test", {"ledger_support": SandboxPrice("price_test", "prod_test", 9900, True)},
        secret(tmp_path / "key", "rk_test_" + "0" * 48), secret(tmp_path / "whsec", WEBHOOK_SECRET))
    config = replace(settings(tmp_path), vault_base_url="https://vault.example.com", stripe_sandbox=sandbox,
                     agent_engine="codex", subscription_enforcement=True, free_usage_budget_usd="0")
    service = EisledgerService(config, runtime=object())
    resumed = []
    service.vault.job_scheduler = resumed.extend
    tenant = verified_tenant(service, "owner@example.com")
    return service, tenant, owner_client(service, tenant), fake, resumed


def signed(event, now=None):
    body = json.dumps(event).encode()
    stamp = str(int(now or time.time()))
    signature = hmac.new(WEBHOOK_SECRET.encode(), stamp.encode() + b"." + body, hashlib.sha256).hexdigest()
    return body, {"stripe-signature": f"t={stamp},v1={signature}", "content-type": "application/json"}


def event(kind, obj, number=1):
    return {"id": f"evt_test_{number}", "type": kind, "livemode": False, "data": {"object": obj}}


def page_state(client, query=""):
    response = client.get("/vault/app/billing" + query)
    assert response.status_code == 200, response.text
    return html.fromstring(response.text).xpath("//@data-billing-state")[0], response


def csrf(response):
    return html.fromstring(response.text).xpath('//input[@name="csrf_token"]/@value')[0]


def test_signature_must_match_and_be_fresh():
    body = b'{"id":"evt_test_1"}'
    stamp = int(time.time())
    good = hmac.new(WEBHOOK_SECRET.encode(), f"{stamp}.".encode() + body, hashlib.sha256).hexdigest()
    verify_signature(body, f"t={stamp},v1={good}", WEBHOOK_SECRET)
    for header in ("", f"t={stamp}", f"t={stamp},v1={'0' * 64}", f"t={stamp - 3600},v1={good}"):
        with pytest.raises(ValueError):
            verify_signature(body, header, WEBHOOK_SECRET)
    with pytest.raises(ValueError):
        verify_signature(body + b" ", f"t={stamp},v1={good}", WEBHOOK_SECRET)


def test_checkout_to_verified_webhook_activates_and_resumes_paused_work(billing):
    service, tenant, client, fake, resumed = billing
    queued = service.receive_mail(mail("<paused@example>", tenant["email"]))[0]
    assert service.process_job(queued["id"])["admission_reason"] == "subscription_required"
    state, response = page_state(client)
    assert state == "paused" and "New work paused" in response.text
    assert "https://checkout.stripe.com" in response.headers["content-security-policy"]
    assert response.headers["referrer-policy"] == "same-origin"

    token = csrf(response)
    first = client.post("/vault/billing/checkout", data={"csrf_token": token}, headers=ORIGIN, follow_redirects=False)
    assert first.status_code == 303 and first.headers["location"] == "https://checkout.stripe.com/c/pay/cs_test_1"
    params = fake.calls[0][2]
    assert params["mode"] == "subscription" and params["line_items"] == [{"price": "price_test", "quantity": 1}]
    assert params["client_reference_id"] == tenant["id"] and params["customer_email"] == tenant["email"]
    assert params["success_url"].endswith("/vault/app/billing?checkout=returned")
    # A second click reuses the open session: one intent, one Checkout.
    again = client.post("/vault/billing/checkout", data={"csrf_token": token}, headers=ORIGIN, follow_redirects=False)
    assert again.headers["location"] == first.headers["location"] and len(fake.calls) == 1

    # Returning from Stripe is display-only; an abandoned Checkout does not lock the page.
    assert page_state(client)[0] == "paused"
    assert page_state(client, "?checkout=returned")[0] == "confirming"
    assert not service.subscription_usage.status(tenant["id"])["subscription_active"]

    fake.complete("cs_test_1")
    body, headers = signed(event("checkout.session.completed", {"id": "cs_test_1"}))
    unsigned = client.post("/vault/stripe/webhook", content=body, headers={"content-type": "application/json"})
    assert unsigned.status_code == 400 and not service.subscription_usage.status(tenant["id"])["subscription_active"]
    assert client.post("/vault/stripe/webhook", content=body, headers=headers).status_code == 200
    assert service.subscription_usage.status(tenant["id"])["subscription_active"]
    assert resumed == [queued["id"]]
    state, response = page_state(client)
    assert state == "active" and "Renews on" in response.text and "Manage billing on Stripe" in response.text

    # Replays change nothing.
    assert client.post("/vault/stripe/webhook", content=body, headers=headers).status_code == 200
    assert resumed == [queued["id"]]
    portal = client.post("/vault/billing/portal", data={"csrf_token": csrf(response)}, headers=ORIGIN, follow_redirects=False)
    assert portal.headers["location"].startswith("https://billing.stripe.com/")
    assert fake.calls[-1][2]["customer"] == "cus_test_1" and fake.calls[-1][2]["configuration"] == "bpc_test"


def test_events_for_sessions_this_service_did_not_create_grant_nothing(billing):
    service, tenant, client, fake, resumed = billing
    fake.sessions["cs_test_9"] = {"id": "cs_test_9", "client_reference_id": tenant["id"], "livemode": False}
    fake.complete("cs_test_9")
    body, headers = signed(event("checkout.session.completed", {"id": "cs_test_9"}))
    assert client.post("/vault/stripe/webhook", content=body, headers=headers).status_code == 200
    assert not service.subscription_usage.status(tenant["id"])["subscription_active"]
    body, headers = signed({**event("checkout.session.completed", {"id": "cs_test_9"}, 2), "livemode": True})
    assert client.post("/vault/stripe/webhook", content=body, headers=headers).status_code == 400


def test_subscription_state_comes_from_stripe_not_from_the_event(billing):
    service, tenant, client, fake, resumed = billing
    client.post("/vault/billing/checkout", data={"csrf_token": csrf(page_state(client)[1])}, headers=ORIGIN)
    fake.complete("cs_test_1")
    body, headers = signed(event("checkout.session.completed", {"id": "cs_test_1"}))
    client.post("/vault/stripe/webhook", content=body, headers=headers)
    # The event claims active; Stripe's current object says past_due: show the failure, keep the paid period.
    fake.subscriptions["sub_test_1"]["status"] = "past_due"
    body, headers = signed(event("invoice.payment_failed", {"id": "in_test_1", "subscription": "sub_test_1",
                                                            "status": "active"}, 2))
    assert client.post("/vault/stripe/webhook", content=body, headers=headers).status_code == 200
    assert page_state(client)[0] == "past_due"
    assert service.subscription_usage.status(tenant["id"])["subscription_active"]
    fake.subscriptions["sub_test_1"].update(status="canceled", ended_at=int(time.time()) - 1)
    body, headers = signed(event("customer.subscription.deleted", {"id": "sub_test_1"}, 3))
    client.post("/vault/stripe/webhook", content=body, headers=headers)
    assert not service.subscription_usage.status(tenant["id"])["subscription_active"]
    assert page_state(client)[0] == "ended"


def test_forms_require_same_origin_and_billing_token(billing):
    service, tenant, client, fake, resumed = billing
    token = csrf(page_state(client)[1])
    assert client.post("/vault/billing/checkout", data={"csrf_token": token},
                       headers={"origin": "https://evil.example"}, follow_redirects=False).status_code == 403
    assert client.post("/vault/billing/checkout", data={"csrf_token": "x" * 64}, headers=ORIGIN,
                       follow_redirects=False).status_code == 403
    assert not fake.calls
