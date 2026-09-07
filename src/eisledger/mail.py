from __future__ import annotations

import base64
import binascii
import imaplib
import re
import smtplib
import ssl
import threading
from dataclasses import dataclass
from email import policy
from email.message import EmailMessage, Message
from email.parser import BytesParser
from email.utils import getaddresses
from typing import TYPE_CHECKING, Protocol

from .config import Settings
from .mail_auth import authentication_results_evidence
from .models import AuthenticationEvidence, InboundAttachment, InboundMail, MockMail
from .util import normalize_email, utcnow
from .workspace import MAX_ATTACHMENT_BYTES

if TYPE_CHECKING:
    from .service import EisledgerService


class MailParseError(ValueError):
    """An inbound message cannot safely enter the accounting workflow."""


MESSAGE_ID_PATTERN = re.compile(r"<[^<>\s@]+@[^<>\s@]+>")


@dataclass(frozen=True)
class FetchedMail:
    token: str
    raw: bytes
    authentication: AuthenticationEvidence | None = None


class MailboxAdapter(Protocol):
    """Provider-neutral boundary for acknowledged inbound and outbound mail."""

    def fetch_unacknowledged(self) -> list[FetchedMail]: ...

    def acknowledge(self, token: str) -> None: ...

    def deliver(self, recipient: str, raw: bytes) -> None: ...

    def close(self) -> None: ...


def mock_mail_bytes(mail: MockMail, sender_address: str) -> bytes:
    message = EmailMessage()
    message["From"] = mail.from_email
    message["To"] = ", ".join(mail.to_emails) if mail.to_emails else sender_address
    if mail.cc_emails:
        message["Cc"] = ", ".join(mail.cc_emails)
    message["Subject"] = mail.subject
    message["Message-ID"] = mail.message_id
    if mail.in_reply_to:
        message["In-Reply-To"] = mail.in_reply_to
    if mail.references:
        message["References"] = " ".join(mail.references)
    message.set_content(mail.text)
    for attachment in mail.attachments:
        try:
            content = base64.b64decode(attachment.content_base64, validate=True)
        except (ValueError, binascii.Error) as exc:
            raise MailParseError(
                f"Invalid base64 attachment: {attachment.filename}"
            ) from exc
        if len(content) > MAX_ATTACHMENT_BYTES:
            raise MailParseError(
                f"Attachment exceeds 25 MiB: {attachment.filename}"
            )
        maintype, separator, subtype = attachment.content_type.partition("/")
        if not separator:
            maintype, subtype = "application", "octet-stream"
        message.add_attachment(
            content,
            maintype=maintype or "application",
            subtype=subtype or "octet-stream",
            filename=attachment.filename,
        )
    return message.as_bytes(policy=policy.default)


def parse_inbound(raw: bytes) -> InboundMail:
    if not raw:
        raise MailParseError("Inbound message is empty")
    try:
        message = BytesParser(policy=policy.default).parsebytes(raw)
    except Exception as exc:
        raise MailParseError("Inbound message is not valid MIME") from exc
    if message.defects:
        raise MailParseError("Inbound message has malformed MIME structure")

    message_ids = message.get_all("Message-ID", [])
    if len(message_ids) != 1:
        raise MailParseError("Inbound message must have exactly one Message-ID")
    if getattr(message_ids[0], "defects", ()):
        raise MailParseError("Inbound Message-ID is malformed")
    message_id = str(message_ids[0]).strip()
    if len(message_id) > 998 or MESSAGE_ID_PATTERN.fullmatch(message_id) is None:
        raise MailParseError("Inbound Message-ID is malformed")

    from_headers = message.get_all("From", [])
    if any(getattr(header, "defects", ()) for header in from_headers):
        raise MailParseError("Inbound sender address is malformed")
    addresses = getaddresses([str(value) for value in from_headers])
    if len(from_headers) != 1 or len(addresses) != 1:
        raise MailParseError("Inbound message must have exactly one sender")
    try:
        sender = normalize_email(addresses[0][1])
    except ValueError as exc:
        raise MailParseError("Inbound sender address is malformed") from exc

    attachments: list[InboundAttachment] = []
    body_parts: list[str] = []
    for part in message.walk():
        if part.is_multipart():
            continue
        filename = part.get_filename()
        disposition = part.get_content_disposition()
        is_attachment = disposition == "attachment" or filename is not None
        if is_attachment:
            content = part.get_payload(decode=True)
            if part.defects:
                raise MailParseError("Attachment transfer encoding is malformed")
            if content is None:
                raise MailParseError("Attachment transfer encoding is malformed")
            if len(content) > MAX_ATTACHMENT_BYTES:
                raise MailParseError(
                    f"Attachment exceeds 25 MiB: {filename or 'attachment'}"
                )
            attachments.append(
                InboundAttachment(
                    filename=filename or "attachment",
                    content_type=part.get_content_type(),
                    content=content,
                )
            )
        elif part.get_content_type() == "text/plain":
            body_parts.append(_text_content(part))

    return InboundMail(
        message_id=message_id,
        from_email=sender,
        subject=str(message.get("Subject", "")),
        text="\n".join(part for part in body_parts if part),
        attachments=tuple(attachments),
        raw=raw,
        in_reply_to=_thread_message_ids(message, "In-Reply-To"),
        references=_thread_message_ids(message, "References"),
        to_emails=_recipient_addresses(message, "To"),
        cc_emails=_recipient_addresses(message, "Cc"),
    )


