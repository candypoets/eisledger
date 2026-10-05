import copy
import json
from pathlib import Path
from urllib.error import HTTPError

import pytest

from eisledger.config import Settings
from eisledger.stripe_sandbox import (
    SERVICES, SandboxPrice, StripeReadOnlyClient, StripeSandboxSettings, verify_sandbox,
)


@pytest.fixture
def configured(tmp_path, monkeypatch):
    monkeypatch.setenv("EISLEDGER_STRIPE_MODE", "sandbox")
    monkeypatch.setenv("EISLEDGER_SIMULATION_MODE", "1")
    monkeypatch.setenv("EISLEDGER_MAIL_MODE", "mock")
    monkeypatch.setenv("EISLEDGER_MAIL_AUTHENTICATION_MODE", "synthetic")
    monkeypatch.setenv("EISLEDGER_STRIPE_ACCOUNT_ID", "acct_sandbox")
    monkeypatch.setenv("EISLEDGER_STRIPE_PORTAL_CONFIGURATION_ID", "bpc_sandbox")
    key_file = tmp_path / "api-key"
    key_file.write_text("rk_test_" + "0" * 48)
    key_file.chmod(0o400)
    monkeypatch.setenv("EISLEDGER_STRIPE_SECRET_KEY_FILE", str(key_file))
    for service, (suffix, _, _) in SERVICES.items():
        monkeypatch.setenv("EISLEDGER_STRIPE_PRICE_" + suffix, "price_" + suffix.replace("_", ""))
        monkeypatch.setenv("EISLEDGER_STRIPE_PRODUCT_" + suffix, "prod_" + suffix.replace("_", ""))
    return Settings.from_env().stripe_sandbox


class FakeStripe:
    def __init__(self, settings):
        self.calls = []
        self.objects = {"/v1/account": {"id": settings.account_id}}
        for service, expected in settings.prices.items():
            self.objects["/v1/prices/" + expected.price_id] = {
                "id": expected.price_id, "product": expected.product_id,
                "currency": "eur", "unit_amount": expected.unit_amount,
                "active": True, "livemode": False, "tax_behavior": "exclusive",
                "type": "recurring" if expected.recurring else "one_time",
                "recurring": {"interval": "year", "interval_count": 1} if expected.recurring else None,
            }
        self.objects["/v1/billing_portal/configurations/" + settings.portal_configuration_id] = {
            "id": settings.portal_configuration_id, "active": True, "livemode": False,
            "features": {
                "invoice_history": {"enabled": True}, "payment_method_update": {"enabled": True},
                "subscription_cancel": {"enabled": True, "mode": "at_period_end"},
                "subscription_update": {"enabled": False},
            },
        }

    def retrieve(self, path):
        self.calls.append(path)
        return copy.deepcopy(self.objects[path])


def test_disabled_is_default_and_does_not_require_a_secret(monkeypatch):
    monkeypatch.delenv("EISLEDGER_STRIPE_MODE", raising=False)
    monkeypatch.delenv("EISLEDGER_STRIPE_SECRET_KEY_FILE", raising=False)
    assert Settings.from_env().stripe_sandbox is None


def test_configuration_cannot_enable_live_or_production(configured, monkeypatch):
    monkeypatch.setenv("EISLEDGER_STRIPE_MODE", "live")
    with pytest.raises(ValueError, match="disabled or sandbox"):
        Settings.from_env()
    monkeypatch.setenv("EISLEDGER_STRIPE_MODE", "sandbox")
    monkeypatch.setenv("EISLEDGER_SIMULATION_MODE", "0")
    with pytest.raises(ValueError, match="SIMULATION_MODE"):
        Settings.from_env()


def test_missing_service_and_duplicate_prices_fail_closed(configured, monkeypatch):
    monkeypatch.delenv("EISLEDGER_STRIPE_PRICE_TVA_ANNUAL")
    with pytest.raises(ValueError, match="PRICE_TVA_ANNUAL"):
        Settings.from_env()
    monkeypatch.setenv("EISLEDGER_STRIPE_PRICE_TVA_ANNUAL", configured.prices["year_end"].price_id)
    with pytest.raises(ValueError, match="distinct"):
        Settings.from_env()


def test_key_is_private_and_test_only(configured):
    path = configured.secret_key_file
    path.chmod(0o600)
    path.write_text("sk_live_" + "1" * 48)
    with pytest.raises(ValueError, match="sandbox secret"):
        configured.read_key()
    path.write_text("rk_test_" + "0" * 48)
    path.chmod(0o644)
    with pytest.raises(ValueError, match="private"):
        configured.read_key()
    path.chmod(0o400)
    assert configured.read_key().startswith("rk_test_")
    assert configured.read_key() not in repr(configured)


def test_verified_configuration_does_not_claim_payments_are_implemented(configured):
    client = FakeStripe(configured)
    result = verify_sandbox(configured, client)
    assert result["status"] == "verified"
    assert len(client.calls) == 6
    assert result["checkout_implemented"] is False
    assert result["webhook_implemented"] is False


def test_wrong_account_stops_before_accessing_prices(configured):
    client = FakeStripe(configured)
    client.objects["/v1/account"]["id"] = "acct_unrelated"
    with pytest.raises(ValueError, match="different account"):
        verify_sandbox(configured, client)
    assert client.calls == ["/v1/account"]


@pytest.mark.parametrize("field,value", [
    ("livemode", True), ("unit_amount", 2500), ("currency", "usd"),
    ("product", "prod_unrelated"), ("active", False), ("tax_behavior", "inclusive"),
    ("type", "recurring"), ("unit_amount", "1500"),
])
def test_unapproved_payroll_price_is_rejected(configured, field, value):
    client = FakeStripe(configured)
    client.objects["/v1/prices/" + configured.prices["payroll_employee_month"].price_id][field] = value
    with pytest.raises(ValueError, match="payroll_employee_month"):
        verify_sandbox(configured, client)


def test_no_monthly_subscription_or_immediate_cancellation(configured):
    client = FakeStripe(configured)
    client.objects["/v1/prices/" + configured.prices["ledger_support"].price_id]["recurring"]["interval"] = "month"
    with pytest.raises(ValueError, match="once per year"):
        verify_sandbox(configured, client)
    client = FakeStripe(configured)
    client.objects["/v1/billing_portal/configurations/" + configured.portal_configuration_id]["features"]["subscription_cancel"]["mode"] = "immediately"
    with pytest.raises(ValueError, match="portal"):
        verify_sandbox(configured, client)


def test_transport_does_not_leak_error_body_or_allow_arbitrary_endpoints(configured, monkeypatch):
    client = StripeReadOnlyClient(configured)
    key = configured.read_key()
    def fail(request, timeout):
        assert request.get_method() == "GET"
        assert request.full_url == "https://api.stripe.com/v1/account"
        raise HTTPError(request.full_url, 403, key, {}, None)
    monkeypatch.setattr("eisledger.stripe_sandbox.urlopen", fail)
    with pytest.raises(ValueError) as error:
        client.retrieve("/v1/account")
    assert key not in str(error.value)
    with pytest.raises(ValueError, match="Unsupported"):
        client.retrieve("/v1/charges")
