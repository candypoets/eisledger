"""Safety and protocol helpers for the explicitly gated live acceptance test."""

from __future__ import annotations

import contextlib
import hashlib
import imaplib
import json
import os
import re
import secrets
import shlex
import shutil
import smtplib
import sqlite3
import ssl
import subprocess
import tempfile
import threading
from dataclasses import dataclass
from datetime import UTC, datetime
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from pathlib import Path
from time import monotonic
from typing import Callable, Iterator, TypeVar

import docker
import httpx

from eisledger.mail_auth import authentication_decision, authentication_results_evidence


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
LIVE_ROOT = Path(__file__).resolve().parent
# The installation's public vault address (.env.example); the same variable compose.yaml reads.
PUBLIC_VAULT = os.getenv("EISLEDGER_VAULT_BASE_URL", "https://vault.eisledger.example").rstrip("/")
PUBLIC_VAULT_HOST = PUBLIC_VAULT.split("://", 1)[-1]
DATABASE_RE = re.compile(r"^acct_tnt_[a-f0-9]{20}$")
TENANT_RE = re.compile(r"^tnt_[a-f0-9]{20}$")
TOKEN_RE = re.compile(re.escape(PUBLIC_VAULT) + r"/v/([A-Za-z0-9_-]+)")
SECRET_KEY = re.compile(r"(?:PASSWORD|SECRET|TOKEN|API_KEY|PGPASS)", re.IGNORECASE)
T = TypeVar("T")


class LivePreflightError(RuntimeError):
    """A non-secret reason why the test must not perform live effects."""


def utcnow() -> str:
    return datetime.now(UTC).isoformat()


def eventually(
    probe: Callable[[], T | None], *, description: str, timeout: float = 60
) -> T:
    deadline = monotonic() + timeout
    event = threading.Event()
    last_error: Exception | None = None
    while monotonic() < deadline:
        try:
            value = probe()
        except (OSError, sqlite3.Error, httpx.HTTPError, imaplib.IMAP4.error) as exc:
            last_error = exc
        else:
            if value is not None:
                return value
        event.wait(min(0.5, max(0.0, deadline - monotonic())))
    suffix = f" ({type(last_error).__name__})" if last_error else ""
    raise AssertionError(f"Timed out waiting for {description}{suffix}")


def _parse_env_file(path: Path) -> dict[str, str]:
    if not path.is_file():
        raise LivePreflightError("the configured live acceptance environment file is absent")
    if path.stat().st_mode & 0o077:
        raise LivePreflightError("the live acceptance environment file must have mode 0600")
    values: dict[str, str] = {}
    for number, original in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = original.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].lstrip()
        if "=" not in line:
            raise LivePreflightError(f"invalid environment assignment on line {number}")
        key, raw_value = line.split("=", 1)
        key = key.strip()
        if not re.fullmatch(r"[A-Z][A-Z0-9_]*", key):
            raise LivePreflightError(f"invalid environment key on line {number}")
        try:
            parts = shlex.split(raw_value, comments=True, posix=True)
        except ValueError as exc:
            raise LivePreflightError(f"invalid quoted value on line {number}") from exc
        values[key] = " ".join(parts)
    return values


def _read_secret_file(path_value: str, *, relative_to: Path) -> str:
    path = Path(path_value).expanduser()
    if not path.is_absolute():
        path = relative_to / path
    path = path.resolve()
    if not path.is_file():
        raise LivePreflightError("a configured live acceptance secret file is absent")
    if path.stat().st_mode & 0o007:
        raise LivePreflightError(
            "a configured live acceptance secret file must not be world-accessible"
        )
    value = path.read_text(encoding="utf-8").rstrip("\r\n")
    if not value or "\n" in value or "\r" in value:
        raise LivePreflightError(
            "a configured live acceptance secret file must contain one non-empty line"
        )
    return value


def _password_from_deployed_orchestrator(
    container_name: str, *, expected_username: str
) -> str:
    client = docker.from_env()
    try:
        try:
            container = client.containers.get(container_name)
        except docker.errors.NotFound:
            raise LivePreflightError(
                "the configured deployed-mailbox credential container is absent"
            ) from None
        labels = container.attrs.get("Config", {}).get("Labels") or {}
        if labels.get("com.docker.compose.service") != "orchestrator":
            raise LivePreflightError(
                "the configured deployed-mailbox credential source is not an orchestrator"
            )
        environment = dict(
            item.split("=", 1)
            for item in (container.attrs.get("Config", {}).get("Env") or [])
            if "=" in item
        )
        if environment.get("EISLEDGER_MAIL_USERNAME") != expected_username:
            raise LivePreflightError(
                "the deployed-mailbox credential source has a different username"
            )
        password = environment.get("EISLEDGER_MAIL_PASSWORD", "")
        if not password:
            raise LivePreflightError(
                "the deployed-mailbox credential source has no mailbox password"
            )
        return password
    finally:
        client.close()


def _materialize_mail_passwords(values: dict[str, str], *, relative_to: Path) -> None:
    for prefix in ("LIVE_BOOKS", "LIVE_CLIENT"):
        password_key = f"{prefix}_PASSWORD"
        file_key = f"{prefix}_PASSWORD_FILE"
        container_key = f"{prefix}_PASSWORD_DOCKER_CONTAINER"
        configured = [
            key for key in (password_key, file_key, container_key) if values.get(key)
        ]
        if len(configured) != 1:
            raise LivePreflightError(
                f"configure exactly one of {password_key}, {file_key}, or {container_key}"
            )
        if values.get(file_key):
            values[password_key] = _read_secret_file(
                values[file_key], relative_to=relative_to
            )
        elif values.get(container_key):
            if prefix != "LIVE_BOOKS":
                raise LivePreflightError(
                    "only the books mailbox may reuse a deployed orchestrator credential"
                )
            values[password_key] = _password_from_deployed_orchestrator(
                values[container_key], expected_username=values.get(f"{prefix}_USERNAME", "")
            )


def _client_address(values: dict[str, str], run_id: str) -> str:
    fixed = values.get("LIVE_CLIENT_ADDRESS", "")
    template = values.get("LIVE_CLIENT_ADDRESS_TEMPLATE", "")
    if bool(fixed) == bool(template):
        raise LivePreflightError(
            "configure exactly one of LIVE_CLIENT_ADDRESS or LIVE_CLIENT_ADDRESS_TEMPLATE"
        )
    if fixed:
        address = fixed
    else:
        if template.count("{run_id}") != 1:
            raise LivePreflightError(
                "LIVE_CLIENT_ADDRESS_TEMPLATE must contain {run_id} exactly once"
            )
        try:
            address = template.format(run_id=run_id)
        except (KeyError, ValueError) as exc:
            raise LivePreflightError(
                "LIVE_CLIENT_ADDRESS_TEMPLATE contains an unsupported placeholder"
            ) from exc
    if "@" not in address or address == values.get("LIVE_BOOKS_SENDER"):
        raise LivePreflightError("the test sender is not a distinct email address")
    return address


