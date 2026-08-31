from __future__ import annotations

import base64
import hashlib
import json
import os
from email.message import EmailMessage
from pathlib import Path

from .models import MockAttachment, MockMail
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

    def store_inbound(self, tenant_id: str, mail: MockMail) -> tuple[str, list[dict]]:
        root = self.workspace(tenant_id)
        message_key = hashlib.sha256(mail.message_id.encode()).hexdigest()[:20]
        message_dir = root / "inbox" / message_key
        message_dir.mkdir(parents=True, exist_ok=True)
        self._ownership(message_dir)

        stored: list[dict] = []
        raw_attachments: list[tuple[MockAttachment, bytes, str]] = []
        for index, attachment in enumerate(mail.attachments, start=1):
            try:
                content = base64.b64decode(attachment.content_base64, validate=True)
            except ValueError as exc:
                raise ValueError(f"Invalid base64 attachment: {attachment.filename}") from exc
            if len(content) > MAX_ATTACHMENT_BYTES:
                raise ValueError(f"Attachment exceeds 25 MiB: {attachment.filename}")
            filename = f"{index:02d}_{safe_component(Path(attachment.filename).name, 'attachment')}"
            path = message_dir / filename
            path.write_bytes(content)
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
            raw_attachments.append((attachment, content, filename))

        message = EmailMessage()
        message["From"] = mail.from_email
        message["To"] = "books@eisledger.invalid"
        message["Subject"] = mail.subject
        message["Message-ID"] = mail.message_id
        message.set_content(mail.text)
        for attachment, content, filename in raw_attachments:
            maintype, _, subtype = attachment.content_type.partition("/")
            message.add_attachment(
                content,
                maintype=maintype or "application",
                subtype=subtype or "octet-stream",
                filename=filename,
            )
        raw_path = message_dir / "message.eml"
        raw_path.write_bytes(message.as_bytes())
        self._ownership(raw_path)
        metadata_path = message_dir / "metadata.json"
        metadata_path.write_text(
            json.dumps(
                {
                    "message_id": mail.message_id,
                    "received_at": utcnow(),
                    "attachments": stored,
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        self._ownership(metadata_path)
        return str(raw_path.relative_to(root)), stored

    def write_outbound(
        self, tenant_id: str, outbound_id: str, recipient: str, subject: str, body: str
    ) -> str:
        root = self.workspace(tenant_id)
        message = EmailMessage()
        message["From"] = "books@eisledger.invalid"
        message["To"] = recipient
        message["Subject"] = subject
        message["Message-ID"] = f"<{outbound_id}@eisledger.invalid>"
        message.set_content(body)
        path = root / "outbox" / f"{outbound_id}.eml"
        path.write_bytes(message.as_bytes())
        self._ownership(path)
        return str(path.relative_to(root))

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
