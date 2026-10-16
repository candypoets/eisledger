from __future__ import annotations

import hashlib
import json
import os
import tempfile
from email.headerregistry import Address
from email.message import EmailMessage
from pathlib import Path

from .models import InboundMail
from .util import safe_component, utcnow

# Formats published as fallback evidence when the agent did not archive them.
DOCUMENT_TYPES = ("application/pdf", "image/", "text/plain")

MAX_ATTACHMENT_BYTES = 25 * 1024 * 1024


class WorkspaceManager:
    def __init__(
        self,
        data_root: Path,
        host_data_root: Path,
        uid: int | None = None,
        gid: int | None = None,
        vault_gid: int | None = None,
    ):
        self.data_root = data_root
        self.host_data_root = host_data_root
        self.uid = uid
        self.gid = gid
        self.vault_gid = vault_gid

    def relative_workspace(self, tenant_id: str) -> Path:
        return Path("tenants") / tenant_id / "workspace"

    def workspace(self, tenant_id: str) -> Path:
        return self.data_root / self.relative_workspace(tenant_id)

    def host_workspace(self, tenant_id: str) -> Path:
        return self.host_data_root / self.relative_workspace(tenant_id)

    def create(self, tenant: dict) -> Path:
        root = self.workspace(tenant["id"])
        root.mkdir(parents=True, exist_ok=True)
        self._ownership(root)
        directories = [
            "company",
            "inbox",
            "archive",
            "reports",
            "reports/status",
            "reports/exceptions",
            "outbox",
            "odoo",
        ]
        for directory in directories:
            path = root / directory
            path.mkdir(parents=True, exist_ok=True)
            self._ownership(path)
        profile = {
            "tenant_id": tenant["id"],
            "primary_email": tenant["email"],
            "legal_name": tenant.get("legal_name"),
            "rcs_number": None,
            "vat_number": None,
            "registered_address": None,
            "fiscal_year_end": None,
            "created_at": tenant["created_at"],
        }
        profile_path = root / "company" / "profile.json"
        profile_path.write_text(json.dumps(profile, indent=2) + "\n", encoding="utf-8")
        self._ownership(profile_path)
        self.prepare_vault_view(tenant["id"])
        return root

    def prepare_for_agent(self, tenant_id: str) -> Path:
        """Repair writable directory ownership for new and pre-existing workspaces."""
        root = self.workspace(tenant_id)
        directories = [
            root,
            root / "company",
            root / "inbox",
            root / "archive",
            root / "reports",
            root / "reports" / "status",
            root / "reports" / "exceptions",
            root / "outbox",
            root / "odoo",
        ]
        for path in directories:
            if path.is_dir():
                self._ownership(path)
        self.prepare_vault_view(tenant_id)
        return root

    def prepare_vault_view(self, tenant_id: str) -> None:
        """Expose only organized archive/reports content to the read-only vault group."""
        if self.vault_gid is None:
            return
        root = self.workspace(tenant_id)
        if not root.is_dir():
            return
        os.chown(root, -1, self.vault_gid)
        os.chmod(root, 0o710)
        for visible_root in (root / "archive", root / "reports"):
            if not visible_root.is_dir() or visible_root.is_symlink():
                continue
            for path in (visible_root, *visible_root.rglob("*")):
                if path.is_symlink():
                    continue
                relative = path.relative_to(root)
                private = (
                    relative.parts[0] == "reports"
                    and len(relative.parts) > 1
                    and relative.parts[1] in {"status", "exceptions", "vault"}
                )
                if private:
                    if self.gid is not None:
                        os.chown(path, -1, self.gid)
                    os.chmod(path, 0o700 if path.is_dir() else 0o600)
                    continue
                os.chown(path, -1, self.vault_gid)
                os.chmod(path, 0o2750 if path.is_dir() else 0o640)
        for private_name in ("company", "inbox", "outbox", "odoo"):
            private = root / private_name
            if private.is_dir() and not private.is_symlink():
                if self.gid is not None:
                    os.chown(private, -1, self.gid)
                os.chmod(private, 0o700)

    def store_inbound(self, tenant_id: str, mail: InboundMail) -> tuple[str, list[dict]]:
        root = self.workspace(tenant_id)
        message_key = hashlib.sha256(mail.message_id.encode()).hexdigest()[:20]
        message_dir = root / "inbox" / message_key
        message_dir.mkdir(parents=True, exist_ok=True)
        self._ownership(message_dir)

        stored: list[dict] = []
        for index, attachment in enumerate(mail.attachments, start=1):
            content = attachment.content
            if len(content) > MAX_ATTACHMENT_BYTES:
                raise ValueError(f"Attachment exceeds 25 MiB: {attachment.filename}")
            safe_name = safe_component(Path(attachment.filename).name, "attachment")
            filename = f"{index:02d}_{safe_name}"
            path = message_dir / filename
            self._write_bytes(path, content)
            self._ownership(path)
            digest = hashlib.sha256(content).hexdigest()
            relative = str(path.relative_to(root))
            stored.append(
                {
                    "filename": attachment.filename,
                    "stored_path": relative,
                    "content_type": attachment.content_type,
                    "size": len(content),
                    "sha256": digest,
                }
            )
        raw_path = message_dir / "message.eml"
        self._write_bytes(raw_path, mail.raw)
        self._ownership(raw_path)
        metadata_path = message_dir / "metadata.json"
        self._write_text(
            metadata_path,
            json.dumps(
                {
                    "message_id": mail.message_id,
                    "received_at": utcnow(),
                    "attachments": stored,
                },
                indent=2,
            )
            + "\n",
        )
        self._ownership(metadata_path)
        return str(raw_path.relative_to(root)), stored

    def ensure_source_evidence(
        self,
        tenant_id: str,
        message_id: str,
        attachments: list[dict],
        extraction_manifest: Path,
    ) -> list[str]:
        """Ensure every verified document source has a visible evidence copy.

        The accounting agent may archive a source into a more precise category.
        If it did not, retain an exact fallback under ``needs_review`` rather
        than inventing a date or accounting classification. The private inbox
        original remains untouched. The trusted-wrapper source inventory is
        required, and only document formats (PDF, image, text) are published, so
        ordinary non-document attachments are not published merely because a job
        completed.
        """
        manifest = json.loads(extraction_manifest.read_text(encoding="utf-8"))
        extracted = manifest.get("attachments")
        if not isinstance(extracted, list):
            raise ValueError("Document extraction manifest is incomplete")
        processed: set[tuple[str, str]] = set()
        for item in extracted:
            if (not isinstance(item, dict) or item.get("status") != "available"
                    or not str(item.get("detected_content_type") or "").startswith(DOCUMENT_TYPES)):
                continue
            source_path = item.get("source_path")
            digest = item.get("sha256")
            if isinstance(source_path, str) and isinstance(digest, str):
                processed.add((source_path, digest))

        root = self.workspace(tenant_id).resolve()
        archive = (root / "archive").resolve()
        if archive.parent != root or not archive.is_dir() or archive.is_symlink():
            raise ValueError("Tenant archive is unavailable")
        existing: dict[tuple[int, str], Path] = {}
        scanned = 0
        for candidate in archive.rglob("*"):
            if candidate.is_symlink() or not candidate.is_file():
                continue
            scanned += 1
            if scanned > 10_000:
                raise ValueError("Tenant archive exceeds the evidence scan bound")
            resolved = candidate.resolve()
            if archive not in resolved.parents:
                continue
            size = resolved.stat().st_size
            digest = hashlib.sha256(resolved.read_bytes()).hexdigest()
            existing[(size, digest)] = resolved

        message_key = hashlib.sha256(message_id.encode()).hexdigest()[:20]
        fallback = archive / "UNKNOWN" / "needs_review" / message_key
        archived: list[str] = []
        for index, attachment in enumerate(attachments, start=1):
            stored_path = attachment.get("stored_path")
            expected_size = attachment.get("size")
            expected_digest = attachment.get("sha256")
            if (
                not isinstance(stored_path, str)
                or not isinstance(expected_size, int)
                or not isinstance(expected_digest, str)
            ):
                raise ValueError("Attachment evidence metadata is incomplete")
            if (stored_path, expected_digest) not in processed:
                continue
            source = (root / stored_path).resolve(strict=True)
            if root not in source.parents or source.relative_to(root).parts[0] != "inbox":
                raise ValueError("Attachment evidence source is outside the tenant inbox")
            content = source.read_bytes()
            if (
                len(content) != expected_size
                or hashlib.sha256(content).hexdigest() != expected_digest
            ):
                raise ValueError("Attachment evidence no longer matches preserved metadata")
            existing_path = existing.get((expected_size, expected_digest))
            if existing_path is not None:
                archived.append(str(existing_path.relative_to(root)))
                continue
            fallback.mkdir(parents=True, exist_ok=True)
            self._ownership(fallback.parent.parent)
            self._ownership(fallback.parent)
            self._ownership(fallback)
            safe_name = safe_component(
                Path(str(attachment.get("filename") or "attachment")).name,
                "attachment",
            )
            target = fallback / f"{index:02d}_{safe_name}"
            self._write_bytes(target, content)
            self._ownership(target)
            existing[(expected_size, expected_digest)] = target
            archived.append(str(target.relative_to(root)))
        return archived

    def write_outbound(
        self,
        tenant_id: str,
        outbound_id: str,
        sender: str,
        recipient: str,
        subject: str,
        body: str,
        external_message_id: str,
        in_reply_to: str,
        references: tuple[str, ...],
        html_body: str | None = None,
    ) -> str:
        root = self.workspace(tenant_id)
        message = EmailMessage()
        message["From"] = Address(display_name="Eisledger", addr_spec=sender)
        message["To"] = recipient
        message["Subject"] = subject
        message["Message-ID"] = external_message_id
        message["In-Reply-To"] = in_reply_to
        message["References"] = " ".join(
            dict.fromkeys((*references, in_reply_to))
        )
        message.set_content(body)
        if html_body is not None:
            message.add_alternative(html_body, subtype="html")
        path = root / "outbox" / f"{outbound_id}.eml"
        self._write_bytes(path, message.as_bytes())
        self._ownership(path)
        return str(path.relative_to(root))

    def read_inbound(self, tenant_id: str, raw_path: str) -> bytes:
        root = self.workspace(tenant_id).resolve()
        path = (root / raw_path).resolve()
        try:
            relative = path.relative_to(root)
        except ValueError as exc:
            raise ValueError("Inbound path escapes the tenant workspace") from exc
        if not relative.parts or relative.parts[0] != "inbox":
            raise ValueError("Inbound path is outside the tenant inbox")
        return path.read_bytes()

    def read_outbound(self, tenant_id: str, raw_path: str) -> bytes:
        root = self.workspace(tenant_id).resolve()
        path = (root / raw_path).resolve()
        if path != root and root not in path.parents:
            raise ValueError("Outbound path escapes the tenant workspace")
        return path.read_bytes()

    def quarantine_inbound(self, raw: bytes, reason: str) -> str:
        digest = hashlib.sha256(raw).hexdigest()
        root = self.data_root / "control" / "mail-quarantine" / digest[:2]
        root.mkdir(parents=True, exist_ok=True)
        message_path = root / f"{digest}.eml"
        metadata_path = root / f"{digest}.json"
        if not message_path.exists():
            self._write_bytes(message_path, raw)
        if not metadata_path.exists():
            self._write_text(
                metadata_path,
                json.dumps(
                    {"sha256": digest, "reason": reason, "quarantined_at": utcnow()},
                    indent=2,
                )
                + "\n",
            )
        return str(message_path.relative_to(self.data_root))

    def store_onboarding_inbound(self, message_id: str, raw: bytes) -> str:
        message_key = hashlib.sha256(message_id.encode()).hexdigest()[:20]
        directory = self.data_root / "control" / "mail-onboarding" / "inbound"
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"{message_key}.eml"
        self._write_bytes(path, raw)
        return str(path.relative_to(self.data_root))

    def write_verification_outbound(
        self,
        outbound_id: str,
        sender: str,
        recipient: str,
        subject: str,
        body: str,
        external_message_id: str,
        in_reply_to: str,
    ) -> str:
        message = EmailMessage()
        message["From"] = Address(display_name="Eisledger", addr_spec=sender)
        message["To"] = recipient
        message["Subject"] = subject
        message["Message-ID"] = external_message_id
        message["In-Reply-To"] = in_reply_to
        message["References"] = in_reply_to
        message.set_content(body)
        directory = self.data_root / "control" / "mail-onboarding" / "outbound"
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"{outbound_id}.eml"
        self._write_bytes(path, message.as_bytes())
        return str(path.relative_to(self.data_root))

    def write_vault_outbound(
        self,
        outbound_id: str,
        sender: str,
        recipient: str,
        subject: str,
        body: str,
        external_message_id: str,
        html_body: str | None = None,
    ) -> str:
        message = EmailMessage()
        message["From"] = Address(display_name="Eisledger", addr_spec=sender)
        message["To"] = recipient
        message["Subject"] = subject
        message["Message-ID"] = external_message_id
        message.set_content(body)
        if html_body is not None:
            message.add_alternative(html_body, subtype="html")
        directory = self.data_root / "control" / "vault-mail" / "outbound"
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"{outbound_id}.eml"
        self._write_bytes(path, message.as_bytes())
        return str(path.relative_to(self.data_root))

    def read_control_mail(self, raw_path: str) -> bytes:
        root = self.data_root.resolve()
        path = (root / raw_path).resolve()
        if path != root and root not in path.parents:
            raise ValueError("Control mail path escapes the data root")
        return path.read_bytes()

    def job_directory(self, job_id: str) -> Path:
        path = self.data_root / "jobs" / job_id
        path.mkdir(parents=True, exist_ok=True)
        self._ownership(path)
        return path

    def host_job_directory(self, job_id: str) -> Path:
        return self.host_data_root / "jobs" / job_id

    def _ownership(self, path: Path) -> None:
        if self.uid is None and self.gid is None:
            return
        os.chown(
            path,
            self.uid if self.uid is not None else -1,
            self.gid if self.gid is not None else -1,
        )

    @staticmethod
    def _write_bytes(path: Path, content: bytes) -> None:
        descriptor, temporary_name = tempfile.mkstemp(
            dir=path.parent, prefix=f".{path.name}.", suffix=".tmp"
        )
        temporary = Path(temporary_name)
        try:
            with os.fdopen(descriptor, "wb") as handle:
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, path)
            WorkspaceManager._fsync_directory(path.parent)
        finally:
            temporary.unlink(missing_ok=True)

    @staticmethod
    def _write_text(path: Path, content: str) -> None:
        WorkspaceManager._write_bytes(path, content.encode("utf-8"))

    @staticmethod
    def _fsync_directory(path: Path) -> None:
        descriptor = os.open(path, os.O_RDONLY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
