"""Read-only Odoo workflow inspection. No matching, calculations or mutations."""
from __future__ import annotations


def _id(relation):
    return relation[0] if isinstance(relation, list) and relation else None


def _fields(client, model, required, optional=()):
    names = [*required, *optional]
    found = client.execute_kw(model, "fields_get", [names], {"attributes": ["type"]})
    missing = [name for name in required if name not in found]
    if missing:
        raise ValueError(f"Installed {model} lacks required fields: {', '.join(missing)}")
    return [name for name in names if name in found], [name for name in optional if name not in found]


def _company(client):
    required = ["name", "currency_id"]
    optional = ["account_journal_payment_debit_account_id", "account_journal_payment_credit_account_id"]
    fields, missing = _fields(client, "res.company", required, optional)
    companies = client.execute_kw("res.company", "search_read", [[]], {"fields": fields, "limit": 2})
    if len(companies) != 1:
        raise ValueError("Workflow inspection requires exactly one visible tenant company")
    return companies[0], missing


def bank_context(client, journal_id=None):
    """Expose actual bank/cash journal and payment-account configuration; choose none."""
    if journal_id is not None and (type(journal_id) is not int or journal_id <= 0):
        raise ValueError("Journal ID must be positive")
    company, company_missing = _company(client)
    fields, missing = _fields(client, "account.journal",
        ["name", "code", "type", "company_id", "currency_id", "default_account_id", "suspense_account_id"],
        ["inbound_payment_method_line_ids", "outbound_payment_method_line_ids"])
    domain = [["company_id", "=", company["id"]], ["type", "in", ["bank", "cash"]]]
    if journal_id is not None:
        domain.append(["id", "=", journal_id])
    journals = client.execute_kw("account.journal", "search_read", [domain], {"fields": fields, "order": "id"})
    if journal_id is not None and len(journals) != 1:
        raise ValueError("Requested journal is not an available bank/cash journal for this tenant")
    for journal in journals:
        if journal.get("type") not in ("bank", "cash") or _id(journal.get("company_id")) != company["id"]:
            raise ValueError("Journal response disagrees with the tenant bank/cash scope")
    methods = []
    method_missing = []
    method_ids = sorted({value for journal in journals for field in (
        "inbound_payment_method_line_ids", "outbound_payment_method_line_ids") for value in journal.get(field, [])})
    if method_ids:
        fields, method_missing = _fields(client, "account.payment.method.line",
            ["name", "journal_id", "payment_account_id"], ["payment_type", "code"])
        methods = client.execute_kw("account.payment.method.line", "read", [method_ids, fields], {})
        if {row["id"] for row in methods} != set(method_ids):
            raise ValueError("Payment-method read did not return the requested records")
        if any(_id(row.get("journal_id")) not in {j["id"] for j in journals} for row in methods):
            raise ValueError("Payment method is outside the selected journal scope")
    for journal in journals:
        journal["effective_currency_id"] = journal.get("currency_id") or company["currency_id"]
        journal["configuration_gaps"] = [field for field in ("default_account_id", "suspense_account_id")
                                         if not journal.get(field)]
    return {"company": company, "journals": journals, "payment_method_lines": methods,
            "missing_optional_fields": {"res.company": company_missing, "account.journal": missing,
                                        "account.payment.method.line": method_missing},
            "selected_journal_id": None,
            "note": "Choose from source bank/currency evidence; no journal, account or matching decision is made."}


def reconciliation_check(client, ids):
    """Inspect one proposed group; never reconcile, infer a match or net amounts."""
    if len(ids) < 2 or any(type(value) is not int or value <= 0 for value in ids) or len(set(ids)) != len(ids):
        raise ValueError("Supply at least two distinct positive journal-item IDs")
    company, _ = _company(client)
    fields, _ = _fields(client, "account.move.line", ["move_id", "account_id", "company_id", "partner_id",
        "currency_id", "parent_state", "reconciled", "amount_residual", "amount_residual_currency"])
    lines = client.execute_kw("account.move.line", "read", [ids, fields], {})
    if {row["id"] for row in lines} != set(ids):
        raise ValueError("Journal-item read did not return every requested record")
    if any(_id(line.get("company_id")) != company["id"] for line in lines):
        raise ValueError("Journal items are outside the tenant company")
    account_ids = sorted({_id(line.get("account_id")) for line in lines if _id(line.get("account_id"))})
    fields, _ = _fields(client, "account.account", ["name", "code", "company_id", "reconcile", "account_type", "deprecated"])
    accounts = client.execute_kw("account.account", "read", [account_ids, fields], {}) if account_ids else []
    if {row["id"] for row in accounts} != set(account_ids):
        raise ValueError("Account read did not return every requested record")
    if any(_id(account.get("company_id")) != company["id"] for account in accounts):
        raise ValueError("Account response is outside the tenant company")
    blockers = []
    if len(account_ids) != 1 or any(not _id(line.get("account_id")) for line in lines):
        blockers.append("different_or_missing_accounts")
    if any(line.get("parent_state") != "posted" for line in lines):
        blockers.append("unposted_items")
    if any(line.get("reconciled") for line in lines):
        blockers.append("already_reconciled_items")
    # Odoo also permits reconciliation on liquidity/credit-card accounts.
    if any(not account.get("reconcile") and account.get("account_type") not in
           ("asset_cash", "liability_credit_card") for account in accounts):
        blockers.append("account_not_reconcilable")
    return {"lines": lines, "accounts": accounts, "blockers": blockers,
            "different_partners": len({_id(line.get("partner_id")) for line in lines}) > 1,
            "different_currencies": len({_id(line.get("currency_id")) for line in lines}) > 1,
            "business_match_verified": False,
            "note": "Structural observation only; prove the source match. Odoo decides and calculates reconciliation."}