@dataclass(frozen=True)
class LiveConfig:
    values: dict[str, str]
    source: Path
    run_id: str
    client_address: str

    @classmethod
    def load(cls, run_id: str) -> "LiveConfig":
        source_value = os.getenv("EISLEDGER_LIVE_ACCEPTANCE_ENV_FILE", "")
        if not source_value:
            raise LivePreflightError(
                "EISLEDGER_LIVE_ACCEPTANCE_ENV_FILE is not set to a controlled credential file"
            )
        source = Path(source_value).expanduser().resolve()
        values = _parse_env_file(source)
        _materialize_mail_passwords(values, relative_to=source.parent)
        required = {
            "LIVE_ACCEPTANCE_BOOKS_MAILBOX_MODE",
            "LIVE_ACCEPTANCE_PUBLIC_VAULT_EXCLUSIVE",
            "LIVE_ACCEPTANCE_ALLOW_DATABASE_DROP",
            "LIVE_BOOKS_IMAP_HOST",
            "LIVE_BOOKS_IMAP_PORT",
            "LIVE_BOOKS_IMAP_TLS_MODE",
            "LIVE_BOOKS_SMTP_HOST",
            "LIVE_BOOKS_SMTP_PORT",
            "LIVE_BOOKS_SMTP_TLS_MODE",
            "LIVE_BOOKS_USERNAME",
            "LIVE_BOOKS_PASSWORD",
            "LIVE_BOOKS_MAILBOX",
            "LIVE_BOOKS_SENDER",
            "LIVE_BOOKS_AUTHENTICATION_MODE",
            "LIVE_BOOKS_TRUSTED_AUTHSERV_IDS",
            "LIVE_BOOKS_AUTH_RESULTS_RECEIVER_GUARANTEE",
            "LIVE_CLIENT_IMAP_HOST",
            "LIVE_CLIENT_IMAP_PORT",
            "LIVE_CLIENT_IMAP_TLS_MODE",
            "LIVE_CLIENT_SMTP_HOST",
            "LIVE_CLIENT_SMTP_PORT",
            "LIVE_CLIENT_SMTP_TLS_MODE",
            "LIVE_CLIENT_USERNAME",
            "LIVE_CLIENT_PASSWORD",
            "LIVE_CLIENT_MAILBOX",
            "LIVE_CLIENT_EXPECTED_AUTH_DOMAIN",
            "LIVE_CODEX_HOME",
            "LIVE_AGENT_BASE_IMAGE",
            "LIVE_AGENT_EGRESS_NETWORK",
            "LIVE_ODOO_URL",
            "LIVE_ODOO_API_NETWORK",
            "LIVE_ODOO_BOOTSTRAP_IMAGE",
            "LIVE_ODOO_BOOTSTRAP_NETWORK",
            "LIVE_ODOO_HOST_ENV_FILE",
            "LIVE_ODOO_HOST_DATA",
            "LIVE_TRAEFIK_NETWORK",
            "LIVE_DEPLOYED_ORCHESTRATOR_CONTAINER",
            "LIVE_DEPLOYED_VAULT_CONTAINER",
            "LIVE_DEPLOYED_DATA_ROOT",
        }
        missing = sorted(key for key in required if not values.get(key))
        if missing:
            raise LivePreflightError(
                "live acceptance configuration is incomplete: " + ", ".join(missing)
            )
        for flag in (
            "LIVE_ACCEPTANCE_PUBLIC_VAULT_EXCLUSIVE",
            "LIVE_ACCEPTANCE_ALLOW_DATABASE_DROP",
        ):
            if values[flag] != "YES":
                raise LivePreflightError(f"{flag} must be exactly YES")
        if values["LIVE_ACCEPTANCE_BOOKS_MAILBOX_MODE"] != "deployed_running":
            raise LivePreflightError(
                "Layer 3 requires LIVE_ACCEPTANCE_BOOKS_MAILBOX_MODE=deployed_running"
            )
        client_address = _client_address(values, run_id)
        return cls(values=values, source=source, run_id=run_id, client_address=client_address)

    def path(self, key: str) -> Path:
        return Path(self.values[key]).expanduser().resolve()

    def secret_values(self) -> list[str]:
        return [value for key, value in self.values.items() if SECRET_KEY.search(key) and value]


@dataclass(frozen=True)
class MailRecord:
    uid: str
    raw: bytes
    seen: bool