def _recipient_addresses(message: Message, field: str) -> tuple[str, ...]:
    headers = message.get_all(field, [])
    if len(headers) > 1 or any(getattr(h, "defects", ()) for h in headers):
        raise MailParseError(f"Malformed {field} recipients")
    if not headers:
        return ()
    addresses = getaddresses([str(h) for h in headers])
    if not addresses or len(addresses) > 100:
        raise MailParseError(f"Malformed {field} recipients")
    try:
        return tuple(dict.fromkeys(normalize_email(address) for _, address in addresses))
    except ValueError as exc:
        raise MailParseError(f"Malformed {field} recipients") from exc


def _thread_message_ids(message: Message, header_name: str) -> tuple[str, ...]:
    """Return only a syntactically clean sequence of RFC-style Message-IDs.

    A malformed threading header is retained in the raw message but contributes no
    authentication signal. This deliberately accepts a narrow, provider-neutral
    subset rather than trying to repair attacker-controlled header text.
    """
    headers = message.get_all(header_name, [])
    if not headers or any(getattr(header, "defects", ()) for header in headers):
        return ()
    identifiers: list[str] = []
    for header in headers:
        value = str(header)
        found = MESSAGE_ID_PATTERN.findall(value)
        if not found or MESSAGE_ID_PATTERN.sub("", value).strip():
            return ()
        identifiers.extend(found)
    return tuple(dict.fromkeys(identifiers))


def _text_content(part: Message) -> str:
    try:
        value = part.get_content()
        if isinstance(value, str):
            return value
    except (LookupError, UnicodeError, ValueError):
        pass
    payload = part.get_payload(decode=True) or b""
    try:
        return payload.decode(part.get_content_charset() or "utf-8", errors="replace")
    except LookupError:
        return payload.decode("utf-8", errors="replace")


