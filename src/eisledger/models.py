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
