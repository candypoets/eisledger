"""Server-side Stripe mode configuration and a read-only Stripe connection check.

The check verifies the account, the single approved catalog price and the Customer
Portal configuration. Checkout and webhooks live in `stripe_billing.py`.
"""
from __future__ import annotations

import json
import os
import re
import stat
from dataclasses import dataclass, field
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


@dataclass(frozen=True)
class SandboxPrice:
    price_id: str
    product_id: str
    unit_amount: int
    recurring: bool = False


# Commercial constants describe service prices, not accounting calculations.
# Landing-page prices confirmed by the user on 8 October 2026. Service packages
# cover the selected year or payroll month; no second fee for covered reviews.
SERVICES = {
    "ledger_support": ("LEDGER_SUPPORT", 9900, True),
    "year_end": ("YEAR_END", 20000, False),
    "tva_annual": ("TVA_ANNUAL", 10000, False),
    "payroll_employee_month": ("PAYROLL_EMPLOYEE_MONTH", 1500, False),
}


@dataclass(frozen=True)
class StripeSandboxSettings:
    account_id: str
    portal_configuration_id: str
    prices: dict[str, SandboxPrice]
    secret_key_file: Path = field(repr=False)
    webhook_secret_file: Path | None = field(default=None, repr=False)

    # Keep the existing class/import name compatible with deployed adapters.
    mode: str = "sandbox"

    def __post_init__(self):
        if self.mode not in {"sandbox", "live"}:
            raise ValueError("Stripe mode must be sandbox or live")

    @property
    def livemode(self) -> bool:
        return self.mode == "live"

    @classmethod
    def from_env(cls, *, simulation_mode: bool) -> StripeSandboxSettings | None:
        mode = os.getenv("EISLEDGER_STRIPE_MODE", "disabled")
        if mode == "disabled":
            return None
        if mode not in {"sandbox", "live"}:
            raise ValueError("EISLEDGER_STRIPE_MODE supports only disabled, sandbox or live")
        if mode == "live" and simulation_mode:
            raise ValueError("Stripe live mode cannot be enabled in simulation mode")
        # Sandbox payments grant real entitlements in a non-simulation process: a
        # test card then gives that tenant a free subscription. Allowed only as an
        # explicit beta decision, never implied by sandbox mode alone.
        if mode == "sandbox" and not simulation_mode and os.getenv("EISLEDGER_STRIPE_SANDBOX_REAL_TENANTS", "0") != "1":
            raise ValueError("Stripe sandbox requires EISLEDGER_SIMULATION_MODE=1, or "
                             "EISLEDGER_STRIPE_SANDBOX_REAL_TENANTS=1 for a free beta")

        def required(suffix: str, prefix: str | None = None) -> str:
            name = "EISLEDGER_STRIPE_" + suffix
            value = os.getenv(name, "")
            if not value:
                raise ValueError(f"{name} is required in Stripe mode")
            if prefix and not re.fullmatch(prefix + r"_[A-Za-z0-9]+", value):
                raise ValueError(f"{name} must contain a valid {prefix} ID")
            return value

        prices = {
            service: SandboxPrice(
                required("PRICE_" + suffix, "price"),
                required("PRODUCT_" + suffix, "prod"),
                amount, recurring,
            )
            for service, (suffix, amount, recurring) in SERVICES.items()
            if service == "ledger_support" or os.getenv("EISLEDGER_STRIPE_PRICE_" + suffix)
            or os.getenv("EISLEDGER_STRIPE_PRODUCT_" + suffix)
        }
        if len({p.price_id for p in prices.values()}) != len(prices):
            raise ValueError("Stripe service Price IDs must be distinct")
        key_file = Path(required("SECRET_KEY_FILE"))
        if not key_file.is_absolute():
            raise ValueError("Stripe secret file must use an absolute server-side path")
        webhook = os.getenv("EISLEDGER_STRIPE_WEBHOOK_SECRET_FILE", "")
        webhook_file = Path(webhook) if webhook else None
        if webhook_file is not None and not webhook_file.is_absolute():
            raise ValueError("Stripe webhook secret file must use an absolute server-side path")
        return cls(required("ACCOUNT_ID", "acct"),
                   required("PORTAL_CONFIGURATION_ID", "bpc"), prices, key_file, webhook_file, mode=mode)

    def read_key(self) -> str:
        key = _private_secret(self.secret_key_file, "Stripe secret file")
        prefix = "live" if self.livemode else "test"
        if not re.fullmatch(rf"(?:sk|rk)_{prefix}_[A-Za-z0-9]{{40,}}", key):
            raise ValueError(f"Only a complete Stripe {self.mode} secret key is accepted")
        return key

    def read_webhook_secret(self) -> str:
        if self.webhook_secret_file is None:
            raise ValueError("Stripe webhook secret is not configured")
        secret = _private_secret(self.webhook_secret_file, "Stripe webhook secret file")
        if not re.fullmatch(r"whsec_[A-Za-z0-9+/=]{20,}", secret):
            raise ValueError("Stripe webhook signing secret is malformed")
        return secret