class RealMailbox:
    def __init__(
        self,
        *,
        imap_host: str,
        imap_port: int,
        imap_tls: str,
        smtp_host: str,
        smtp_port: int,
        smtp_tls: str,
        username: str,
        password: str,
        mailbox: str,
    ) -> None:
        self.imap_host = imap_host
        self.imap_port = imap_port
        self.imap_tls = imap_tls
        self.smtp_host = smtp_host
        self.smtp_port = smtp_port
        self.smtp_tls = smtp_tls
        self.username = username
        self.password = password
        self.mailbox = mailbox

    @classmethod
    def from_config(cls, config: LiveConfig, prefix: str) -> "RealMailbox":
        values = config.values
        return cls(
            imap_host=values[f"LIVE_{prefix}_IMAP_HOST"],
            imap_port=int(values[f"LIVE_{prefix}_IMAP_PORT"]),
            imap_tls=values[f"LIVE_{prefix}_IMAP_TLS_MODE"],
            smtp_host=values[f"LIVE_{prefix}_SMTP_HOST"],
            smtp_port=int(values[f"LIVE_{prefix}_SMTP_PORT"]),
            smtp_tls=values[f"LIVE_{prefix}_SMTP_TLS_MODE"],
            username=values[f"LIVE_{prefix}_USERNAME"],
            password=values[f"LIVE_{prefix}_PASSWORD"],
            mailbox=values[f"LIVE_{prefix}_MAILBOX"],
        )

    @contextlib.contextmanager
    def imap(self) -> Iterator[imaplib.IMAP4]:
        if self.imap_tls in {"ssl", "implicit"}:
            client: imaplib.IMAP4 = imaplib.IMAP4_SSL(
                self.imap_host, self.imap_port, timeout=15
            )
        elif self.imap_tls in {"starttls", "plain"}:
            client = imaplib.IMAP4(self.imap_host, self.imap_port, timeout=15)
            if self.imap_tls == "starttls":
                client.starttls(ssl_context=ssl.create_default_context())
        else:
            raise LivePreflightError("unsupported live IMAP TLS mode")
        try:
            client.login(self.username, self.password)
            status, _ = client.select(self.mailbox)
            if status != "OK":
                raise LivePreflightError("the dedicated IMAP mailbox could not be selected")
            yield client
        finally:
            try:
                client.logout()
            except Exception:
                client.shutdown()

    @contextlib.contextmanager
    def smtp(self) -> Iterator[smtplib.SMTP]:
        if self.smtp_tls in {"ssl", "implicit"}:
            client: smtplib.SMTP = smtplib.SMTP_SSL(
                self.smtp_host, self.smtp_port, timeout=15
            )
        elif self.smtp_tls in {"starttls", "plain"}:
            client = smtplib.SMTP(self.smtp_host, self.smtp_port, timeout=15)
            if self.smtp_tls == "starttls":
                client.starttls(context=ssl.create_default_context())
        else:
            raise LivePreflightError("unsupported live SMTP TLS mode")
        try:
            client.login(self.username, self.password)
            yield client
        finally:
            try:
                client.quit()
            except Exception:
                client.close()

    def authenticate(self) -> None:
        with self.imap(), self.smtp() as smtp:
            if smtp.noop()[0] != 250:
                raise LivePreflightError("the dedicated SMTP endpoint rejected NOOP")

    def records(self) -> list[MailRecord]:
        with self.imap() as client:
            status, data = client.uid("SEARCH", None, "ALL")
            if status != "OK":
                raise RuntimeError("dedicated mailbox search failed")
            records: list[MailRecord] = []
            for uid in (data[0] or b"").split():
                status, response = client.uid("FETCH", uid, "(FLAGS BODY.PEEK[])")
                if status != "OK":
                    raise RuntimeError("dedicated mailbox fetch failed")
                item = next((part for part in response if isinstance(part, tuple)), None)
                if item is None:
                    raise RuntimeError("dedicated mailbox returned malformed MIME data")
                records.append(MailRecord(uid.decode("ascii"), item[1], b"\\Seen" in item[0]))
            return records

    def unseen_count(self) -> int:
        with self.imap() as client:
            status, data = client.uid("SEARCH", None, "UNSEEN")
            if status != "OK":
                raise RuntimeError("dedicated mailbox unseen search failed")
            return len((data[0] or b"").split())

    def send(self, sender: str, recipient: str, raw: bytes) -> None:
        with self.smtp() as client:
            refused = client.sendmail(sender, [recipient], raw)
        if refused:
            raise RuntimeError("the dedicated SMTP endpoint refused the acceptance recipient")

    def acknowledge(self, uid: str) -> None:
        with self.imap() as client:
            status, _ = client.uid("STORE", uid, "+FLAGS.SILENT", r"(\Seen)")
            if status != "OK":
                raise RuntimeError("could not acknowledge dedicated test mail")

    def append_for_replay(self, raw: bytes) -> None:
        """Append already receiver-authenticated MIME for adapter idempotency testing."""
        with self.imap() as client:
            status, _ = client.append(self.mailbox, None, None, raw)
            if status != "OK":
                raise RuntimeError("dedicated mailbox rejected the controlled replay")

    def delete_message_ids(self, message_ids: set[str]) -> None:
        if not message_ids:
            return
        with self.imap() as client:
            status, data = client.uid("SEARCH", None, "ALL")
            if status != "OK":
                return
            for uid in (data[0] or b"").split():
                status, response = client.uid("FETCH", uid, "(BODY.PEEK[HEADER.FIELDS (MESSAGE-ID)])")
                if status != "OK":
                    continue
                item = next((part for part in response if isinstance(part, tuple)), None)
                if item is None:
                    continue
                parsed = BytesParser(policy=policy.default).parsebytes(item[1])
                if str(parsed.get("Message-ID") or "") in message_ids:
                    client.uid("STORE", uid, "+FLAGS.SILENT", r"(\Deleted)")
            client.expunge()


def parsed(raw: bytes):
    return BytesParser(policy=policy.default).parsebytes(raw)


def plaintext(raw: bytes) -> str:
    part = parsed(raw).get_body(preferencelist=("plain",))
    if part is None:
        return ""
    return str(part.get_content())


def message_ids(raw: bytes) -> tuple[str, ...]:
    message = parsed(raw)
    return tuple(
        value
        for header in ("Message-ID", "In-Reply-To", "References")
        for value in re.findall(r"<[^>]+>", str(message.get(header) or ""))
    )


def make_message(
    *,
    sender: str,
    recipient: str,
    message_id: str,
    subject: str,
    body: str,
    references: tuple[str, ...] = (),
    attachment: tuple[str, bytes] | None = None,
) -> bytes:
    message = EmailMessage()
    message["From"] = f"Eisledger Synthetic Acceptance <{sender}>"
    message["To"] = recipient
    message["Message-ID"] = message_id
    message["Subject"] = subject
    if references:
        message["In-Reply-To"] = references[-1]
        message["References"] = " ".join(references)
    message.set_content(body)
    if attachment:
        message.add_attachment(
            attachment[1], maintype="application", subtype="pdf", filename=attachment[0]
        )
    return message.as_bytes(policy=policy.default)


def validate_client_loopback(
    config: LiveConfig,
    mailbox: RealMailbox,
    message_id: str,
    *,
    timeout: float = 120,
) -> str:
    """Prove the synthetic From address can also receive its threaded reply.

    This uses only the controlled client mailbox. It must run before Odoo
    inventory or any paid agent job, especially when an address template or
    alias is configured.
    """
    raw = make_message(
        sender=config.client_address,
        recipient=config.client_address,
        message_id=message_id,
        subject="Synthetic Eisledger live-acceptance loopback preflight",
        body="Synthetic mailbox reachability and sender-authentication probe only.",
    )
    try:
        mailbox.send(config.client_address, config.client_address, raw)

        def exact_record() -> MailRecord | None:
            matches = [
                record
                for record in mailbox.records()
                if str(parsed(record.raw).get("Message-ID") or "") == message_id
            ]
            if len(matches) > 1:
                raise LivePreflightError(
                    "the dedicated client loopback Message-ID was delivered more than once"
                )
            return matches[0] if matches else None

        try:
            record = eventually(
                exact_record,
                description="dedicated client loopback delivery",
                timeout=timeout,
            )
        except AssertionError:
            raise LivePreflightError(
                "the dedicated client address cannot receive its own threaded replies"
            ) from None
        trusted_ids = tuple(
            value.strip().lower()
            for value in config.values["LIVE_BOOKS_TRUSTED_AUTHSERV_IDS"].split(",")
            if value.strip()
        )
        evidence = authentication_results_evidence(record.raw, trusted_ids)
        decision, reason = authentication_decision(
            config.client_address, evidence, enrollment=True
        )
        if decision != "enrollment_pass":
            raise LivePreflightError(
                "the dedicated client loopback lacks receiver-trusted aligned authentication"
            )
        return reason
    finally:
        # The outer exact-ID cleanup repeats this if delivery races the timeout.
        mailbox.delete_message_ids({message_id})


