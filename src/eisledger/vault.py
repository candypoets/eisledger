from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import secrets
import tempfile
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Protocol

from .config import Settings
from .odoo import OdooClient, OdooCredentials
from .store import Store
from .util import new_id, safe_component, utcnow
from .workspace import WorkspaceManager

MAX_VAULT_DOCUMENT_BYTES = 25 * 1024 * 1024
MAX_VAULT_DOCUMENTS = 500
MAX_VAULT_DOCUMENT_TOTAL_BYTES = 100 * 1024 * 1024
VAULT_DOCUMENT_TYPES = {
    ".csv": "text/csv; charset=utf-8",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".json": "application/json",
    ".md": "text/markdown; charset=utf-8",
    ".ods": "application/vnd.oasis.opendocument.spreadsheet",
    ".pdf": "application/pdf",
    ".txt": "text/plain; charset=utf-8",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".xml": "application/xml",
    ".zip": "application/zip",
}


def _hash_secret(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _write_atomic(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(temporary, 0o644)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


class LedgerProjectionSource(Protocol):
    def read(self, tenant: dict[str, Any]) -> dict[str, Any]: ...


class MockLedgerProjectionSource:
    def read(self, tenant: dict[str, Any]) -> dict[str, Any]:
        return {"accounts": [], "entries": [], "source": "mock"}


class OdooLedgerProjectionSource:
    """Read-only, tenant-bound Odoo extraction used only by the orchestrator."""

    def __init__(self, settings: Settings):
        self.settings = settings

    def read(self, tenant: dict[str, Any]) -> dict[str, Any]:
        credentials = OdooCredentials.from_file(
            self.settings.data_root
            / "secrets"
            / "tenants"
            / tenant["id"]
            / "odoo.json",
            expected_tenant_id=tenant["id"],
            expected_database=tenant["odoo_database"],
        )
        client = OdooClient(credentials)
        account_count = client.execute_kw("account.account", "search_count", [[]])
        if account_count > 10000:
            raise ValueError("Ledger account projection exceeds the safe bound")
        accounts = client.execute_kw(
            "account.account",
            "search_read",
            [[]],
            {
                "fields": ["code", "name", "account_type"],
                "order": "code,id",
                "limit": 10000,
            },
        )
        domain = [["parent_state", "=", "posted"]]
        entry_count = client.execute_kw("account.move.line", "search_count", [domain])
        if entry_count > 100000:
            raise ValueError("Grand-livre projection exceeds the safe bound")
        entries = client.execute_kw(
            "account.move.line",
            "search_read",
            [domain],
            {
                "fields": [
                    "date",
                    "move_name",
                    "account_id",
                    "partner_id",
                    "name",
                    "debit",
                    "credit",
                    "balance",
                    "currency_id",
                ],
                "order": "date,id",
                "limit": 100000,
            },
        )
        return {"accounts": accounts, "entries": entries, "source": "odoo"}


class VaultProjectionBuilder:
    def __init__(
        self,
        settings: Settings,
        store: Store,
        source: LedgerProjectionSource | None = None,
    ):
        self.settings = settings
        self.store = store
        self.source = source or (
            OdooLedgerProjectionSource(settings)
            if settings.odoo_provisioner == "live"
            else MockLedgerProjectionSource()
        )

    def publish(self, tenant: dict[str, Any], subject: dict[str, Any]) -> str:
        version_id = new_id("vprj")
        latest_job = self.store.latest_job_for_tenant(tenant["id"])
        source_state = json.dumps(
            {
                "job_id": latest_job["id"] if latest_job else None,
                "job_status": latest_job["status"] if latest_job else None,
            },
            sort_keys=True,
        )
        self.store.create_vault_projection(
            {
                "id": version_id,
                "subject_id": subject["id"],
                "tenant_id": tenant["id"],
                "source_state": source_state,
                "created_at": utcnow(),
            }
        )
        try:
            ledger = self.source.read(tenant)
            documents, document_payloads, document_downloads = self._documents(tenant)
            payloads = self._payloads(tenant, latest_job, ledger, documents)
            accounts_manifest = payloads.pop("_accounts_manifest")
            payloads.update(document_payloads)
            root = (
                self.settings.resolved_vault_public_root
                / "subjects"
                / subject["id"]
                / "versions"
                / version_id
            )
            for relative, content in payloads.items():
                _write_atomic(root / relative, content)
            manifest = {
                "version": 2,
                "subject": subject["id"],
                "projection": version_id,
                "created_at": utcnow(),
                "views": {
                    "index": "index.json",
                    "grand_livre": "grand-livre.json",
                    "documents": "documents.json",
                    "tva": "tva.json",
                    "year_end": "year-end.json",
                },
                "accounts": accounts_manifest,
                "downloads": {
                    "grand-livre-csv": {
                        "path": "downloads/grand-livre.csv",
                        "filename": "grand-livre.csv",
                        "content_type": "text/csv; charset=utf-8",
                    },
                    **document_downloads,
                },
            }
            manifest_bytes = json.dumps(manifest, sort_keys=True).encode("utf-8")
            _write_atomic(root / "manifest.json", manifest_bytes)
            pointer = json.dumps(
                {"version": version_id, "manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest()},
                sort_keys=True,
            ).encode("utf-8")
            _write_atomic(root.parent.parent / "current.json", pointer)
            self.store.finish_vault_projection(
                version_id, hashlib.sha256(manifest_bytes).hexdigest(), utcnow()
            )
            return version_id
        except Exception as exc:
            self.store.fail_vault_projection(version_id, f"{type(exc).__name__}: refresh failed")
            raise

    def _documents(
        self, tenant: dict[str, Any]
    ) -> tuple[list[dict[str, Any]], dict[str, bytes], dict[str, dict[str, Any]]]:
        publication_root = (
            self.settings.data_root
            / "tenants"
            / tenant["id"]
            / "workspace"
            / "reports"
            / "vault"
        )
        if not publication_root.is_dir():
            return [], {}, {}
        resolved_root = publication_root.resolve()
        documents: list[dict[str, Any]] = []
        payloads: dict[str, bytes] = {}
        downloads: dict[str, dict[str, Any]] = {}
        total_bytes = 0
        for source in sorted(publication_root.rglob("*")):
            relative = source.relative_to(publication_root)
            if any(part.startswith(".") for part in relative.parts):
                continue
            if source.is_symlink() or not source.is_file():
                continue
            resolved = source.resolve()
            if resolved_root not in resolved.parents:
                continue
            content_type = VAULT_DOCUMENT_TYPES.get(source.suffix.lower())
            if content_type is None:
                continue
            size = source.stat().st_size
            if size > MAX_VAULT_DOCUMENT_BYTES:
                continue
            content = source.read_bytes()
            if len(content) > MAX_VAULT_DOCUMENT_BYTES:
                continue
            if len(documents) >= MAX_VAULT_DOCUMENTS:
                raise ValueError("Vault publication exceeds the document count bound")
            total_bytes += len(content)
            if total_bytes > MAX_VAULT_DOCUMENT_TOTAL_BYTES:
                raise ValueError("Vault publication exceeds the total size bound")
            handle = "doc_" + secrets.token_hex(12)
            filename = safe_component(source.name, f"document{source.suffix.lower()}")
            category = self._document_category(relative)
            digest = hashlib.sha256(content).hexdigest()
            item = {
                "handle": handle,
                "title": source.stem.replace("_", " ").replace("-", " ").strip()
                or "Document",
                "filename": filename,
                "category": category,
                "size": size,
                "sha256": digest,
                "content_type": content_type,
            }
            documents.append(item)
            projected_path = f"documents/{handle}{source.suffix.lower()}"
            payloads[projected_path] = content
            downloads[handle] = {
                "path": projected_path,
                "filename": filename,
                "content_type": content_type,
                "sha256": digest,
            }
        return documents, payloads, downloads

    @staticmethod
    def _document_category(relative: Path) -> str:
        if len(relative.parts) > 1:
            category = relative.parts[0].lower().replace("_", "-")
            if category == "tva":
                return "tva"
            if category == "year-end":
                return "year_end"
        return "other"

    @staticmethod
    def _payloads(
        tenant: dict[str, Any],
        latest_job: dict[str, Any] | None,
        ledger: dict[str, Any],
        documents: list[dict[str, Any]],
    ) -> dict[str, Any]:
        account_by_id: dict[int, dict[str, Any]] = {}
        accounts_manifest: dict[str, str] = {}
        account_entries: dict[str, list[dict[str, Any]]] = {}
        for account in ledger.get("accounts", []):
            handle = "acc_" + secrets.token_hex(12)
            normalized = {
                "handle": handle,
                "code": str(account.get("code") or ""),
                "name": str(account.get("name") or ""),
                "type": str(account.get("account_type") or ""),
            }
            account_by_id[int(account["id"])] = normalized
            accounts_manifest[handle] = f"accounts/{handle}.json"
            account_entries[handle] = []
        entries: list[dict[str, Any]] = []
        for row in ledger.get("entries", []):
            account_value = row.get("account_id") or [None, None]
            account = account_by_id.get(int(account_value[0])) if account_value[0] else None
            partner = row.get("partner_id") or [None, None]
            currency = row.get("currency_id") or [None, None]
            item = {
                "date": row.get("date"),
                "move": row.get("move_name") or "",
                "account": account["handle"] if account else None,
                "account_code": account["code"] if account else "",
                "account_name": account["name"] if account else str(account_value[1] or ""),
                "partner": str(partner[1] or ""),
                "label": str(row.get("name") or ""),
                "debit": row.get("debit", 0),
                "credit": row.get("credit", 0),
                "balance": row.get("balance", 0),
                "currency": str(currency[1] or ""),
            }
            entries.append(item)
            if account:
                account_entries[account["handle"]].append(item)
        generated_at = utcnow()
        tva_documents = [item for item in documents if item["category"] == "tva"]
        year_end_documents = [
            item for item in documents if item["category"] == "year_end"
        ]
        index = {
            "company": tenant.get("legal_name") or "Your Eisledger workspace",
            "accounting_status": tenant["status"],
            "last_job_status": latest_job["status"] if latest_job else None,
            "generated_at": generated_at,
            "sections": {
                "grand_livre": "available",
                "documents": "available" if documents else "not_available",
                "tva": "available" if tva_documents else "not_available",
                "year_end": "available" if year_end_documents else "not_available",
            },
            "guidance": "To request any accounting action, email Eisledger.",
        }
        payloads: dict[str, Any] = {
            "index.json": json.dumps(index, sort_keys=True).encode("utf-8"),
            "grand-livre.json": json.dumps(
                {
                    "generated_at": generated_at,
                    "accounts": sorted(account_by_id.values(), key=lambda item: item["code"]),
                    "entries": entries,
                },
                sort_keys=True,
            ).encode("utf-8"),
            "documents.json": json.dumps(
                {"generated_at": generated_at, "documents": documents}, sort_keys=True
            ).encode("utf-8"),
            "tva.json": json.dumps(
                {
                    "generated_at": generated_at,
                    "status": "available" if tva_documents else "not_available",
                    "documents": tva_documents,
                },
                sort_keys=True,
            ).encode("utf-8"),
            "year-end.json": json.dumps(
                {
                    "generated_at": generated_at,
                    "status": "available" if year_end_documents else "not_available",
                    "documents": year_end_documents,
                },
                sort_keys=True,
            ).encode("utf-8"),
            "_accounts_manifest": accounts_manifest,
        }
        for handle, rows in account_entries.items():
            account = next(value for value in account_by_id.values() if value["handle"] == handle)
            payloads[f"accounts/{handle}.json"] = json.dumps(
                {"account": account, "entries": rows}, sort_keys=True
            ).encode("utf-8")
        stream = io.StringIO(newline="")
        writer = csv.DictWriter(
            stream,
            fieldnames=[
                "date", "move", "account_code", "account_name", "partner",
                "label", "debit", "credit", "balance", "currency",
            ],
            extrasaction="ignore",
        )
        writer.writeheader()
        writer.writerows(entries)
        payloads["downloads/grand-livre.csv"] = stream.getvalue().encode("utf-8")
        return payloads


class VaultService:
    def __init__(
        self,
        settings: Settings,
        store: Store,
        workspaces: WorkspaceManager,
        projection_builder: VaultProjectionBuilder | None = None,
    ):
        self.settings = settings
        self.store = store
        self.workspaces = workspaces
        self.projections = projection_builder or VaultProjectionBuilder(settings, store)
        self.delivery_notifier: Any = None
        self._lock = threading.RLock()

    def after_job(self, tenant: dict[str, Any]) -> None:
        if not self.settings.vault_enabled:
            return
        with self._lock:
            subject = self._subject(tenant["id"])
            self.projections.publish(tenant, subject)
            recipient = self.store.verified_routing_email_for_tenant(tenant["id"])
            if recipient and not self.store.has_vault_magic_link(tenant["id"]):
                self._issue(subject, recipient)

    def inspect_link(self, token: str) -> dict[str, Any]:
        if len(token) > 512:
            return {"state": "invalid"}
        with self._lock:
            link = self.store.get_vault_magic_link_by_hash(_hash_secret(token))
            if not link:
                return {"state": "invalid"}
            now = datetime.now(UTC)
            state = link["status"]
            if state == "active" and now >= datetime.fromisoformat(link["expires_at"]):
                state = "expired"
            purpose = "redeem" if state == "active" else "resend"
            grant = secrets.token_urlsafe(32)
            self.store.create_vault_access_grant(
                {
                    "id": new_id("vgr"),
                    "link_id": link["id"],
                    "grant_hash": _hash_secret(grant),
                    "purpose": purpose,
                    "created_at": now.isoformat(),
                    "expires_at": (now + timedelta(minutes=self.settings.vault_grant_minutes)).isoformat(),
                }
            )
            return {
                "state": state,
                "grant": grant,
                "grant_max_age": self.settings.vault_grant_minutes * 60,
            }

    def exchange_grant(self, grant: str) -> dict[str, str] | None:
        now = datetime.now(UTC)
        session = secrets.token_urlsafe(32)
        row = self.store.get_active_vault_grant(_hash_secret(grant), "redeem", now.isoformat())
        if not row:
            return None
        values = {
            "id": new_id("vses"),
            "subject_id": row["subject_id"],
            "tenant_id": row["tenant_id"],
            "routing_email": row["routing_email"],
            "link_id": row["link_id"],
            "session_hash": _hash_secret(session),
            "created_at": now.isoformat(),
            "expires_at": (now + timedelta(hours=self.settings.vault_session_hours)).isoformat(),
            "last_seen_at": now.isoformat(),
        }
        if not self.store.exchange_vault_grant(_hash_secret(grant), now.isoformat(), values):
            return None
        self.store.audit("vault.link_redeemed", {"session_id": values["id"]}, row["tenant_id"])
        return {
            "session": session,
            "session_max_age": str(self.settings.vault_session_hours * 3600),
        }

    def resend(self, grant: str | None) -> bool:
        if not grant:
            return False
        with self._lock:
            now = datetime.now(UTC)
            row = self.store.get_active_vault_grant(_hash_secret(grant), "resend", now.isoformat())
            if not row:
                return False
            latest = self.store.latest_vault_magic_link_for_email(row["routing_email"])
            if (
                latest
                and latest["id"] != row["link_id"]
                and now
                < datetime.fromisoformat(latest["issued_at"])
                + timedelta(seconds=self.settings.vault_resend_cooldown_seconds)
            ):
                return False
            if self.store.tenant_for_routing_email(row["routing_email"]) is None:
                return False
            subject = self.store.get_vault_subject_by_tenant(row["tenant_id"])
            if subject is None:
                return False
            self._issue(subject, row["routing_email"])
            self.store.mark_vault_grant_used(row["id"], now.isoformat())
            return True

    def validate_session(self, session: str) -> dict[str, Any] | None:
        if not session or len(session) > 512:
            return None
        row = self.store.validate_vault_session(_hash_secret(session), utcnow())
        if not row:
            return None
        return {"subject_id": row["subject_id"]}

    def end_session(self, session: str) -> None:
        if session:
            self.store.revoke_vault_session(_hash_secret(session), utcnow())

    def _subject(self, tenant_id: str) -> dict[str, Any]:
        existing = self.store.get_vault_subject_by_tenant(tenant_id)
        if existing:
            return existing
        return self.store.ensure_vault_subject(new_id("vsub"), tenant_id, utcnow())

    def _issue(self, subject: dict[str, Any], recipient: str) -> None:
        now = datetime.now(UTC)
        token = secrets.token_urlsafe(32)
        link_id = new_id("vlnk")
        outbound_id = new_id("vmail")
        sender = self.settings.mail_sender or "books@eisledger.invalid"
        domain = sender.rsplit("@", 1)[-1]
        message_id = f"<vault-{secrets.token_hex(24)}@{domain}>"
        url = f"{self.settings.vault_base_url}/v/{token}"
        raw_path = self.workspaces.write_vault_outbound(
            outbound_id,
            sender,
            recipient,
            "Your Eisledger vault link",
            (
                "Your read-only Eisledger vault is ready:\n\n"
                f"{url}\n\n"
                f"This link expires in {self.settings.vault_magic_link_minutes} minutes. "
                "Accounting requests and actions must still be sent by email."
            ),
            message_id,
        )
        self.store.create_vault_link_bundle(
            {
                "id": link_id,
                "subject_id": subject["id"],
                "tenant_id": subject["tenant_id"],
                "routing_email": recipient,
                "token_hash": _hash_secret(token),
                "outbound_id": outbound_id,
                "issued_at": now.isoformat(),
                "expires_at": (now + timedelta(minutes=self.settings.vault_magic_link_minutes)).isoformat(),
            },
            {
                "id": outbound_id,
                "link_id": link_id,
                "tenant_id": subject["tenant_id"],
                "recipient": recipient,
                "external_message_id": message_id,
                "raw_path": raw_path,
                "created_at": now.isoformat(),
            },
        )
        self.store.audit("vault.link_issued", {"outbound_id": outbound_id}, subject["tenant_id"])
        if self.delivery_notifier is not None:
            self.delivery_notifier()