def _private_secret(path: Path, label: str) -> str:
    try:
        with path.open("r") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077:
                raise ValueError(label.replace(" file", "") + " file must be a private regular file")
            return stream.read(4097).strip()
    except OSError:
        raise ValueError(label + " is unavailable") from None


class StripeReadOnlyClient:
    def __init__(self, settings: StripeSandboxSettings):
        self._key = settings.read_key()

    def retrieve(self, path: str) -> dict:
        # Only predetermined read endpoints are permitted by this connection check.
        if not re.fullmatch(
            r"/v1/(?:account|prices/price_[A-Za-z0-9]+|billing_portal/configurations/bpc_[A-Za-z0-9]+)",
            path,
        ):
            raise ValueError("Unsupported Stripe connection-check endpoint")
        request = Request("https://api.stripe.com" + path,
                          headers={"Authorization": "Bearer " + self._key}, method="GET")
        try:
            with urlopen(request, timeout=15) as response:
                payload = json.load(response)
        except HTTPError as exc:
            raise ValueError(f"Stripe read failed (HTTP {exc.code})") from None
        except (URLError, TimeoutError, OSError, ValueError):
            raise ValueError("Stripe read could not complete") from None
        if not isinstance(payload, dict):
            raise ValueError("Stripe returned an invalid response")
        return payload


def verify_sandbox(settings: StripeSandboxSettings, client=None) -> dict:
    client = client or StripeReadOnlyClient(settings)
    account = client.retrieve("/v1/account")
    if account.get("id") != settings.account_id:
        raise ValueError("Stripe credential belongs to a different account or sandbox")
    for service, expected in settings.prices.items():
        price = client.retrieve("/v1/prices/" + expected.price_id)
        checks = {
            "id": expected.price_id, "product": expected.product_id,
            "currency": "eur", "unit_amount": expected.unit_amount,
            "active": True, "livemode": settings.livemode, "tax_behavior": "exclusive",
            "type": "recurring" if expected.recurring else "one_time",
        }
        if any(price.get(k) != v or type(price.get(k)) is not type(v)
               for k, v in checks.items()):
            raise ValueError(f"Stripe price does not match approved {service} configuration")
        recurring = price.get("recurring")
        if expected.recurring:
            if not isinstance(recurring, dict) or recurring.get("interval") != "year" or recurring.get("interval_count") != 1:
                raise ValueError("Ledger support must recur once per year")
        elif recurring is not None:
            raise ValueError(f"{service} must be a one-time purchase")
    portal = client.retrieve("/v1/billing_portal/configurations/" + settings.portal_configuration_id)
    features = portal.get("features", {})
    if (portal.get("id") != settings.portal_configuration_id
            or portal.get("active") is not True or portal.get("livemode") is not settings.livemode
            or features.get("invoice_history", {}).get("enabled") is not True
            or features.get("payment_method_update", {}).get("enabled") is not True
            or features.get("subscription_cancel", {}).get("enabled") is not True
            or features.get("subscription_cancel", {}).get("mode") != "at_period_end"
            or features.get("subscription_update", {}).get("enabled") is not False):
        raise ValueError("Stripe portal does not match the approved configuration")
    return {"status": "verified", "mode": settings.mode, "account_id": settings.account_id,
            "services": list(settings.prices), "portal_configuration_id": settings.portal_configuration_id,
            "checkout_implemented": True,
            "webhook_secret_configured": settings.webhook_secret_file is not None}


def main() -> int:
    from .config import Settings
    try:
        configured = Settings.from_env().stripe_sandbox
        if configured is None:
            raise ValueError("Stripe is disabled in this process")
        result = verify_sandbox(configured)
    except ValueError as exc:
        print(json.dumps({"status": "not_ready", "reason": str(exc)}))
        return 1
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
