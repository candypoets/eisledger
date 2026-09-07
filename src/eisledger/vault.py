from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import re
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
from .vault_payroll import (
    MockPayrollProjectionSource,
    OdooPayrollProjectionSource,
    PayrollProjectionSource,
    build_payroll_view,
)
from .vault_summary import (
    build_financial_summary,
    read_summary_metadata,
    read_summary_policy,
)
from .workspace import WorkspaceManager
from .contributors import ContributorManager

MAX_VAULT_DOCUMENT_BYTES = 25 * 1024 * 1024
MAX_VAULT_DOCUMENTS = 500
MAX_VAULT_DOCUMENT_TOTAL_BYTES = 100 * 1024 * 1024
MAX_AUTHORITY_DOCUMENT_PROJECTIONS = 10000
_FACET_YEAR_RE = re.compile(r"^\d{4}$")
_FACET_PERIOD_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$|^annual$")
VAULT_DOCUMENT_TYPES = {
    ".csv": "text/csv; charset=utf-8",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".dta": "application/octet-stream",
    ".jpeg": "image/jpeg",
    ".jpg": "image/jpeg",
    ".json": "application/json",
    ".md": "text/markdown; charset=utf-8",
    ".ods": "application/vnd.oasis.opendocument.spreadsheet",
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".txt": "text/plain; charset=utf-8",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".xml": "application/xml",
    ".zip": "application/zip",
}


def _has_valid_document_signature(suffix: str, content: bytes) -> bool:
    if suffix == ".png":
        return content.startswith(b"\x89PNG\r\n\x1a\n")
    if suffix in {".jpg", ".jpeg"}:
        return content.startswith(b"\xff\xd8\xff")
    return True


def _hash_secret(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _stable_handle(prefix: str, *values: object) -> str:
    material = "\0".join(str(value) for value in values).encode("utf-8")
    return f"{prefix}_{hashlib.sha256(material).hexdigest()[:24]}"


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
        return {
            "accounts": [],
            "entries": [],
            "authority_documents": [],
            "source": "mock",
        }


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
                "fields": ["code", "name", "account_type", "company_id"],
                "order": "code,id",
                "limit": 10000,
                "context": {"active_test": False},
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
                    "company_id",
                    "move_id",
                    "journal_id",
                ],
                "order": "date,id",
                "limit": 100000,
            },
        )
        authority_documents = []
        authority_model_count = client.execute_kw(
            "ir.model",
            "search_count",
            [[["model", "=", "eisledger.authority.document"]]],
        )
        if authority_model_count:
            authority_count = client.execute_kw(
                "eisledger.authority.document",
                "search_count",
                [[["state", "=", "recorded"]]],
            )
            if authority_count > MAX_AUTHORITY_DOCUMENT_PROJECTIONS:
                raise ValueError("Authority correspondence projection exceeds the safe bound")
            authority_documents = client.execute_kw(
                "eisledger.authority.document",
                "search_read",
                [[["state", "=", "recorded"]]],
                {
                    "fields": [
                        "authority",
                        "document_type",
                        "archive_path",
                        "source_sha256",
                        "state",
                    ],
                    "order": "id",
                    "limit": MAX_AUTHORITY_DOCUMENT_PROJECTIONS,
                },
            )
        return {
            **read_summary_metadata(client),
            "accounts": accounts,
            "entries": entries,
            "authority_documents": authority_documents,
            "source": "odoo",
            "extraction_complete": len(entries) == entry_count,
        }