def synthetic_image_pdf(directory: Path, document_number: str) -> tuple[Path, dict[str, str]]:
    facts = {
        "document_number": document_number,
        "date": "2026-08-15",
        "counterparty": "Northstar Test Supplies S.A.",
        "currency": "EUR",
        "net": "1000.00",
        "vat_rate": "17%",
        "vat": "170.00",
        "gross": "1170.00",
        "due_date": "2026-09-14",
        "ambiguous": "Cost category field: office equipment / repair (ambiguous).",
    }
    lines = [
        "SYNTHETIC TEST DOCUMENT — NOT A REAL INVOICE",
        "",
        f"Document number: {facts['document_number']}",
        f"Document date: {facts['date']}",
        f"Counterparty: {facts['counterparty']}",
        f"Net amount: EUR {facts['net']}",
        f"VAT rate: {facts['vat_rate']}",
        f"VAT amount: EUR {facts['vat']}",
        f"Gross amount: EUR {facts['gross']}",
        f"Due date: {facts['due_date']}",
        "",
        facts["ambiguous"],
        "",
        "Generated solely for the Eisledger controlled live acceptance run.",
    ]
    image_path = directory / "synthetic-invoice.jpg"
    rendered = subprocess.run(
        [
            "convert",
            "-size",
            "1654x2339",
            "xc:white",
            "-fill",
            "black",
            "-font",
            "DejaVu-Sans",
            "-pointsize",
            "34",
            "-gravity",
            "NorthWest",
            "-annotate",
            "+100+120",
            "\n".join(lines),
            "-colorspace",
            "Gray",
            "-quality",
            "90",
            str(image_path),
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        check=False,
    )
    if rendered.returncode != 0:
        raise RuntimeError("could not render the bounded synthetic acceptance image")
    jpeg = image_path.read_bytes()
    if len(jpeg) > 4_000_000:
        raise AssertionError("synthetic acceptance image exceeded its 4 MB bound")
    content = b"q\n1654 0 0 2339 0 0 cm\n/Im0 Do\nQ\n"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 1654 2339] /Resources << /XObject << /Im0 5 0 R >> >> /Contents 4 0 R >>",
        b"<< /Length " + str(len(content)).encode() + b" >>\nstream\n" + content + b"endstream",
        b"<< /Type /XObject /Subtype /Image /Width 1654 /Height 2339 /ColorSpace /DeviceGray /BitsPerComponent 8 /Filter /DCTDecode /Length "
        + str(len(jpeg)).encode()
        + b" >>\nstream\n"
        + jpeg
        + b"\nendstream",
    ]
    pdf = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for number, obj in enumerate(objects, 1):
        offsets.append(len(pdf))
        pdf.extend(f"{number} 0 obj\n".encode() + obj + b"\nendobj\n")
    xref = len(pdf)
    pdf.extend(f"xref\n0 {len(objects) + 1}\n".encode())
    pdf.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        pdf.extend(f"{offset:010d} 00000 n \n".encode())
    pdf.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    )
    pdf_path = directory / "synthetic-image-only-invoice.pdf"
    pdf_path.write_bytes(pdf)
    text_check = subprocess.run(
        ["pdftotext", str(pdf_path), "-"], capture_output=True, check=False
    )
    if text_check.returncode != 0 or text_check.stdout.strip():
        raise AssertionError("the synthetic PDF is not a valid image-only PDF")
    return pdf_path, facts


