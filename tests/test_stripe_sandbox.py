import copy
import json
import io
from dataclasses import replace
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
                "active": True, "livemode": settings.livemode, "tax_behavior": "exclusive",
                "type": "recurring" if expected.recurring else "one_time",
                "recurring": {"interval": "year", "interval_count": 1} if expected.recurring else None,
            }
        self.objects["/v1/billing_portal/configurations/" + settings.portal_configuration_id] = {
            "id": settings.portal_configuration_id, "active": True, "livemode": settings.livemode,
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


def test_configuration_keeps_simulation_sandbox_and_requires_explicit_free_beta(configured, monkeypatch):
    monkeypatch.setenv("EISLEDGER_STRIPE_MODE", "live")
    with pytest.raises(ValueError, match="simulation mode"):
        Settings.from_env()
    monkeypatch.setenv("EISLEDGER_STRIPE_MODE", "sandbox")
    monkeypatch.setenv("EISLEDGER_SIMULATION_MODE", "0")
    with pytest.raises(ValueError, match="SIMULATION_MODE"):
        Settings.from_env()
    # A free beta may take sandbox payments for real tenants, but only explicitly.
    monkeypatch.setenv("EISLEDGER_STRIPE_SANDBOX_REAL_TENANTS", "1")
    assert Settings.from_env().stripe_sandbox is not None


def test_catalog_matches_landing_page_and_packages_can_be_disabled(configured, monkeypatch):
    assert SERVICES == {"ledger_support": ("LEDGER_SUPPORT", 9900, True),
                        "year_end": ("YEAR_END", 20000, False), "tva_annual": ("TVA_ANNUAL", 10000, False),
                        "payroll_employee_month": ("PAYROLL_EMPLOYEE_MONTH", 1500, False)}
    assert set(configured.prices) == set(SERVICES)
    for suffix in ['YEAR_END','TVA_ANNUAL','PAYROLL_EMPLOYEE_MONTH']:
        monkeypatch.delenv('EISLEDGER_STRIPE_PRICE_' + suffix)
        monkeypatch.delenv('EISLEDGER_STRIPE_PRODUCT_' + suffix)
    assert list(Settings.from_env().stripe_sandbox.prices) == ['ledger_support']
    monkeypatch.delenv("EISLEDGER_STRIPE_PRICE_LEDGER_SUPPORT")
    with pytest.raises(ValueError, match="PRICE_LEDGER_SUPPORT"):
        Settings.from_env()


def test_webhook_secret_is_optional_private_and_well_formed(configured, tmp_path, monkeypatch):
    with pytest.raises(ValueError, match="not configured"):
        configured.read_webhook_secret()
    secret = tmp_path / "webhook"
    secret.write_text("whsec_" + "a" * 32)
    secret.chmod(0o644)
    monkeypatch.setenv("EISLEDGER_STRIPE_WEBHOOK_SECRET_FILE", str(secret))
    loaded = Settings.from_env().stripe_sandbox
    with pytest.raises(ValueError, match="private"):
        loaded.read_webhook_secret()
    secret.chmod(0o400)
    assert loaded.read_webhook_secret() == "whsec_" + "a" * 32
    monkeypatch.setenv("EISLEDGER_STRIPE_WEBHOOK_SECRET_FILE", "relative/path")
    with pytest.raises(ValueError, match="absolute"):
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


def test_verified_configuration_reports_checkout_and_webhook_readiness(configured):
    client = FakeStripe(configured)
    result = verify_sandbox(configured, client)
    assert result["status"] == "verified"
    assert len(client.calls) == 6  # account, four prices, portal
    assert result["checkout_implemented"] is True
    assert result["webhook_secret_configured"] is False


def test_wrong_account_stops_before_accessing_prices(configured):
    client = FakeStripe(configured)
    client.objects["/v1/account"]["id"] = "acct_unrelated"
    with pytest.raises(ValueError, match="different account"):
        verify_sandbox(configured, client)
    assert client.calls == ["/v1/account"]


@pytest.mark.parametrize("field,value", [
    ("livemode", True), ("unit_amount", 2500), ("currency", "usd"),
    ("product", "prod_unrelated"), ("active", False), ("tax_behavior", "inclusive"),
    ("type", "one_time"), ("unit_amount", "9900"),
])
def test_unapproved_subscription_price_is_rejected(configured, field, value):
    client = FakeStripe(configured)
    client.objects["/v1/prices/" + configured.prices["ledger_support"].price_id][field] = value
    with pytest.raises(ValueError, match="ledger_support"):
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


@pytest.mark.parametrize("mode", ["sandbox", "live"])
def test_selected_mode_validates_key_catalog_and_portal(configured, monkeypatch, mode):
    monkeypatch.setenv("EISLEDGER_STRIPE_MODE", mode)
    monkeypatch.setenv("EISLEDGER_SIMULATION_MODE", "0" if mode == "live" else "1")
    loaded = Settings.from_env().stripe_sandbox
    assert loaded.mode == mode
    prefix = "live" if mode == "live" else "test"
    loaded.secret_key_file.chmod(0o600)
    loaded.secret_key_file.write_text("rk_" + prefix + "_" + "0" * 48)
    assert loaded.read_key().startswith("rk_" + prefix + "_")
    assert verify_sandbox(loaded, FakeStripe(loaded))["mode"] == mode
    for endpoint in ["/v1/prices/" + loaded.prices["ledger_support"].price_id,
                     "/v1/billing_portal/configurations/" + loaded.portal_configuration_id]:
        wrong = FakeStripe(loaded)
        wrong.objects[endpoint]["livemode"] = not loaded.livemode
        with pytest.raises(ValueError):
            verify_sandbox(loaded, wrong)
    loaded.secret_key_file.write_text("sk_" + ("test" if mode == "live" else "live") + "_" + "1" * 48)
    with pytest.raises(ValueError, match=mode + " secret key"):
        loaded.read_key()


def test_unknown_modes_are_rejected(configured, monkeypatch):
    monkeypatch.setenv("EISLEDGER_STRIPE_MODE", "production")
    with pytest.raises(ValueError, match="disabled, sandbox or live"):
        Settings.from_env()
    with pytest.raises(ValueError, match="sandbox or live"):
        replace(configured, mode="production")


@pytest.mark.parametrize("mode", ["sandbox", "live"])
@pytest.mark.parametrize("response_mode", [False, True, None, 0, 1])
def test_billing_api_rejects_objects_outside_selected_mode(configured, monkeypatch, mode, response_mode):
    from eisledger.stripe_billing import StripeApi
    loaded = replace(configured, mode=mode)
    key = ("rk_live_" if loaded.livemode else "rk_test_") + "0" * 48
    loaded.secret_key_file.chmod(0o600)
    loaded.secret_key_file.write_text(key)
    def respond(request, timeout):
        assert request.get_header("Authorization") == "Bearer " + key
        return io.StringIO(json.dumps({"id": "sub_example", "livemode": response_mode}))
    monkeypatch.setattr("eisledger.stripe_billing.urlopen", respond)
    client = StripeApi(loaded)
    if response_mode is loaded.livemode:
        assert client.call("GET", "/v1/subscriptions/sub_example")["livemode"] is loaded.livemode
    else:
        with pytest.raises(ValueError, match="configured mode"):
            client.call("GET", "/v1/subscriptions/sub_example")


@pytest.mark.parametrize('mode', ['sandbox','live'])
@pytest.mark.parametrize('price_mode', [False,True])
def test_checkout_line_items_transport_checks_price_mode(configured, monkeypatch, mode, price_mode):
    from eisledger.stripe_billing import StripeApi
    loaded = replace(configured, mode=mode)
    loaded.secret_key_file.chmod(0o600)
    loaded.secret_key_file.write_text(('rk_live_' if loaded.livemode else 'rk_test_') + '0' * 48)
    payload = {'object':'list','data':[{'quantity':1,'price':{'id':'price_review','livemode':price_mode}}], 'has_more':False}
    monkeypatch.setattr('eisledger.stripe_billing.urlopen', lambda request, timeout: io.StringIO(json.dumps(payload)))
    api = StripeApi(loaded)
    if price_mode is loaded.livemode:
        assert api.call('GET','/v1/checkout/sessions/cs_example/line_items')['data'][0]['quantity'] == 1
    else:
        with pytest.raises(ValueError, match='configured mode'):
            api.call('GET','/v1/checkout/sessions/cs_example/line_items')
