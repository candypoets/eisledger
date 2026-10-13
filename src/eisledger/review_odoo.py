"""Tenant Odoo access for named reviewers: reads, audited edits, checks, refresh.

Odoo remains the ledger and the calculator. Checks only read native records and
native aggregates; they never recompute amounts. Edits run as the reviewer's own
Odoo user when it can be provisioned, so Odoo's chatter and tracking name them.
"""
from __future__ import annotations

import hashlib
import json
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable

from .odoo import OdooClient, OdooCredentials, OdooProvisioningError
from .util import utcnow

READ_METHODS = frozenset({"search_read", "read", "search_count", "read_group", "fields_get",
                          "name_search", "search", "default_get"})
# Infrastructure, not accounting: identities, module state, access rules and
# server configuration stay with the operator. Ledger models are not restricted.
DENIED_MODELS = frozenset({"res.users", "res.users.apikeys", "res.users.apikeys.description",
                           "res.groups", "ir.config_parameter", "ir.module.module",
                           "ir.module.module.dependency", "ir.model.access", "ir.rule", "ir.cron",
                           "ir.actions.server", "ir.mail_server", "fetchmail.server",
                           "base.module.upgrade", "base.module.uninstall", "ir.attachment.upload"})
EU_COUNTRIES = ("AT", "BE", "BG", "CY", "CZ", "DE", "DK", "EE", "ES", "FI", "FR", "GR", "HR", "HU",
                "IE", "IT", "LT", "LV", "MT", "NL", "PL", "PT", "RO", "SE", "SI", "SK")
MAX_ITEMS = 50
WORKBENCH_TIMEOUT = 300
MAX_OUTPUT = 512 * 1024


class ReviewOdooError(ValueError):
    pass


def _check_model_method(model: Any, method: Any) -> tuple[str, str]:
    if not isinstance(model, str) or not model or len(model) > 128 or not all(
            part.isidentifier() for part in model.replace(".", " ").split()):
        raise ReviewOdooError("invalid_model")
    if not isinstance(method, str) or not method.isidentifier() or method.startswith("_"):
        raise ReviewOdooError("invalid_method")
    if model in DENIED_MODELS or model.startswith("ir.module."):
        raise ReviewOdooError("model_reserved_for_operator")
    return model, method


