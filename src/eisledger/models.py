from __future__ import annotations

from dataclasses import dataclass

from pydantic import BaseModel, Field


@dataclass(frozen=True)
class InboundAttachment:
    filename: str
    content_type: str
    content: bytes


@dataclass(frozen=True)
class InboundMail:
    message_id: str
    from_email: str
    subject: str
    text: str
    attachments: tuple[InboundAttachment, ...]
    raw: bytes
    in_reply_to: tuple[str, ...] = ()
    references: tuple[str, ...] = ()
    to_emails: tuple[str, ...] = ()
    cc_emails: tuple[str, ...] = ()
    from_name: str | None = None


@dataclass(frozen=True)
class AuthenticationEvidence:
    """Non-secret authentication results asserted by a trusted mail boundary.

    Raw MIME headers are deliberately not part of this model.  A mailbox adapter
    must establish the receiver trust boundary before constructing an instance.
    """

    source: str
    trusted: bool
    reason: str | None = None
    authserv_id: str | None = None
    dmarc_result: str | None = None
    dmarc_from_domain: str | None = None
    dkim_result: str | None = None
    dkim_signing_domain: str | None = None
    dkim_identity: str | None = None
    spf_result: str | None = None
    spf_domain: str | None = None
    spf_identity: str | None = None


class ClientCreate(BaseModel):
    email: str
    legal_name: str | None = None
    subject: str = "Accounting service enquiry"
    message: str = ""


class MockAttachment(BaseModel):
    filename: str
    content_base64: str
    content_type: str = "application/octet-stream"


class MockMail(BaseModel):
    message_id: str
    from_email: str = Field(alias="from")
    subject: str
    text: str = ""
    attachments: list[MockAttachment] = Field(default_factory=list)
    in_reply_to: str | None = None
    references: list[str] = Field(default_factory=list)
    to_emails: list[str] = Field(default_factory=list, alias="to")
    cc_emails: list[str] = Field(default_factory=list, alias="cc")


class TenantView(BaseModel):
    id: str
    email: str
    legal_name: str | None
    odoo_database: str
    workspace: str
    status: str
    created_at: str


class JobView(BaseModel):
    id: str
    tenant_id: str
    message_id: int
    status: str
    result: dict | None = None
    error: str | None = None
    created_at: str
    started_at: str | None = None
    finished_at: str | None = None
