from __future__ import annotations

import hashlib
import json
import os
import tempfile
from email.message import EmailMessage
from pathlib import Path

from .models import InboundMail
from .util import safe_component, utcnow

MAX_ATTACHMENT_BYTES = 25 * 1024 * 1024


class WorkspaceManager:
    def __init__(
        self,
        data_root: Path,
        host_data_root: Path,
        uid: int | None = None,
        gid: int | None = None,
    ):
        self.data_root = data_root
        self.host_data_root = host_data_root
        self.uid = uid
        self.gid = gid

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
            "vat_filing_frequency": None,
            "created_at": tenant["created_at"],
        }
        profile_path = root / "company" / "profile.json"
        profile_path.write_text(json.dumps(profile, indent=2) + "\n", encoding="utf-8")
        self._ownership(profile_path)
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
        return root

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
    ) -> str:
        root = self.workspace(tenant_id)
        message = EmailMessage()
        message["From"] = sender
        message["To"] = recipient
        message["Subject"] = subject
        message["Message-ID"] = external_message_id
        message["In-Reply-To"] = in_reply_to
        message["References"] = in_reply_to
        message.set_content(body)
        path = root / "outbox" / f"{outbound_id}.eml"
        self._write_bytes(path, message.as_bytes())
        self._ownership(path)
        return str(path.relative_to(root))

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
        message["From"] = sender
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
    ) -> str:
        message = EmailMessage()
        message["From"] = sender
        message["To"] = recipient
        message["Subject"] = subject
        message["Message-ID"] = external_message_id
        message.set_content(body)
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