class ReviewOdoo:
    def __init__(self, settings, provisioner, workspaces,
                 client_factory: Callable[[OdooCredentials], Any] = OdooClient):
        self.settings = settings
        self.provisioner = provisioner
        self.workspaces = workspaces
        self.client_factory = client_factory

    # -- identities -------------------------------------------------------
    def available(self) -> bool:
        return self.settings.odoo_provisioner == "live"

    def tenant_credentials(self, tenant: dict) -> OdooCredentials:
        if not self.available():
            raise ReviewOdooError("odoo_unavailable_in_mock_mode")
        return OdooCredentials.from_file(self.provisioner.secret_path(tenant["id"]),
                                         expected_tenant_id=tenant["id"],
                                         expected_database=tenant["odoo_database"])

    def reviewer_secret_path(self, tenant: dict, reviewer: dict) -> Path:
        return self.provisioner.secret_path(tenant["id"]).parent / "reviewers" / f"{reviewer['id']}.json"

    def credentials(self, tenant: dict, reviewer: dict) -> tuple[OdooCredentials, str]:
        """Return the reviewer's own Odoo user, provisioning it on first use.

        Falls back to the tenant agent identity (recorded as such) when Odoo
        refuses user management; Eisledger's audit still names the reviewer.
        """
        tenant_credentials = self.tenant_credentials(tenant)
        path = self.reviewer_secret_path(tenant, reviewer)
        if path.is_file():
            try:
                credentials = OdooCredentials.from_file(path, expected_tenant_id=tenant["id"],
                                                        expected_database=tenant["odoo_database"])
                self.client_factory(credentials).authenticate()
                return credentials, "reviewer"
            except Exception:
                pass
        try:
            credentials = self._provision_reviewer(tenant_credentials, reviewer, path)
            return credentials, "reviewer"
        except Exception:
            return tenant_credentials, "tenant_agent"

    def _provision_reviewer(self, tenant_credentials: OdooCredentials, reviewer: dict, path: Path):
        admin = self.client_factory(tenant_credentials)
        uid = admin.authenticate()
        agent = admin.execute_kw("res.users", "read", [[uid], ["groups_id", "company_id", "company_ids"]])[0]
        password = secrets.token_urlsafe(32)
        values = {"name": f"{reviewer['display_name']} (Eisledger review)", "login": reviewer["email"],
                  "email": reviewer["email"], "password": password, "active": True,
                  "groups_id": [(6, 0, agent["groups_id"])],
                  "company_id": agent["company_id"][0] if agent.get("company_id") else False,
                  "company_ids": [(6, 0, agent.get("company_ids") or [])]}
        existing = admin.execute_kw("res.users", "search", [[("login", "=", reviewer["email"])]],
                                    {"context": {"active_test": False}, "limit": 1})
        if existing:
            admin.execute_kw("res.users", "write", [existing, values])
        else:
            admin.execute_kw("res.users", "create", [values])
        credentials = OdooCredentials(tenant_id=tenant_credentials.tenant_id, url=tenant_credentials.url,
                                      database=tenant_credentials.database, username=reviewer["email"],
                                      password=password)
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=".reviewer-")
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            json.dump({"tenant_id": credentials.tenant_id, "url": credentials.url,
                       "database": credentials.database, "username": credentials.username,
                       "password": credentials.password}, stream)
        os.chmod(temporary, 0o600)
        os.replace(temporary, path)
        self.client_factory(credentials).authenticate()
        return credentials

    def client(self, tenant: dict, reviewer: dict) -> tuple[Any, str]:
        credentials, identity = self.credentials(tenant, reviewer)
        return self.client_factory(credentials), identity

    # -- generic access ---------------------------------------------------
    def read(self, tenant: dict, reviewer: dict, model: Any, method: Any, args: Any, kwargs: Any) -> Any:
        model, method = _check_model_method(model, method)
        if method not in READ_METHODS:
            raise ReviewOdooError("read_method_required")
        client, _ = self.client(tenant, reviewer)
        return self._call(client, model, method, args, kwargs)

    def execute(self, tenant: dict, reviewer: dict, model: Any, method: Any, args: Any, kwargs: Any):
        model, method = _check_model_method(model, method)
        client, identity = self.client(tenant, reviewer)
        return self._call(client, model, method, args, kwargs), identity

    @staticmethod
    def _call(client, model: str, method: str, args: Any, kwargs: Any) -> Any:
        if not isinstance(args, list) or (kwargs is not None and not isinstance(kwargs, dict)):
            raise ReviewOdooError("args_must_be_list_and_kwargs_object")
        try:
            return client.execute_kw(model, method, args, kwargs or {})
        except OdooProvisioningError as exc:
            raise ReviewOdooError(f"odoo_error: {str(exc)[:1500]}") from exc

    # -- workbench --------------------------------------------------------
    def workbench(self, tenant: dict, reviewer: dict, job_dir: Path, argv: list[str],
                  stdin: str | None) -> dict:
        """Run the agent's `eisledger-odoo` toolbox as the reviewer, with receipts."""
        if (not isinstance(argv, list) or not argv or len(argv) > 200
                or not all(isinstance(item, str) and len(item) <= 4000 for item in argv)):
            raise ReviewOdooError("invalid_argv")
        if argv[0].startswith("-") and argv[0] != "--pretty":
            raise ReviewOdooError("argv_must_start_with_a_subcommand")
        if stdin is not None and (not isinstance(stdin, str) or len(stdin) > 256 * 1024):
            raise ReviewOdooError("invalid_stdin")
        credentials, identity = self.credentials(tenant, reviewer)
        workspace = self.workspaces.workspace(tenant["id"])
        scratch = Path(tempfile.mkdtemp(prefix="review-workbench-"))
        try:
            secret = scratch / "odoo.json"
            secret.write_text(json.dumps({"tenant_id": credentials.tenant_id, "url": credentials.url,
                                          "database": credentials.database, "username": credentials.username,
                                          "password": credentials.password}), encoding="utf-8")
            secret.chmod(0o400)
            drop = {}
            if os.geteuid() == 0 and self.settings.workspace_uid is not None:
                for path in (scratch, secret):
                    os.chown(path, self.settings.workspace_uid, self.settings.workspace_gid or -1)
                drop = {"user": self.settings.workspace_uid, "group": self.settings.workspace_gid}
            environment = {"PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
                           "HOME": str(scratch), "LANG": "C.UTF-8",
                           "EISLEDGER_ODOO_SECRET": str(secret), "EISLEDGER_TENANT_ID": tenant["id"],
                           "EISLEDGER_ODOO_DATABASE": tenant["odoo_database"],
                           "EISLEDGER_JOB_DIR": str(job_dir), "EISLEDGER_WORKSPACE": str(workspace)}
            try:
                completed = subprocess.run(
                    [sys.executable, "-I", "-c", "from eisledger.odoo_cli import main; main()", *argv],
                    input=(stdin or "").encode(), capture_output=True, cwd=workspace, env=environment,
                    timeout=WORKBENCH_TIMEOUT, **drop)
            except subprocess.TimeoutExpired:
                raise ReviewOdooError("workbench_timeout")
        finally:
            shutil.rmtree(scratch, ignore_errors=True)
        stdout = completed.stdout.decode("utf-8", "replace")
        stderr = completed.stderr.decode("utf-8", "replace")
        record = {"argv": argv, "stdin_sha256": hashlib.sha256((stdin or "").encode()).hexdigest(),
                  "exit_code": completed.returncode, "odoo_identity": identity, "at": utcnow(),
                  "stdout": stdout, "stderr": stderr[-20000:]}
        calls = job_dir / "reviewer-calls"
        calls.mkdir(exist_ok=True)
        digest = hashlib.sha256(json.dumps(record, sort_keys=True).encode()).hexdigest()
        (calls / f"{digest}.json").write_text(json.dumps(record, ensure_ascii=False, indent=1) + "\n")
        self.workspaces._ownership(calls)
        return {"exit_code": completed.returncode, "odoo_identity": identity,
                "stdout": stdout[:MAX_OUTPUT], "stdout_truncated": len(stdout) > MAX_OUTPUT,
                "stderr": stderr[-8000:], "record": f"{calls.name}/{digest}.json"}

    # -- checks -----------------------------------------------------------
    def checks(self, tenant: dict, reviewer: dict, periods: list[tuple[str, str]]) -> dict:
        client, identity = self.client(tenant, reviewer)
        uid = client.authenticate() if hasattr(client, "authenticate") else None
        company = client.execute_kw("res.company", "search_read", [[]], {
            "fields": ["name", "currency_id", "country_id", "fiscalyear_lock_date", "tax_lock_date"], "limit": 1})
        company = company[0] if company else {}
        currency = (company.get("currency_id") or [False])[0]
        country = (company.get("country_id") or [False, ""])
        results = [{"check": "lock_dates", "status": "info",
                    "items": [{"fiscalyear_lock_date": company.get("fiscalyear_lock_date"),
                               "tax_lock_date": company.get("tax_lock_date")}]}]
        for date_from, date_to in periods:
            span = [("date", ">=", date_from), ("date", "<=", date_to)]
            period = {"date_from": date_from, "date_to": date_to}

            def check(name, call, attention=lambda rows: bool(rows)):
                try:
                    rows = call()
                except Exception as exc:  # A missing field/module is reported, not hidden.
                    results.append({"check": name, **period, "status": "unavailable", "error": str(exc)[:500]})
                    return
                rows = rows if isinstance(rows, list) else [rows]
                results.append({"check": name, **period, "status": "attention" if attention(rows) else "ok",
                                "count": len(rows), "items": rows[:MAX_ITEMS],
                                "truncated": len(rows) > MAX_ITEMS})

            moves = lambda domain, fields, limit=500: client.execute_kw(
                "account.move", "search_read", [domain], {"fields": fields, "limit": limit, "order": "date,id"})
            check("posted_balance_by_account", lambda: client.execute_kw(
                "account.move.line", "read_group",
                [[("parent_state", "=", "posted"), *span], ["debit:sum", "credit:sum", "balance:sum"], ["account_id"]],
                {"lazy": False}), attention=lambda rows: False)
            check("posted_total_unbalanced", lambda: [row for row in client.execute_kw(
                "account.move.line", "read_group",
                [[("parent_state", "=", "posted"), *span], ["debit:sum", "credit:sum", "balance:sum"], []],
                {"lazy": False}) if row.get("debit") != row.get("credit")])
            check("draft_entries", lambda: moves([("state", "=", "draft"), *span],
                  ["name", "move_type", "partner_id", "date", "ref", "amount_total", "currency_id"]))
            check("unreconciled_bank_lines", lambda: client.execute_kw(
                "account.bank.statement.line", "search_read", [[("is_reconciled", "=", False), *span]],
                {"fields": ["date", "payment_ref", "amount", "partner_id", "journal_id"], "limit": 500}))
            check("posted_bills_without_attachment", lambda: moves(
                [("move_type", "in", ["in_invoice", "in_refund"]), ("state", "=", "posted"),
                 ("message_main_attachment_id", "=", False), *span],
                ["name", "partner_id", "date", "ref", "amount_total"]))
            check("eu_customers_without_vat_number", lambda: moves(
                [("move_type", "in", ["out_invoice", "out_refund"]), ("state", "=", "posted"),
                 ("partner_id.country_id.code", "in", [code for code in EU_COUNTRIES if code != country[1]]),
                 ("partner_id.vat", "in", [False, ""]), *span],
                ["name", "partner_id", "date", "amount_untaxed", "fiscal_position_id"]))
            if currency:
                check("foreign_currency_drafts", lambda: moves(
                    [("state", "=", "draft"), ("currency_id", "!=", currency), *span],
                    ["name", "partner_id", "date", "currency_id", "amount_total", "amount_total_signed"]))
            check("open_items_due_by_period_end", lambda: moves(
                [("move_type", "in", ["out_invoice", "in_invoice", "out_refund", "in_refund"]),
                 ("state", "=", "posted"), ("payment_state", "in", ["not_paid", "partial"]),
                 ("invoice_date_due", "<=", date_to)],
                ["name", "move_type", "partner_id", "invoice_date_due", "amount_residual", "currency_id"]),
                attention=lambda rows: False)
        return {"odoo_identity": identity, "odoo_uid": uid, "company": company.get("name"), "results": results}

    # -- refresh ----------------------------------------------------------
    def refresh(self, tenant: dict, reviewer: dict, session_id: str) -> dict:
        """Regenerate native working drafts after reviewer edits (no model turn)."""
        from .report_refresh import refresh_reports
        client, identity = self.client(tenant, reviewer)
        workspace = self.workspaces.workspace(tenant["id"])
        result = {"filing_preparations": []}
        refreshed, _ = refresh_reports(client, workspace, session_id, result)
        return {"odoo_identity": identity, "refresh": refreshed,
                "filing_preparations": result["filing_preparations"]}