class OdooAdmin:
    def __init__(self, config: LiveConfig, run_root: Path) -> None:
        self.config = config
        self.run_root = run_root
        self.client = docker.from_env()

    def close(self) -> None:
        self.client.close()

    def _redact(self, value: str) -> str:
        for secret in self.config.secret_values():
            value = value.replace(secret, "[redacted]")
        return TOKEN_RE.sub(f"{PUBLIC_VAULT}/v/[redacted]", value)

    def call(self, *arguments: str, writable_data: bool = False) -> dict:
        volumes = {
            str(LIVE_ROOT): {"bind": "/acceptance", "mode": "ro"},
            str(self.config.path("LIVE_ODOO_HOST_ENV_FILE")): {
                "bind": "/run/secrets/odoo.env",
                "mode": "ro",
            },
        }
        if writable_data:
            volumes[str(self.config.path("LIVE_ODOO_HOST_DATA"))] = {
                "bind": "/var/lib/odoo",
                "mode": "rw",
            }
            proof = (self.run_root / "cleanup-proof.json").resolve()
            if proof.parent != self.run_root.resolve() or not proof.is_file():
                raise LivePreflightError("the exact cleanup proof file is absent")
            volumes[str(proof)] = {
                "bind": "/run/live-acceptance/cleanup-proof.json",
                "mode": "ro",
            }
        try:
            output = self.client.containers.run(
                image=self.config.values["LIVE_ODOO_BOOTSTRAP_IMAGE"],
                command=list(arguments),
                entrypoint=["/bin/sh", "/acceptance/odoo-admin-entrypoint.sh"],
                network=self.config.values["LIVE_ODOO_BOOTSTRAP_NETWORK"],
                volumes=volumes,
                remove=True,
                stdout=True,
                stderr=False,
                labels={
                    "com.eisledger.role": "live-acceptance-odoo-admin",
                    "com.eisledger.run": self.config.run_id,
                },
            )
        except Exception as exc:
            detail = ""
            if isinstance(exc, docker.errors.ContainerError):
                error_output = exc.stderr or b""
                if isinstance(error_output, bytes):
                    error_output = error_output.decode("utf-8", errors="replace")
                detail = self._redact(str(error_output)[-1000:]).strip()
            raise LivePreflightError(
                f"the narrow Odoo admin helper failed ({type(exc).__name__})"
                + (f": {detail}" if detail else "")
            ) from None
        try:
            return json.loads(output.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise LivePreflightError("the Odoo admin helper returned invalid evidence") from None

    def inventory(self) -> set[str]:
        return set(self.call("inventory")["databases"])

    def fingerprint(self, databases: set[str]) -> dict:
        return self.call("fingerprint", json.dumps(sorted(databases)))["fingerprint"]

    def counts(self, database: str) -> dict:
        return self.call("counts", database)["counts"]

    def records(self, database: str, document_number: str) -> list[dict]:
        return self.call("records", database, document_number)["records"]

    def drop_proved(self, proof: Path) -> dict:
        # Docker preserves bind-mounted file modes. The helper runs as Odoo's
        # unprivileged UID, so expose this non-secret proof read-only only for
        # the duration of the narrow cleanup call.
        proof.chmod(0o444)
        try:
            return self.call(
                "drop-proved",
                f"/run/live-acceptance/{proof.name}",
                writable_data=True,
            )
        finally:
            proof.chmod(0o600)


class AgentContainerObserver:
    def __init__(self, run_root: Path, run_id: str) -> None:
        self.run_root = run_root.resolve()
        self.run_id = run_id
        self.snapshots: list[dict] = []
        self.errors: list[str] = []
        self.ready = threading.Event()
        self.changed = threading.Event()
        self.client = docker.from_env()
        self.stream = None
        self.thread = threading.Thread(target=self._watch, daemon=True)

    def start(self) -> None:
        self.thread.start()
        if not self.ready.wait(5):
            raise AssertionError("Docker agent observer did not start")

    def _watch(self) -> None:
        try:
            self.stream = self.client.api.events(
                decode=True,
                filters={"type": "container", "event": "start", "label": "com.eisledger.role=agent-job"},
            )
            self.ready.set()
            for event in self.stream:
                try:
                    attrs = self.client.api.inspect_container(str(event.get("id") or ""))
                    mounts = attrs.get("Mounts") or []
                    sources = [
                        Path(item["Source"]).resolve()
                        for item in mounts
                        if item.get("Type") == "bind" and item.get("Source")
                    ]
                    if not any(source == self.run_root or self.run_root in source.parents for source in sources):
                        continue
                    self.snapshots.append(
                        {
                            "job_id": (attrs.get("Config", {}).get("Labels") or {}).get(
                                "com.eisledger.job"
                            ),
                            "image": attrs["Config"]["Image"],
                            "environment": attrs["Config"].get("Env") or [],
                            "host_config": attrs["HostConfig"],
                            "mounts": mounts,
                            "networks": sorted(attrs["NetworkSettings"]["Networks"]),
                        }
                    )
                except Exception as exc:
                    self.errors.append(type(exc).__name__)
                finally:
                    self.changed.set()
        except Exception as exc:
            self.errors.append(type(exc).__name__)
            self.ready.set()

    def wait_count(self, count: int, timeout: float) -> list[dict]:
        def probe() -> list[dict] | None:
            if self.errors:
                raise AssertionError("agent container boundary observation failed")
            return list(self.snapshots) if len(self.snapshots) >= count else None

        return eventually(probe, description=f"{count} agent container starts", timeout=timeout)

    def wait_job(self, job_id: str, timeout: float) -> dict:
        def probe() -> dict | None:
            if self.errors:
                raise AssertionError("agent container boundary observation failed")
            return next(
                (item for item in self.snapshots if item.get("job_id") == job_id),
                None,
            )

        return eventually(probe, description=f"agent container for {job_id}", timeout=timeout)

    def close(self) -> None:
        if self.stream is not None:
            self.stream.close()
        self.client.close()
        self.thread.join(timeout=2)


class LiveStack:
    def __init__(self, config: LiveConfig, run_root: Path) -> None:
        self.config = config
        self.fixture_root = run_root.resolve()
        self.run_root = config.path("LIVE_DEPLOYED_DATA_ROOT")
        self.images = {
            "orchestrator": "",
            "agent": config.values["LIVE_AGENT_BASE_IMAGE"],
            "vault": "",
        }

    @property
    def database_path(self) -> Path:
        return self.run_root / "control" / "eisledger.sqlite3"

    def _redact(self, value: str) -> str:
        for secret in self.config.secret_values():
            value = value.replace(secret, "[redacted]")
        value = TOKEN_RE.sub(f"{PUBLIC_VAULT}/v/[redacted]", value)
        value = re.sub(
            r"(?i)(password|api[_-]?key|session|token)([\"'=:\s]+)[^\s,}\"]+",
            r"\1\2[redacted]",
            value,
        )
        return value

    def validate_config(self) -> None:
        client = docker.from_env()
        try:
            orchestrator = client.containers.get(
                self.config.values["LIVE_DEPLOYED_ORCHESTRATOR_CONTAINER"]
            )
        except docker.errors.NotFound:
            client.close()
            raise LivePreflightError("the deployed Eisledger orchestrator is absent") from None
        environment = dict(
            item.split("=", 1)
            for item in (orchestrator.attrs.get("Config", {}).get("Env") or [])
            if "=" in item
        )
        expected = {
            "EISLEDGER_AGENT_IMAGE": self.config.values["LIVE_AGENT_BASE_IMAGE"],
            "EISLEDGER_AGENT_RUNTIME": "docker",
            "EISLEDGER_AGENT_ENGINE": "codex",
            "EISLEDGER_AGENT_NETWORK": self.config.values["LIVE_ODOO_API_NETWORK"],
            "EISLEDGER_AGENT_EGRESS_NETWORK": self.config.values[
                "LIVE_AGENT_EGRESS_NETWORK"
            ],
            "EISLEDGER_HOST_CODEX_HOME": str(
                self.config.path("LIVE_CODEX_HOME")
            ),
            "EISLEDGER_ODOO_PROVISIONER": "live",
            "EISLEDGER_ODOO_URL": self.config.values["LIVE_ODOO_URL"],
            "EISLEDGER_MAIL_MODE": "imap_smtp",
            "EISLEDGER_MAIL_AUTHENTICATION_MODE": "authentication_results",
            "EISLEDGER_MAIL_AUTH_RESULTS_RECEIVER_GUARANTEE": "receiver_strips_forged",
            "EISLEDGER_VAULT_BASE_URL": PUBLIC_VAULT,
        }
        try:
            if not orchestrator.attrs.get("State", {}).get("Running"):
                raise LivePreflightError("the deployed Eisledger orchestrator is not running")
            if any(environment.get(key) != value for key, value in expected.items()):
                raise LivePreflightError("the deployed orchestrator adapter contract is not exact")
            mounts = orchestrator.attrs.get("Mounts") or []
            data_mount = next(
                (item for item in mounts if item.get("Destination") == "/data"), None
            )
            if (
                data_mount is None
                or Path(data_mount.get("Source", "")).resolve() != self.run_root
            ):
                raise LivePreflightError("the deployed orchestrator data root is not exact")
            if not any(
                item.get("Source") == "/var/run/docker.sock" for item in mounts
            ):
                raise LivePreflightError("the deployed orchestrator lacks its Docker boundary")
            actual_networks = set(orchestrator.attrs["NetworkSettings"]["Networks"])
            required_networks = {
                "eisledger_default",
                self.config.values["LIVE_ODOO_API_NETWORK"],
            }
            if actual_networks != required_networks:
                raise LivePreflightError(
                    "the deployed orchestrator network set cannot publish the Odoo vault projection"
                )
            self.images["orchestrator"] = orchestrator.attrs["Config"]["Image"]
            vault = client.containers.get(
                self.config.values["LIVE_DEPLOYED_VAULT_CONTAINER"]
            )
            if not vault.attrs.get("State", {}).get("Running"):
                raise LivePreflightError("the deployed Eisledger vault is not running")
            self.images["vault"] = vault.attrs["Config"]["Image"]
        except docker.errors.NotFound:
            raise LivePreflightError("the deployed Eisledger vault is absent") from None
        finally:
            client.close()

    def build_and_start(self) -> None:
        self.validate_config()
        health_check = (
            "import json,sys,urllib.request; "
            "v=json.load(urllib.request.urlopen('http://127.0.0.1:8080/health',timeout=3)); "
            "m=v.get('mail',{}); "
            "a=m.get('authentication',{}); "
            "sys.exit(0 if v.get('agent_runtime')=='docker' and "
            "v.get('agent_engine')=='codex' and v.get('odoo_provisioner')=='live' and "
            "m.get('mode')=='imap_smtp' and m.get('running') is True and "
            "a.get('mode')=='authentication_results' and "
            "a.get('required') is True and "
            "a.get('trusted_boundary_configured') is True and "
            "m.get('last_success_at') else 1)"
        )

        def orchestrator_ready() -> bool | None:
            result = subprocess.run(
                [
                    "docker",
                    "exec",
                    self.config.values["LIVE_DEPLOYED_ORCHESTRATOR_CONTAINER"],
                    "python",
                    "-c",
                    health_check,
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
            return True if result.returncode == 0 else None

        eventually(
            orchestrator_ready,
            description="the deployed Eisledger orchestrator and mail worker",
            timeout=90,
        )

        def ready() -> bool | None:
            response = httpx.get(f"{PUBLIC_VAULT}/health", timeout=5)
            if response.status_code != 200:
                return None
            health = response.json()
            return True if health.get("status") == "ok" else None

        eventually(ready, description="the public live acceptance vault", timeout=90)
        self.assert_isolation()

    def rows(self, query: str, parameters: tuple = ()) -> list[dict]:
        connection = sqlite3.connect(self.database_path, timeout=2)
        connection.row_factory = sqlite3.Row
        try:
            return [dict(row) for row in connection.execute(query, parameters).fetchall()]
        finally:
            connection.close()

    def cleanup_control_tenant(
        self,
        *,
        tenant_id: str | None,
        database: str | None,
        email: str,
        message_ids: set[str],
    ) -> dict:
        """Remove only the exactly proved synthetic tenant from deployed control state."""
        if tenant_id is not None and not TENANT_RE.fullmatch(tenant_id):
            raise RuntimeError("refused control cleanup for an invalid tenant ID")
        if database is not None and database != f"acct_{tenant_id}":
            raise RuntimeError("refused control cleanup for a mismatched database")
        connection = sqlite3.connect(self.database_path, timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        job_ids: list[str] = []
        subject_ids: list[str] = []
        control_paths: set[str] = set()
        try:
            connection.execute("BEGIN IMMEDIATE")
            tenants = connection.execute(
                "SELECT * FROM tenants WHERE email = ?", (email,)
            ).fetchall()
            if tenant_id is None:
                if tenants:
                    raise RuntimeError("unexpected tenant appeared during partial cleanup")
            elif (
                len(tenants) != 1
                or tenants[0]["id"] != tenant_id
                or tenants[0]["odoo_database"] != database
            ):
                raise RuntimeError("control cleanup tenant identity proof failed")
            if tenant_id is not None:
                jobs = connection.execute(
                    "SELECT id, status FROM jobs WHERE tenant_id = ?", (tenant_id,)
                ).fetchall()
                if any(row["status"] in {"queued", "running"} for row in jobs):
                    raise RuntimeError("refused to clean a tenant with active jobs")
                job_ids = [row["id"] for row in jobs]
                accepted_ids = {
                    row[0]
                    for row in connection.execute(
                        "SELECT external_message_id FROM messages WHERE tenant_id = ?",
                        (tenant_id,),
                    )
                }
                if not accepted_ids.issubset(message_ids):
                    raise RuntimeError("tenant contains a message outside this acceptance run")
                subject_ids = [
                    row[0]
                    for row in connection.execute(
                        "SELECT id FROM vault_subjects WHERE tenant_id = ?", (tenant_id,)
                    )
                ]
            for table, predicate, parameters in (
                ("messages", "tenant_id = ?", (tenant_id,)),
                ("outbound_deliveries", "purpose = 'accounting' AND tenant_id = ?", (tenant_id,)),
                ("inbound_authentication_decisions", "normalized_from = ?", (email,)),
                ("onboarding_inbound_messages", "sender = ?", (email,)),
                ("outbound_deliveries", "purpose = 'verification' AND challenge_id IN (SELECT id FROM verification_challenges WHERE email = ?)", (email,)),
                ("outbound_deliveries", "purpose = 'vault' AND tenant_id = ?", (tenant_id,)),
            ):
                if tenant_id is None and "tenant_id" in predicate:
                    continue
                try:
                    rows = connection.execute(
                        f"SELECT raw_path FROM {table} WHERE {predicate}", parameters
                    ).fetchall()
                except sqlite3.OperationalError:
                    continue
                control_paths.update(row[0] for row in rows if row[0])

            if tenant_id is not None:
                connection.execute(
                    "DELETE FROM vault_sessions WHERE tenant_id = ?", (tenant_id,)
                )
                connection.execute(
                    """DELETE FROM vault_access_grants WHERE link_id IN
                       (SELECT id FROM vault_magic_links WHERE tenant_id = ?)""",
                    (tenant_id,),
                )
                connection.execute(
                    "DELETE FROM outbound_deliveries WHERE purpose = 'vault' AND tenant_id = ?", (tenant_id,)
                )
                connection.execute(
                    "DELETE FROM vault_magic_links WHERE tenant_id = ?", (tenant_id,)
                )
                connection.execute(
                    "DELETE FROM vault_subjects WHERE tenant_id = ?", (tenant_id,)
                )
                connection.execute(
                    "DELETE FROM outbound_deliveries WHERE purpose = 'accounting' AND tenant_id = ?", (tenant_id,)
                )
                connection.execute("DELETE FROM jobs WHERE tenant_id = ?", (tenant_id,))
                connection.execute("DELETE FROM messages WHERE tenant_id = ?", (tenant_id,))
            connection.execute(
                "DELETE FROM sender_authentication_profiles WHERE routing_email = ?",
                (email,),
            )
            connection.execute(
                "DELETE FROM routing_identities WHERE email = ?", (email,)
            )
            connection.execute(
                "DELETE FROM inbound_authentication_decisions WHERE normalized_from = ?",
                (email,),
            )
            challenge_ids = [
                row[0]
                for row in connection.execute(
                    "SELECT id FROM verification_challenges WHERE email = ?", (email,)
                )
            ]
            connection.execute(
                """DELETE FROM outbound_deliveries WHERE purpose = 'verification' AND challenge_id IN
                   (SELECT id FROM verification_challenges WHERE email = ?)""",
                (email,),
            )
            connection.execute(
                "DELETE FROM verification_challenges WHERE email = ?", (email,)
            )
            connection.execute(
                "DELETE FROM onboarding_inbound_messages WHERE sender = ?", (email,)
            )
            identifiers = [
                value
                for value in [tenant_id, *job_ids, *challenge_ids, *message_ids]
                if value
            ]
            if tenant_id is not None:
                connection.execute(
                    "DELETE FROM audit_events WHERE tenant_id = ?", (tenant_id,)
                )
                connection.execute("DELETE FROM tenants WHERE id = ?", (tenant_id,))
            for identifier in identifiers:
                connection.execute(
                    "DELETE FROM audit_events WHERE instr(details_json, ?) > 0",
                    (identifier,),
                )
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()

        for value in sorted(control_paths):
            path = (self.run_root / value).resolve()
            if self.run_root not in path.parents or not path.is_file():
                continue
            path.unlink()
        for job_id in job_ids:
            target = (self.run_root / "jobs" / job_id).resolve()
            if target.parent != (self.run_root / "jobs").resolve():
                raise RuntimeError("job cleanup target escaped the deployed data root")
            shutil.rmtree(target, ignore_errors=True)
        if tenant_id is not None:
            for parent in ("tenants", "secrets/tenants"):
                target = (self.run_root / parent / tenant_id).resolve()
                if target.parent != (self.run_root / parent).resolve():
                    raise RuntimeError("tenant cleanup target escaped the deployed data root")
                shutil.rmtree(target, ignore_errors=True)
        if subject_ids:
            client = docker.from_env()
            try:
                vault = client.containers.get(
                    self.config.values["LIVE_DEPLOYED_VAULT_CONTAINER"]
                )
                mount = next(
                    item
                    for item in vault.attrs.get("Mounts") or []
                    if item.get("Destination") == "/vault-public"
                )
                subjects_root = Path(mount["Source"]).resolve() / "subjects"
                for subject_id in subject_ids:
                    if not TENANT_RE.fullmatch(subject_id.replace("vsub_", "tnt_", 1)):
                        raise RuntimeError("vault subject cleanup ID is invalid")
                    target = (subjects_root / subject_id).resolve()
                    if target.parent != subjects_root:
                        raise RuntimeError("vault cleanup target escaped its volume")
                    shutil.rmtree(target, ignore_errors=True)
            finally:
                client.close()
        return {
            "tenant_removed": tenant_id is not None,
            "jobs_removed": len(job_ids),
            "subjects_removed": len(subject_ids),
        }

    def assert_isolation(self) -> None:
        client = docker.from_env()
        try:
            orchestrator = client.containers.get(
                self.config.values["LIVE_DEPLOYED_ORCHESTRATOR_CONTAINER"]
            )
            mounts = orchestrator.attrs.get("Mounts") or []
            if not any(item.get("Source") == "/var/run/docker.sock" for item in mounts):
                raise AssertionError("deployed orchestrator Docker boundary is missing")
        finally:
            client.close()

    def stop_services(self) -> None:
        return None

    def diagnostics(self, evidence_path: Path) -> None:
        result = subprocess.run(
            [
                "docker",
                "logs",
                "--tail",
                "300",
                self.config.values["LIVE_DEPLOYED_ORCHESTRATOR_CONTAINER"],
            ],
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
        )
        evidence_path.write_text(self._redact(result.stdout[-30000:]), encoding="utf-8")
        evidence_path.chmod(0o600)

    def down(self) -> None:
        return None


def validate_agent_boundary(snapshot: dict, stack: LiveStack, config: LiveConfig) -> None:
    if snapshot["image"] != stack.images["agent"]:
        raise AssertionError("agent job did not use the configured production image")
    mounts = {item["Destination"]: item for item in snapshot["mounts"]}
    expected = {"/workspace", "/run/job", "/run/codex", "/run/secrets/odoo.json"}
    if set(mounts) != expected:
        raise AssertionError("agent job received an unexpected mount set")
    if any(item.get("Source") == "/var/run/docker.sock" for item in mounts.values()):
        raise AssertionError("agent job received the Docker socket")
    for destination in ("/workspace", "/run/job", "/run/secrets/odoo.json"):
        source = Path(mounts[destination]["Source"]).resolve()
        if source != stack.run_root and stack.run_root not in source.parents:
            raise AssertionError("agent job data/tenant-secret mount escaped the deployed root")
    if Path(mounts["/run/codex"]["Source"]).resolve() != config.path("LIVE_CODEX_HOME"):
        raise AssertionError("agent job did not receive the dedicated Codex profile")
    environment = snapshot["environment"]
    if any(item.startswith(("POSTGRES_", "PGPASSWORD=", "ODOO_DB_")) for item in environment):
        raise AssertionError("agent job received PostgreSQL credentials")
    host = snapshot["host_config"]
    if not host.get("ReadonlyRootfs") or host.get("CapDrop") != ["ALL"]:
        raise AssertionError("agent job filesystem/capability isolation regressed")
    if "no-new-privileges:true" not in (host.get("SecurityOpt") or []):
        raise AssertionError("agent job lacks no-new-privileges")
    expected_networks = sorted(
        [config.values["LIVE_ODOO_API_NETWORK"], config.values["LIVE_AGENT_EGRESS_NETWORK"]]
    )
    if snapshot["networks"] != expected_networks:
        raise AssertionError("agent job network attachment is not exact")


def assert_deployed_public_vault(config: LiveConfig) -> None:
    client = docker.from_env()
    try:
        route_fragment = f"Host(`{PUBLIC_VAULT_HOST}`)"
        owners = []
        for container in client.containers.list(all=True):
            if any(route_fragment in str(value) for value in container.labels.values()):
                owners.append(container.name)
        if len(owners) != 1 or owners[0] != config.values[
            "LIVE_DEPLOYED_VAULT_CONTAINER"
        ]:
            raise LivePreflightError(
                f"{PUBLIC_VAULT_HOST} is not owned exclusively by the deployed vault"
            )
        try:
            response = httpx.get(f"{PUBLIC_VAULT}/health", timeout=5)
        except httpx.HTTPError:
            response = None
        if response is None or response.status_code != 200:
            raise LivePreflightError(
                "the deployed public vault is not healthy"
            )
    finally:
        client.close()


def validate_local_preflight(config: LiveConfig) -> None:
    paths = (
        "LIVE_CODEX_HOME",
        "LIVE_ODOO_HOST_ENV_FILE",
        "LIVE_ODOO_HOST_DATA",
    )
    missing = [key for key in paths if not config.path(key).exists()]
    if missing:
        raise LivePreflightError("required live paths are absent: " + ", ".join(missing))
    if not (config.path("LIVE_CODEX_HOME") / "auth.json").is_file():
        raise LivePreflightError("the controlled Codex profile has no auth.json")
    client = docker.from_env()
    try:
        for image in (
            config.values["LIVE_AGENT_BASE_IMAGE"],
            config.values["LIVE_ODOO_BOOTSTRAP_IMAGE"],
        ):
            try:
                client.images.get(image)
            except docker.errors.ImageNotFound:
                raise LivePreflightError("a required pinned local image is absent") from None
        for network in (
            config.values["LIVE_ODOO_API_NETWORK"],
            config.values["LIVE_AGENT_EGRESS_NETWORK"],
            config.values["LIVE_ODOO_BOOTSTRAP_NETWORK"],
            config.values["LIVE_TRAEFIK_NETWORK"],
        ):
            try:
                client.networks.get(network)
            except docker.errors.NotFound:
                raise LivePreflightError("a required named Docker network is absent") from None
        production = client.containers.list(
            all=True, filters={"label": "com.docker.compose.service=orchestrator"}
        )
        matching_mailbox_containers = []
        for container in production:
            env = dict(
                item.split("=", 1)
                for item in (container.attrs.get("Config", {}).get("Env") or [])
                if "=" in item
            )
            mailbox_matches = (
                env.get("EISLEDGER_MAIL_USERNAME") == config.values["LIVE_BOOKS_USERNAME"]
                or env.get("EISLEDGER_MAIL_SENDER") == config.values["LIVE_BOOKS_SENDER"]
            )
            if not mailbox_matches:
                continue
            matching_mailbox_containers.append(container)
            if not container.attrs.get("State", {}).get("Running"):
                raise LivePreflightError(
                    "the deployed Eisledger orchestrator is not running"
                )
        if (
            len(matching_mailbox_containers) != 1
            or matching_mailbox_containers[0].name
            != config.values["LIVE_DEPLOYED_ORCHESTRATOR_CONTAINER"]
        ):
            raise LivePreflightError(
                "Layer 3 requires exactly one matching deployed orchestrator"
            )
    finally:
        client.close()
    assert_deployed_public_vault(config)


def validate_message_authentication_contract(config: LiveConfig) -> None:
    """Validate the configured boundary and executable adapter behavior locally."""
    values = config.values
    if values["LIVE_BOOKS_AUTHENTICATION_MODE"] != "authentication_results":
        raise LivePreflightError(
            "SECURITY: live receiver authentication mode is not required"
        )
    if (
        values["LIVE_BOOKS_AUTH_RESULTS_RECEIVER_GUARANTEE"]
        != "receiver_strips_forged"
    ):
        raise LivePreflightError(
            "SECURITY: receiver forged-Authentication-Results stripping is not attested"
        )
    trusted_ids = tuple(
        item.strip().lower()
        for item in values["LIVE_BOOKS_TRUSTED_AUTHSERV_IDS"].split(",")
        if item.strip()
    )
    if not trusted_ids or len(trusted_ids) != len(set(trusted_ids)):
        raise LivePreflightError("SECURITY: trusted authserv-id configuration is invalid")
    sender_domain = config.client_address.lower().rsplit("@", 1)[-1]
    if values["LIVE_CLIENT_EXPECTED_AUTH_DOMAIN"].lower() != sender_domain:
        raise LivePreflightError(
            "SECURITY: the live sender is not declared for authentication alignment"
        )

    # Exercise the actual production parser before touching a mailbox. One
    # configured receiver result must pass; a duplicate same-authserv-id claim
    # must become ambiguous and fail closed.
    authserv_id = trusted_ids[0]
    message = EmailMessage()
    message["From"] = config.client_address
    message["To"] = values["LIVE_BOOKS_SENDER"]
    message["Message-ID"] = f"<preflight-{config.run_id}@{sender_domain}>"
    trusted_result = (
        f"{authserv_id}; dkim=pass header.d={sender_domain} "
        f"header.i={config.client_address.lower()}; "
        f"spf=pass smtp.mailfrom={config.client_address.lower()}; "
        f"dmarc=pass header.from={sender_domain}"
    )
    message["Authentication-Results"] = trusted_result
    message.set_content("local preflight only")
    raw = message.as_bytes(policy=policy.default)
    parsed_result = authentication_results_evidence(raw, trusted_ids)
    if not (
        parsed_result.trusted
        and parsed_result.dmarc_result == "pass"
        and parsed_result.dkim_result == "pass"
        and parsed_result.dkim_signing_domain == sender_domain
    ):
        raise LivePreflightError(
            "SECURITY: production authentication evidence parser rejected its valid fixture"
        )
    profile = {
        "status": "active",
        "normalized_from": config.client_address.lower(),
        "trusted_authserv_id": authserv_id,
        "dkim_signing_domain": sender_domain,
        "dkim_identity": config.client_address.lower(),
        "spf_domain": sender_domain,
        "spf_identity": config.client_address.lower(),
    }
    if authentication_decision(
        config.client_address, parsed_result, profile
    ) != ("accepted", "authenticated_aligned_dkim"):
        raise LivePreflightError(
            "SECURITY: matching receiver evidence did not satisfy sender-profile policy"
        )
    message["Authentication-Results"] = trusted_result
    ambiguous = authentication_results_evidence(
        message.as_bytes(policy=policy.default), trusted_ids
    )
    if ambiguous.trusted or ambiguous.reason != "ambiguous_trusted_headers":
        raise LivePreflightError(
            "SECURITY: duplicate trusted Authentication-Results did not fail closed"
        )
    if authentication_decision(config.client_address, ambiguous, profile)[0] != "rejected":
        raise LivePreflightError(
            "SECURITY: ambiguous receiver evidence bypassed sender-profile policy"
        )

    spf_fallback = EmailMessage()
    spf_fallback["From"] = config.client_address
    spf_fallback["To"] = values["LIVE_BOOKS_SENDER"]
    spf_fallback["Message-ID"] = f"<spf-preflight-{config.run_id}@{sender_domain}>"
    spf_fallback["Authentication-Results"] = (
        f"{authserv_id}; dkim=none; dmarc=none; "
        f"spf=pass smtp.mailfrom={config.client_address.lower()}"
    )
    spf_fallback.set_content("local SPF fallback preflight only")
    fallback_evidence = authentication_results_evidence(
        spf_fallback.as_bytes(policy=policy.default), trusted_ids
    )
    if authentication_decision(
        config.client_address, fallback_evidence, enrollment=True
    ) != ("enrollment_pass", "authenticated_aligned_spf"):
        raise LivePreflightError(
            "SECURITY: receiver-trusted exact-SPF fallback is not executable"
        )


def write_json(path: Path, value: dict) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temporary.chmod(0o600)
    os.replace(temporary, path)


def new_run_root(run_id: str) -> Path:
    root = Path(tempfile.mkdtemp(prefix=f"eisledger-live-{run_id}-")).resolve()
    root.chmod(0o700)
    (root / "tenants").mkdir(mode=0o700)
    return root


def new_evidence_path(run_id: str) -> Path:
    root = Path(
        os.getenv(
            "EISLEDGER_LIVE_ACCEPTANCE_EVIDENCE_ROOT",
            str(Path(tempfile.gettempdir()) / "eisledger-live-acceptance-evidence"),
        )
    ).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    root.chmod(0o700)
    return root / f"{run_id}.json"


def protected_digest(databases: set[str]) -> str:
    return hashlib.sha256(
        json.dumps(sorted(databases), separators=(",", ":")).encode()
    ).hexdigest()


def remove_exact_tree(path: Path) -> None:
    resolved = path.resolve()
    if not resolved.name.startswith("eisledger-live-") or resolved.parent not in {
        Path(tempfile.gettempdir()).resolve(),
        Path("/tmp").resolve(),
    }:
        raise RuntimeError("refused to remove an unrecognized live acceptance root")
    import shutil

    shutil.rmtree(resolved)
