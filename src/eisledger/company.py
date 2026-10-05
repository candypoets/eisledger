"""Company-field ownership shared by client-facing views.

Workspace fields are evidence-backed intake facts. Installed Odoo company fields
own configured accounting identity; an explicitly empty Odoo value stays empty.
SQLite legal_name is an enrollment label, used only before a profile has a name.
"""
from pathlib import Path
import json

PROFILE_FIELDS = (
    "legal_name", "rcs_number", "vat_number", "registered_address",
    "fiscal_year_end", "vat_filing_frequency",
)
ODOO_COMPANY_FIELDS = (
    "name", "vat", "company_registry", "street", "street2", "zip", "city", "country_id",
    "fiscalyear_last_day", "fiscalyear_last_month", "l10n_lu_vat_filing_regime",
)


def intake_profile(workspace: Path, tenant: dict) -> dict:
    path = workspace / "company/profile.json"
    value = {}
    try:
        if not any(p.is_symlink() for p in (workspace, path.parent, path)) and path.stat().st_size <= 64 * 1024:
            loaded = json.loads(path.read_bytes())
            if isinstance(loaded, dict):
                value = loaded
    except (OSError, ValueError):
        pass
    profile = {field: value.get(field)[:500] if isinstance(value.get(field), str) else None
               for field in PROFILE_FIELDS}
    profile["legal_name"] = profile["legal_name"] or tenant.get("legal_name") or "Your Eisledger workspace"
    profile["vat_filing_frequency"] = None
    return profile


def company_profile(workspace: Path, tenant: dict, ledger: dict) -> dict:
    profile = intake_profile(workspace, tenant)
    if ledger.get("source") != "odoo":
        return profile
    companies = ledger.get("companies", [])
    if len(companies) != 1:
        raise ValueError("Company profile requires exactly one tenant Odoo company")
    company = companies[0]
    regime = company.get("l10n_lu_vat_filing_regime")
    profile["vat_filing_frequency"] = {
        "unknown": "Needs confirmation", "annual_only": "Annual only",
        "quarterly": "Quarterly with annual return", "monthly": "Monthly with annual return",
    }.get(regime, "Needs confirmation")
    available = set(ledger.get("company_fields", company))
    for public, internal in (("legal_name", "name"), ("vat_number", "vat"),
                             ("rcs_number", "company_registry")):
        if internal in available:
            value = company.get(internal)
            profile[public] = value[:500] if isinstance(value, str) and value.strip() else None
    if {"street", "zip", "city"} <= available:
        country = company.get("country_id")
        parts = [company.get("street"), company.get("street2"),
                 " ".join(str(company.get(k) or "") for k in ("zip", "city")).strip(),
                 country[1] if isinstance(country, (list, tuple)) and len(country) == 2 else None]
        # A country alone is not a registered address. Keep that configuration
        # gap visible rather than presenting "Luxembourg" as a complete office.
        has_address = any(isinstance(p, str) and p.strip() for p in parts[:-1])
        profile["registered_address"] = (", ".join(p for p in parts if isinstance(p, str) and p.strip())[:500]
                                         if has_address else None)
    if {"fiscalyear_last_day", "fiscalyear_last_month"} <= available:
        day, month = company.get("fiscalyear_last_day"), company.get("fiscalyear_last_month")
        try:
            from datetime import date
            end = date(2000, int(month), int(day))
            profile["fiscal_year_end"] = end.strftime("%m-%d")
        except (TypeError, ValueError):
            profile["fiscal_year_end"] = None
    return profile