class ImapSmtpMailbox:
    def __init__(self, settings: Settings):
        settings.validate_mail()
        if settings.mail_mode != "imap_smtp":
            raise ValueError("IMAP/SMTP adapter requires real mail mode")
        self.imap_host = str(settings.imap_host)
        self.imap_port = int(settings.imap_port)
        self.imap_tls_mode = str(settings.imap_tls_mode)
        self.smtp_host = str(settings.smtp_host)
        self.smtp_port = int(settings.smtp_port)
        self.smtp_tls_mode = str(settings.smtp_tls_mode)
        self._username = str(settings.mail_username)
        self._password = str(settings.mail_password)
        self.mailbox = str(settings.imap_mailbox)
        self.sender = normalize_email(str(settings.mail_sender))
        self.trusted_authserv_ids = settings.trusted_authserv_ids
        self._ssl_context = ssl.create_default_context()

    def _imap(self) -> imaplib.IMAP4:
        if self.imap_tls_mode == "implicit":
            client: imaplib.IMAP4 = imaplib.IMAP4_SSL(
                self.imap_host,
                self.imap_port,
                ssl_context=self._ssl_context,
                timeout=30,
            )
        else:
            client = imaplib.IMAP4(self.imap_host, self.imap_port, timeout=30)
        try:
            if self.imap_tls_mode == "starttls":
                client.starttls(self._ssl_context)
            client.login(self._username, self._password)
        except Exception:
            self._logout(client)
            raise
        return client

    def _selected_imap(self) -> tuple[imaplib.IMAP4, str]:
        client = self._imap()
        try:
            status, _ = client.select(self.mailbox)
            if status != "OK":
                raise RuntimeError("IMAP mailbox selection failed")
            _, values = client.response("UIDVALIDITY")
            if not values or not values[0]:
                raise RuntimeError("IMAP mailbox did not report UID validity")
            uid_validity = values[0].decode("ascii")
        except Exception:
            self._logout(client)
            raise
        return client, uid_validity

    def fetch_unacknowledged(self) -> list[FetchedMail]:
        client, uid_validity = self._selected_imap()
        try:
            status, data = client.uid("SEARCH", None, "UNSEEN")
            if status != "OK":
                raise RuntimeError("IMAP search failed")
            fetched: list[FetchedMail] = []
            for uid in (data[0] or b"").split():
                status, response = client.uid("FETCH", uid, "(BODY.PEEK[])")
                if status != "OK":
                    raise RuntimeError("IMAP fetch failed")
                raw = next(
                    (
                        item[1]
                        for item in response
                        if isinstance(item, tuple) and isinstance(item[1], bytes)
                    ),
                    None,
                )
                if raw is None:
                    raise RuntimeError("IMAP fetch returned no message bytes")
                fetched.append(
                    FetchedMail(
                        token=f"{uid_validity}:{uid.decode('ascii')}",
                        raw=raw,
                        authentication=authentication_results_evidence(
                            raw, self.trusted_authserv_ids
                        ),
                    )
                )
            return fetched
        finally:
            self._logout(client)

    def acknowledge(self, token: str) -> None:
        expected_validity, separator, uid = token.partition(":")
        if not separator or not uid.isascii() or not uid.isdigit():
            raise ValueError("Invalid inbound acknowledgement token")
        client, actual_validity = self._selected_imap()
        try:
            if actual_validity != expected_validity:
                raise RuntimeError("IMAP UID validity changed before acknowledgement")
            status, _ = client.uid("STORE", uid, "+FLAGS.SILENT", r"(\Seen)")
            if status != "OK":
                raise RuntimeError("IMAP acknowledgement failed")
        finally:
            self._logout(client)

    def deliver(self, recipient: str, raw: bytes) -> None:
        if self.smtp_tls_mode == "implicit":
            client: smtplib.SMTP = smtplib.SMTP_SSL(
                self.smtp_host,
                self.smtp_port,
                timeout=30,
                context=self._ssl_context,
            )
        else:
            client = smtplib.SMTP(self.smtp_host, self.smtp_port, timeout=30)
        try:
            if self.smtp_tls_mode == "starttls":
                client.ehlo()
                client.starttls(context=self._ssl_context)
                client.ehlo()
            client.login(self._username, self._password)
            client.sendmail(self.sender, [normalize_email(recipient)], raw)
        finally:
            try:
                client.quit()
            except Exception:
                client.close()

    def close(self) -> None:
        # Connections are intentionally scoped to one operation so shutdown never waits
        # for a long-lived server session.
        return None

    @staticmethod
    def _logout(client: imaplib.IMAP4) -> None:
        try:
            client.logout()
        except Exception:
            try:
                client.shutdown()
            except Exception:
                pass