class VaultProjectionBuilder:
    def __init__(
        self,
        settings: Settings,
        store: Store,
        source: LedgerProjectionSource | None = None,
        payroll_source: PayrollProjectionSource | None = None,
    ):
        self.settings = settings
        self.store = store
        self.source = source or (
            OdooLedgerProjectionSource(settings)
            if settings.odoo_provisioner == "live"
            else MockLedgerProjectionSource()
        )
        self.payroll_source = payroll_source or (
            OdooPayrollProjectionSource(settings)
            if settings.odoo_provisioner == "live"
            else MockPayrollProjectionSource()
        )

    def publish(
        self,
        tenant: dict[str, Any],
        subject: dict[str, Any],
        latest_job: dict[str, Any] | None = None,
    ) -> str:
        publication_id = new_id("vpub")
        latest_job = latest_job or self.store.latest_job_for_tenant(tenant["id"])
        subject_root = (
            self.settings.resolved_vault_public_root / "subjects" / subject["id"]
        )
        root = subject_root / "current"
        previous_manifest = self._current_manifest(root, subject["id"])
        workspace = (
            self.settings.data_root / "tenants" / tenant["id"] / "workspace"
        )
        ledger = self.source.read(tenant)
        payroll_raw = self.payroll_source.read(tenant)
        documents, document_downloads = self._documents(
            tenant, ledger.get("authority_documents", [])
        )
        generated_at = utcnow()
        payroll_view = build_payroll_view(payroll_raw, documents, generated_at)
        company_profile = self._company_profile(workspace, tenant)
        summary = build_financial_summary(
            ledger, payroll_raw, read_summary_policy(workspace), company_profile, generated_at,
            document_years=[item["year"] for item in documents if type(item.get("year")) is int],
        )
        view_payloads = self._payloads(
            tenant,
            latest_job,
            ledger,
            documents,
            company_profile,
            payroll_view,
            generated_at,
        )
        accounts_manifest = view_payloads.pop("_accounts_manifest")
        view_payloads["summary.json"] = json.dumps(summary, sort_keys=True).encode("utf-8")
        view_root = f"views/{publication_id}"
        accounting_root = workspace / "reports" / "accounting"

        accounting_payloads = {
            "grand-livre.json": view_payloads.pop("grand-livre.json"),
            "grand-livre.csv": view_payloads.pop("downloads/grand-livre.csv"),
            "payroll.json": view_payloads.pop("payroll.json"),
        }
        for relative in accounts_manifest.values():
            accounting_relative = relative.removeprefix("accounts/")
            accounting_payloads[f"accounts/{accounting_relative}"] = view_payloads.pop(
                relative
            )

        for relative, content in accounting_payloads.items():
            self._write_changed(accounting_root / relative, content)
        for relative, content in view_payloads.items():
            self._write_changed(root / view_root / relative, content)

        manifest = {
            "version": 5,
            "mode": "workspace",
            "subject": subject["id"],
            "publication": publication_id,
            "updated_at": utcnow(),
            "views": {
                "index": self._public_reference(f"{view_root}/index.json"),
                "company": self._public_reference(f"{view_root}/company.json"),
                "summary": self._public_reference(f"{view_root}/summary.json"),
                "grand_livre": self._workspace_reference(
                    "reports/accounting/grand-livre.json"
                ),
                "documents": self._public_reference(f"{view_root}/documents.json"),
                "needs_review": self._public_reference(
                    f"{view_root}/needs-review.json"
                ),
                "correspondence": self._public_reference(
                    f"{view_root}/correspondence.json"
                ),
                "tva": self._public_reference(f"{view_root}/tva.json"),
                "year_end": self._public_reference(f"{view_root}/year-end.json"),
                "payroll": self._workspace_reference(
                    "reports/accounting/payroll.json"
                ),
            },
            "accounts": {
                handle: self._workspace_reference(
                    f"reports/accounting/accounts/{Path(relative).name}"
                )
                for handle, relative in accounts_manifest.items()
            },
            "downloads": {
                "grand-livre-csv": {
                    "source": "workspace",
                    "path": "reports/accounting/grand-livre.csv",
                    "filename": "grand-livre.csv",
                    "content_type": "text/csv; charset=utf-8",
                },
                **document_downloads,
            },
        }
        manifest_bytes = json.dumps(manifest, sort_keys=True).encode("utf-8")
        _write_atomic(root / "manifest.json", manifest_bytes)

        # Keep files referenced by the immediately preceding manifest for requests that
        # started during the atomic manifest switch. The next successful run removes them.
        self._cleanup_current(root, manifest, previous_manifest)
        self._cleanup_accounting(accounting_root, manifest, previous_manifest)
        return publication_id

    @staticmethod
    def _public_reference(path: str) -> dict[str, str]:
        return {"source": "public", "path": path}

    @staticmethod
    def _workspace_reference(path: str) -> dict[str, str]:
        return {"source": "workspace", "path": path}

    @staticmethod
    def _write_changed(path: Path, content: bytes) -> None:
        if path.is_file() and path.stat().st_size == len(content):
            if hashlib.sha256(path.read_bytes()).digest() == hashlib.sha256(content).digest():
                return
        _write_atomic(path, content)

    @staticmethod
    def _current_manifest(root: Path, subject_id: str) -> dict[str, Any] | None:
        path = root / "manifest.json"
        if not path.is_file() or path.is_symlink():
            return None
        try:
            manifest = json.loads(path.read_bytes())
        except (OSError, ValueError):
            return None
        if not isinstance(manifest, dict) or manifest.get("subject") != subject_id:
            return None
        return manifest

    @classmethod
    def _cleanup_current(
        cls,
        root: Path,
        manifest: dict[str, Any],
        previous_manifest: dict[str, Any] | None,
    ) -> None:
        keep = {"manifest.json"}
        keep.update(cls._manifest_paths(manifest))
        if previous_manifest and previous_manifest.get("mode") == "workspace":
            keep.update(cls._manifest_paths(previous_manifest))
        try:
            for path in sorted(root.rglob("*"), reverse=True):
                relative = path.relative_to(root).as_posix()
                if path.is_symlink():
                    path.unlink()
                elif path.is_file() and relative not in keep:
                    path.unlink()
                elif path.is_dir():
                    try:
                        path.rmdir()
                    except OSError:
                        pass
        except OSError:
            # Cleanup is storage hygiene. A fully written current manifest remains valid.
            pass

    @staticmethod
    def _manifest_paths(manifest: dict[str, Any]) -> set[str]:
        paths: set[str] = set()
        for group in ("views", "accounts"):
            values = manifest.get(group)
            if isinstance(values, dict):
                for value in values.values():
                    if isinstance(value, str):
                        paths.add(value)
                    elif (
                        isinstance(value, dict)
                        and value.get("source") == "public"
                        and isinstance(value.get("path"), str)
                    ):
                        paths.add(value["path"])
        downloads = manifest.get("downloads")
        if isinstance(downloads, dict):
            for item in downloads.values():
                if (
                    isinstance(item, dict)
                    and item.get("source", "public") == "public"
                    and isinstance(item.get("path"), str)
                ):
                    paths.add(item["path"])
        return {
            value
            for value in paths
            if value and not value.startswith(("/", ".")) and ".." not in Path(value).parts
        }

    @classmethod
    def _cleanup_accounting(
        cls,
        accounting_root: Path,
        manifest: dict[str, Any],
        previous_manifest: dict[str, Any] | None,
    ) -> None:
        prefix = "reports/accounting/"
        keep = {
            path.removeprefix(prefix)
            for path in cls._workspace_manifest_paths(manifest)
            if path.startswith(prefix)
        }
        if previous_manifest and previous_manifest.get("mode") == "workspace":
            keep.update(
                path.removeprefix(prefix)
                for path in cls._workspace_manifest_paths(previous_manifest)
                if path.startswith(prefix)
            )
        try:
            for path in sorted(accounting_root.rglob("*"), reverse=True):
                relative = path.relative_to(accounting_root).as_posix()
                if path.is_symlink():
                    path.unlink()
                elif path.is_file() and relative not in keep:
                    path.unlink()
                elif path.is_dir():
                    try:
                        path.rmdir()
                    except OSError:
                        pass
        except OSError:
            pass

    @staticmethod
    def _workspace_manifest_paths(manifest: dict[str, Any]) -> set[str]:
        paths: set[str] = set()
        for group in ("views", "accounts"):
            values = manifest.get(group)
            if isinstance(values, dict):
                for value in values.values():
                    if (
                        isinstance(value, dict)
                        and value.get("source") == "workspace"
                        and isinstance(value.get("path"), str)
                    ):
                        paths.add(value["path"])
        downloads = manifest.get("downloads")
        if isinstance(downloads, dict):
            for item in downloads.values():
                if (
                    isinstance(item, dict)
                    and item.get("source") == "workspace"
                    and isinstance(item.get("path"), str)
                ):
                    paths.add(item["path"])
        return paths

    def _documents(
        self,
        tenant: dict[str, Any],
        authority_documents: list[dict[str, Any]] | None = None,
    ) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
        workspace = (
            self.settings.data_root / "tenants" / tenant["id"] / "workspace"
        )
        resolved_workspace = workspace.resolve()
        documents: list[dict[str, Any]] = []
        downloads: dict[str, dict[str, Any]] = {}
        total_bytes = 0
        authority_sources: dict[str, list[dict[str, Any]]] = {}
        for projection in authority_documents or []:
            if not isinstance(projection, dict) or projection.get("state") != "recorded":
                continue
            archive_path = projection.get("archive_path")
            source_sha256 = projection.get("source_sha256")
            if (
                isinstance(archive_path, str)
                and archive_path.startswith("archive/")
                and isinstance(source_sha256, str)
            ):
                authority_sources.setdefault(archive_path, []).append(projection)
        candidates: list[Path] = []
        for scan_root in (workspace / "archive", workspace / "reports"):
            if scan_root.is_dir() and not scan_root.is_symlink():
                candidates.extend(scan_root.rglob("*"))
        for source in sorted(candidates):
            relative = source.relative_to(workspace)
            if any(part.startswith(".") for part in relative.parts):
                continue
            if not self._workspace_path_is_visible(relative):
                continue
            if source.is_symlink() or not source.is_file():
                continue
            resolved = source.resolve()
            if resolved_workspace not in resolved.parents:
                continue
            suffix = source.suffix.lower()
            content_type = VAULT_DOCUMENT_TYPES.get(suffix)
            if content_type is None:
                continue
            size = source.stat().st_size
            if size > MAX_VAULT_DOCUMENT_BYTES:
                continue
            content = source.read_bytes()
            if len(content) > MAX_VAULT_DOCUMENT_BYTES:
                continue
            if not _has_valid_document_signature(suffix, content):
                continue
            if len(documents) >= MAX_VAULT_DOCUMENTS:
                raise ValueError("Vault publication exceeds the document count bound")
            total_bytes += len(content)
            if total_bytes > MAX_VAULT_DOCUMENT_TOTAL_BYTES:
                raise ValueError("Vault publication exceeds the total size bound")
            filename = safe_component(source.name, f"document{source.suffix.lower()}")
            category = self._document_category(relative)
            digest = hashlib.sha256(content).hexdigest()
            authority_projection = next(
                (
                    projection
                    for projection in authority_sources.get(relative.as_posix(), [])
                    if projection["source_sha256"] == digest
                ),
                None,
            )
            handle = _stable_handle("doc", tenant["id"], relative.as_posix(), digest)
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
            item.update(self._document_facets(relative, category))
            if authority_projection:
                item["authority_correspondence"] = True
                authority = authority_projection.get("authority")
                document_type = authority_projection.get("document_type")
                if isinstance(authority, str) and authority:
                    item["authority"] = authority
                if isinstance(document_type, str) and document_type:
                    item["authority_document_type"] = document_type
            documents.append(item)
            downloads[handle] = {
                "source": "workspace",
                "path": relative.as_posix(),
                "filename": filename,
                "content_type": content_type,
                "sha256": digest,
            }
        return documents, downloads

    @staticmethod
    def _workspace_path_is_visible(relative: Path) -> bool:
        parts = relative.parts
        if not parts:
            return False
        if parts[0] == "archive":
            return True
        if parts[0] == "reports":
            return (
                len(parts) > 1
                and not parts[1].startswith("job_")
                and parts[1] not in {
                    "status",
                    "exceptions",
                    "vault",
                    "accounting",
                }
            )
        return False

    @staticmethod
    def _document_category(relative: Path) -> str:
        categories = {
            "sales_invoices",
            "purchase_invoices",
            "receipts",
            "bank_statements",
            "payment_proofs",
            "payroll_social",
            "direct_tax",
            "contracts",
            "fixed_assets",
            "needs_review",
        }
        for part in relative.parts:
            normalized = part.lower().replace("-", "_")
            if normalized in categories:
                return normalized
            if normalized in {"vat_tva", "tva"}:
                return "tva"
            if normalized in {"annual", "year_end", "annual_accounts"}:
                return "year_end"
            if normalized == "correspondence":
                return "correspondence"
        return "other"

    @staticmethod
    def _document_facets(relative: Path, category: str) -> dict[str, Any]:
        """Validated year/period facets from the canonical workspace layout.

        Accept the current category-first layout and the original explicit
        year/quarter layout. Never infer a year from a filename or file contents.
        Paths are never exposed in the payload.
        """
        parts = relative.parts
        if len(parts) < 3 or parts[0] not in {"archive", "reports"}:
            return {}
        category_segment = parts[1].lower().replace("-", "_")
        known_segments = {
            "sales_invoices",
            "purchase_invoices",
            "receipts",
            "bank_statements",
            "payment_proofs",
            "payroll_social",
            "direct_tax",
            "contracts",
            "fixed_assets",
            "needs_review",
            "vat_tva",
            "tva",
            "annual",
            "year_end",
            "annual_accounts",
            "correspondence",
        }
        # Compatibility with archives created before category-first filing.
        # Require a complete recognized structure, not an arbitrary year segment.
        if _FACET_YEAR_RE.fullmatch(parts[1]):
            legacy_year = int(parts[1])
            if not 1900 <= legacy_year <= 2200:
                return {}
            if len(parts) >= 4 and parts[2] == "annual" and category == "year_end":
                return {"year": legacy_year}
            if (len(parts) >= 5 and re.fullmatch(r"Q[1-4]", parts[2])
                    and parts[3].lower().replace("-", "_") in known_segments | {"tax_direct", "taxes_other"}):
                return {"year": legacy_year}
            return {}
        if category_segment not in known_segments:
            return {}
        if not _FACET_YEAR_RE.fullmatch(parts[2]):
            return {}
        year = int(parts[2])
        if not 1900 <= year <= 2200:
            return {}
        facets: dict[str, Any] = {"year": year}
        if category == "payroll_social" and len(parts) >= 4:
            period = parts[3].lower()
            if _FACET_PERIOD_RE.fullmatch(period) and (
                period == "annual" or period.startswith(parts[2])
            ):
                facets["period"] = period
        return facets

    @staticmethod
    def _payloads(
        tenant: dict[str, Any],
        latest_job: dict[str, Any] | None,
        ledger: dict[str, Any],
        documents: list[dict[str, Any]],
        company_profile: dict[str, Any],
        payroll_view: dict[str, Any] | None = None,
        generated_at: str | None = None,
    ) -> dict[str, Any]:
        account_by_id: dict[int, dict[str, Any]] = {}
        accounts_manifest: dict[str, str] = {}
        account_entries: dict[str, list[dict[str, Any]]] = {}
        for account in ledger.get("accounts", []):
            handle = _stable_handle(
                "acc", tenant["id"], account.get("id"), account.get("code")
            )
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
        generated_at = generated_at or utcnow()
        payroll_view = payroll_view or {"status": "not_available", "years": [], "metric": None}
        payroll_status = (
            "available" if payroll_view.get("status") == "available" else "not_available"
        )
        tva_documents = [item for item in documents if item["category"] == "tva"]
        year_end_documents = [
            item for item in documents if item["category"] == "year_end"
        ]
        correspondence_documents = [
            item
            for item in documents
            if item["category"] == "correspondence"
            or item.get("authority_correspondence") is True
        ]
        needs_review_documents = [
            item for item in documents if item["category"] == "needs_review"
        ]
        index = {
            "company": company_profile.get("legal_name") or "Your Eisledger workspace",
            "accounting_status": tenant["status"],
            "last_job_status": latest_job["status"] if latest_job else None,
            "generated_at": generated_at,
            "sections": {
                "grand_livre": "available",
                "documents": "available" if documents else "not_available",
                "needs_review": (
                    "available" if needs_review_documents else "not_available"
                ),
                "correspondence": (
                    "available" if correspondence_documents else "not_available"
                ),
                "tva": "available" if tva_documents else "not_available",
                "year_end": "available" if year_end_documents else "not_available",
                "payroll": payroll_status,
            },
            "payroll": {
                "status": payroll_status,
                "metric": payroll_view.get("metric"),
            },
            "guidance": "To request any accounting action, email Eisledger.",
        }
        payloads: dict[str, Any] = {
            "index.json": json.dumps(index, sort_keys=True).encode("utf-8"),
            "company.json": json.dumps(
                {"generated_at": generated_at, "company": company_profile},
                sort_keys=True,
            ).encode("utf-8"),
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
            "needs-review.json": json.dumps(
                {
                    "generated_at": generated_at,
                    "status": (
                        "available" if needs_review_documents else "not_available"
                    ),
                    "documents": needs_review_documents,
                },
                sort_keys=True,
            ).encode("utf-8"),
            "correspondence.json": json.dumps(
                {
                    "generated_at": generated_at,
                    "status": "available" if correspondence_documents else "not_available",
                    "documents": correspondence_documents,
                },
                sort_keys=True,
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
            "payroll.json": json.dumps(payroll_view, sort_keys=True).encode("utf-8"),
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

    @staticmethod
    def _company_profile(workspace: Path, tenant: dict[str, Any]) -> dict[str, Any]:
        allowed = (
            "legal_name",
            "rcs_number",
            "vat_number",
            "registered_address",
            "fiscal_year_end",
            "vat_filing_frequency",
        )
        value: dict[str, Any] = {}
        path = workspace / "company" / "profile.json"
        try:
            if path.is_file() and not path.is_symlink() and path.stat().st_size <= 64 * 1024:
                loaded = json.loads(path.read_bytes())
                if isinstance(loaded, dict):
                    value = loaded
        except (OSError, ValueError):
            value = {}
        profile: dict[str, Any] = {}
        for field in allowed:
            item = value.get(field)
            profile[field] = item[:500] if isinstance(item, str) else None
        profile["legal_name"] = (
            profile["legal_name"] or tenant.get("legal_name") or "Your Eisledger workspace"
        )
        return profile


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
        self.contributors = ContributorManager(self)
        self._lock = threading.RLock()

    def after_job(
        self,
        tenant: dict[str, Any],
        reply_outbound_id: str | None = None,
        latest_job: dict[str, Any] | None = None,
    ) -> tuple[str, dict[str, Any]] | None:
        if not self.settings.vault_enabled:
            return None
        with self._lock:
            subject = self._subject(tenant["id"])
            self.workspaces.prepare_vault_view(tenant["id"])
            self.projections.publish(tenant, subject, latest_job)
            self.workspaces.prepare_vault_view(tenant["id"])
            recipient = self.store.verified_routing_email_for_tenant(tenant["id"])
            if (
                recipient
                and reply_outbound_id
            ):
                return self._issue_in_reply(subject, recipient, reply_outbound_id)
        return None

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
        return {"subject_id": row["subject_id"], "tenant_id": row["tenant_id"]}

    def end_session(self, session: str) -> None:
        if session:
            self.store.revoke_vault_session(_hash_secret(session), utcnow())

    def _subject(self, tenant_id: str) -> dict[str, Any]:
        existing = self.store.get_vault_subject_by_tenant(tenant_id)
        if existing:
            return existing
        return self.store.ensure_vault_subject(new_id("vsub"), tenant_id, utcnow())

    def _issue_in_reply(
        self, subject: dict[str, Any], recipient: str, reply_outbound_id: str
    ) -> tuple[str, dict[str, Any]]:
        now = datetime.now(UTC)
        token = secrets.token_urlsafe(32)
        link_id = new_id("vlnk")
        url = f"{self.settings.vault_base_url}/v/{token}"
        return url, {
            "id": link_id,
            "subject_id": subject["id"],
            "tenant_id": subject["tenant_id"],
            "routing_email": recipient,
            "token_hash": _hash_secret(token),
            "outbound_id": reply_outbound_id,
            "issued_at": now.isoformat(),
            "expires_at": (
                now + timedelta(minutes=self.settings.vault_magic_link_minutes)
            ).isoformat(),
        }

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