class MailWorker:
    def __init__(
        self,
        service: EisledgerService,
        adapter: MailboxAdapter,
        poll_interval_seconds: float,
    ):
        self.service = service
        self.adapter = adapter
        self.poll_interval_seconds = poll_interval_seconds
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._thread: threading.Thread | None = None
        self._job_threads: set[threading.Thread] = set()
        self._guard = threading.Lock()
        self._state = {
            "running": False,
            "last_poll_at": None,
            "last_success_at": None,
            "last_error": None,
        }

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self.service.store.recover_outbound_deliveries()
        self.service.store.recover_verification_outbound_deliveries()
        self.service.store.recover_vault_outbound_deliveries()
        self._stop.clear()
        self._wake.clear()
        self._set_state(running=True)
        self._thread = threading.Thread(
            target=self._run, name="eisledger-mail", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        if self._thread:
            self._thread.join(timeout=35)
        self.adapter.close()
        with self._guard:
            job_threads = list(self._job_threads)
        for thread in job_threads:
            thread.join(timeout=35)
        self._set_state(running=False)

    def health(self) -> dict:
        with self._guard:
            return dict(self._state)

    def wake(self) -> None:
        self._wake.set()

    def cycle(self) -> None:
        self._set_state(last_poll_at=utcnow())
        for fetched in self.adapter.fetch_unacknowledged():
            try:
                if fetched.authentication is None:
                    job, _ = self.service.receive_raw_mail(fetched.raw)
                else:
                    job, _ = self.service.receive_raw_mail(
                        fetched.raw, fetched.authentication
                    )
            except (MailParseError, PermissionError, ValueError) as exc:
                reason = str(exc)[:500]
                path = self.service.workspaces.quarantine_inbound(fetched.raw, reason)
                self.service.store.audit(
                    "mail.quarantined",
                    {
                        "reason": reason,
                        "raw_path": path,
                        "authentication_decision": "rejected",
                        "authentication_reason": "ingestion_error",
                    },
                )
                self.adapter.acknowledge(fetched.token)
                continue
            if job and job["status"] == "queued":
                self._start_job(job["id"])
            self.adapter.acknowledge(fetched.token)
        self._deliver_pending()
        self._set_state(last_success_at=utcnow(), last_error=None)

    def _deliver_pending(self) -> None:
        while not self._stop.is_set():
            verification = self.service.store.claim_verification_outbound()
            if verification is not None:
                try:
                    raw = self.service.workspaces.read_control_mail(
                        verification["raw_path"]
                    )
                    self.adapter.deliver(verification["recipient"], raw)
                except Exception as exc:
                    error = f"{type(exc).__name__}: delivery failed"
                    self.service.store.retry_verification_outbound(
                        verification["id"], error
                    )
                    raise
                else:
                    self.service.store.mark_verification_outbound_sent(
                        verification["id"]
                    )
                    self.service.store.audit(
                        "verification.mail_delivered",
                        {"outbound_id": verification["id"]},
                    )
                continue
            outbound = self.service.store.claim_outbound()
            if outbound is not None:
                try:
                    raw = self.service.workspaces.read_outbound(
                        outbound["tenant_id"], outbound["raw_path"]
                    )
                    self.adapter.deliver(outbound["recipient"], raw)
                except Exception as exc:
                    error = f"{type(exc).__name__}: delivery failed"
                    self.service.store.retry_outbound(outbound["id"], error)
                    raise
                else:
                    self.service.store.mark_outbound_sent(outbound["id"])
                    self.service.store.audit(
                        "mail.delivered",
                        {
                            "outbound_id": outbound["id"],
                            "message_id": outbound["external_message_id"],
                        },
                        outbound["tenant_id"],
                    )
                continue
            vault = self.service.store.claim_vault_outbound()
            if vault is None:
                return
            try:
                raw = self.service.workspaces.read_control_mail(vault["raw_path"])
                self.adapter.deliver(vault["recipient"], raw)
            except Exception as exc:
                error = f"{type(exc).__name__}: delivery failed"
                self.service.store.retry_vault_outbound(vault["id"], error)
                raise
            else:
                self.service.store.mark_vault_outbound_sent(vault["id"])
                self.service.store.audit(
                    "vault.mail_delivered", {"outbound_id": vault["id"]}, vault["tenant_id"]
                )

    def _start_job(self, job_id: str) -> None:
        def run() -> None:
            try:
                self.service.process_job(job_id)
            finally:
                with self._guard:
                    self._job_threads.discard(threading.current_thread())

        thread = threading.Thread(target=run, name=f"mail-job-{job_id}", daemon=True)
        with self._guard:
            self._job_threads.add(thread)
        thread.start()

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                self.cycle()
            except Exception as exc:
                self._set_state(last_error=f"{type(exc).__name__}: mailbox operation failed")
            self._wake.wait(self.poll_interval_seconds)
            self._wake.clear()

    def _set_state(self, **values: object) -> None:
        with self._guard:
            self._state.update(values)


def build_mailbox(settings: Settings) -> MailboxAdapter | None:
    settings.validate_mail()
    if settings.mail_mode == "mock":
        return None
    return ImapSmtpMailbox(settings)
