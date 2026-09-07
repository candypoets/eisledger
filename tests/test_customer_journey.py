from __future__ import annotations

import hashlib
import json
import re
import threading
from dataclasses import replace
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from pathlib import Path
from queue import Empty, Queue
from time import monotonic
from typing import Callable, TypeVar

from fastapi.testclient import TestClient

from eisledger.mail import FetchedMail, MailWorker
from eisledger.mail_auth import synthetic_authentication_evidence
from eisledger.service import EisledgerService
from eisledger.vault_control import VaultControlClient, VaultControlServer
from eisledger.vault_gateway import (
    SESSION_COOKIE,
    VaultGatewaySettings,
    create_vault_app,
)
from test_mail import FakeMailbox
from test_service import settings as base_settings


T = TypeVar("T")
VAULT_URL = re.compile(r"https://vault\.example\.com/v/([A-Za-z0-9_-]+)")


def raw_business_mail(
    message_id: str,
    *,
    subject: str,
    text: str,
    in_reply_to: str | None = None,
    attachment: bool = True,
) -> bytes:
    message = EmailMessage()
    message["From"] = "Customer <CLIENT@EXAMPLE.COM>"
    message["To"] = "books@example.com"
    message["Message-ID"] = message_id
    message["Subject"] = subject
    if in_reply_to:
        message["In-Reply-To"] = in_reply_to
        message["References"] = in_reply_to
    message.set_content(text)
    if attachment:
        message.add_attachment(
            b"synthetic acceptance invoice",
            maintype="application",
            subtype="pdf",
            filename="invoice.pdf",
        )
    return message.as_bytes(policy=policy.default)


def eventually(
    probe: Callable[[], T | None],
    *,
    description: str,
    timeout: float = 5.0,
) -> T:
    deadline = monotonic() + timeout
    wake = threading.Event()
    while monotonic() < deadline:
        value = probe()
        if value is not None:
            return value
        wake.wait(min(0.02, max(0.0, deadline - monotonic())))
    raise AssertionError(f"Timed out waiting for {description}")


class GatedDeterministicRuntime:
    """Lets the test observe each worker hand-off before local execution finishes."""

    def __init__(self, delegate) -> None:
        self.delegate = delegate
        self.calls = 0
        self._started: Queue[threading.Event] = Queue()
        self._gates: list[threading.Event] = []
        self._guard = threading.Lock()

    def run(
        self,
        job_path: Path,
        host_job_dir: Path,
        host_workspace: Path,
        host_odoo_secret: Path | None = None,
    ) -> dict:
        gate = threading.Event()
        with self._guard:
            self.calls += 1
            self._gates.append(gate)
        self._started.put(gate)
        if not gate.wait(5):
            raise TimeoutError("Acceptance test did not release the deterministic agent")
        return self.delegate.run(
            job_path,
            host_job_dir,
            host_workspace,
            host_odoo_secret,
        )

    def release_next(self) -> None:
        try:
            gate = self._started.get(timeout=5)
        except Empty as exc:
            raise AssertionError("The MailWorker did not start the accounting job") from exc
        gate.set()

    def release_all(self) -> None:
        with self._guard:
            for gate in self._gates:
                gate.set()


def parsed_message(raw: bytes):
    return BytesParser(policy=policy.default).parsebytes(raw)


def plaintext(raw: bytes) -> str:
    body = parsed_message(raw).get_body(preferencelist=("plain",))
    assert body is not None
    return body.get_content()


def successful_job(service: EisledgerService, message_id: str) -> dict | None:
    message = service.store.message_by_external_id(message_id)
    if message is None:
        return None
    job = service.store.job_for_message(message["id"])
    if job is None or job["status"] not in {"succeeded", "failed"}:
        return None
    if job["status"] != "succeeded":
        raise AssertionError("The deterministic accounting job failed")
    return job


def require_secret(condition: bool, message: str) -> None:
    """Assert secret handling without putting the secret in pytest's failure diff."""

    if not condition:
        raise AssertionError(message)


def test_new_customer_golden_path_from_raw_mail_to_vault_and_repeat_job(
    tmp_path: Path,
) -> None:
    configured = replace(
        base_settings(tmp_path),
        mail_sender="books@example.com",
        vault_base_url="https://vault.example.com",
        vault_public_root=tmp_path / "vault-public",
        vault_control_socket=tmp_path / "control" / "vault.sock",
    )
    assert configured.agent_runtime == "local"
    assert configured.agent_engine == "deterministic"
    assert configured.odoo_provisioner == "mock"

    service = EisledgerService(configured)
    runtime = GatedDeterministicRuntime(service.runtime)
    service.runtime = runtime
    mailbox = FakeMailbox()
    worker = MailWorker(service, mailbox, poll_interval_seconds=60)
    vault_control = VaultControlServer(configured.resolved_vault_control_socket, service.vault)

    first_message_id = "<customer-first@example.com>"
    first_raw = raw_business_mail(
        first_message_id,
        subject="Supplier invoice for review",
        text="Please review the attached supplier invoice.\n",
    )

    try:
        # An unknown sender is staged durably and receives only a verification reply.
        mailbox.fetched = [FetchedMail("imap-1", first_raw)]
        worker.cycle()

        staged = service.store.get_onboarding_inbound(first_message_id)
        assert staged is not None
        assert staged["kind"] == "original"
        assert service.workspaces.read_control_mail(staged["raw_path"]) == first_raw
        assert service.store.list_tenants() == []
        with service.store.connect() as connection:
            assert connection.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 0
        assert not (tmp_path / "tenants").exists()
        assert len(mailbox.deliveries) == 1
        assert mailbox.deliveries[0][0] == "client@example.com"

        verification_rows = service.store.list_verification_outbound()
        assert len(verification_rows) == 1
        verification_row = verification_rows[0]
        assert verification_row["delivery_status"] == "sent"
        verification_raw = mailbox.deliveries[0][1]
        verification_mail = parsed_message(verification_raw)
        assert str(verification_mail["Message-ID"]).strip() == verification_row[
            "external_message_id"
        ]
        assert str(verification_mail["In-Reply-To"]) == first_message_id
        assert "Reply to this email to confirm your address" in plaintext(
            verification_raw
        )
        assert (
            service.workspaces.read_control_mail(verification_row["raw_path"])
            == verification_raw
        )

        # A same-address reply in that thread provisions once and releases the
        # original business message into one real worker-driven accounting job.
        verification_reply_id = "<customer-verification@example.com>"
        verification_reply_raw = raw_business_mail(
            verification_reply_id,
            subject="Re: Confirm your email for Eisledger",
            text="Confirmed.\n",
            in_reply_to=verification_row["external_message_id"],
            attachment=False,
        )
        mailbox.fetched = [
            FetchedMail(
                "imap-2",
                verification_reply_raw,
                synthetic_authentication_evidence("client@example.com"),
            )
        ]
        worker.cycle()

        runtime.release_next()
        first_job = eventually(
            lambda: successful_job(service, first_message_id),
            description="the first accounting job to succeed",
        )
        tenant = service.store.get_tenant(first_job["tenant_id"])
        assert tenant is not None
        assert re.fullmatch(r"tnt_[a-f0-9]{20}", tenant["id"])
        assert len(service.store.list_tenants()) == 1
        assert service.store.tenant_for_routing_email("client@example.com")["id"] == tenant[
            "id"
        ]

        workspace = service.workspaces.workspace(tenant["id"])
        assert workspace.is_dir()
        tenant_directories = [
            path for path in (tmp_path / "tenants").iterdir() if path.is_dir()
        ]
        assert tenant_directories == [workspace.parent]
        provisioning_markers = list(
            (tmp_path / "tenants").glob("*/workspace/odoo/provisioning.json")
        )
        assert provisioning_markers == [workspace / "odoo" / "provisioning.json"]
        provisioning = json.loads(provisioning_markers[0].read_text(encoding="utf-8"))
        assert provisioning["mode"] == "mock"
        assert provisioning["database"] == tenant["odoo_database"]

        released = service.store.get_onboarding_inbound(first_message_id)
        verification_inbound = service.store.get_onboarding_inbound(
            verification_reply_id
        )
        assert released["released_at"] is not None
        assert verification_inbound["kind"] == "verification"
        assert service.workspaces.read_control_mail(
            verification_inbound["raw_path"]
        ) == verification_reply_raw
        accepted = service.store.message_by_external_id(first_message_id)
        assert accepted is not None
        stored_first_raw = workspace / accepted["raw_path"]
        assert stored_first_raw.read_bytes() == first_raw
        with service.store.connect() as connection:
            assert connection.execute("SELECT COUNT(*) FROM messages").fetchone()[0] == 1
            assert connection.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 1
            assert connection.execute(
                "SELECT COUNT(*) FROM audit_events WHERE event_type = 'verification.completed'"
            ).fetchone()[0] == 1
            assert connection.execute(
                "SELECT COUNT(*) FROM audit_events WHERE event_type = 'mail.received'"
            ).fetchone()[0] == 1
        assert runtime.calls == 1

        # Once the job has succeeded, the next and only delivery is the normal
        # threaded agent reply with the initial vault link in its footer.
        assert len(mailbox.deliveries) == 1
        mailbox.fetched = []
        worker.cycle()
        assert len(mailbox.deliveries) == 2
        agent_raw = mailbox.deliveries[1][1]
        agent_mail = parsed_message(agent_raw)
        agent_body = plaintext(agent_raw)
        assert agent_mail.get_content_type() == "multipart/alternative"
        html_part = agent_mail.get_body(preferencelist=("html",))
        assert html_part is not None
        assert "Open your Ledger" in html_part.get_content()
        assert str(agent_mail["Subject"]) == "Re: Supplier invoice for review"
        assert str(agent_mail["In-Reply-To"]) == first_message_id
        assert str(agent_mail["References"]) == first_message_id
        assert agent_body.count("View your read-only Eisledger vault:") == 1
        assert "\n---\nView your read-only Eisledger vault:\n" in agent_body
        assert agent_body.endswith(
            f"This link expires in {configured.vault_magic_link_minutes} minutes.\n"
        )

        match = VAULT_URL.search(agent_body)
        if match is None:
            raise AssertionError("The agent reply did not contain a vault magic link")
        token = match.group(1)
        assert match.group(0) in html_part.get_content()
        token_bytes = token.encode("ascii")
        outbounds = service.store.list_outbound(tenant["id"])
        assert len(outbounds) == 1
        first_outbound = outbounds[0]
        assert first_outbound["delivery_status"] == "sent"
        assert first_outbound["job_id"] == first_job["id"]
        assert first_outbound["body"] == first_job["result"]["reply"]["body"]
        assert service.store.list_vault_outbound() == []

        preserved_agent_raw = service.workspaces.read_outbound(
            tenant["id"], first_outbound["raw_path"]
        )
        require_secret(
            hashlib.sha256(preserved_agent_raw).digest()
            == hashlib.sha256(agent_raw).digest(),
            "The delivered agent reply differs from its preserved raw MIME",
        )
        require_secret(
            token not in first_outbound["body"],
            "A vault token leaked into outbound_messages.body",
        )
        with service.store.connect() as connection:
            result_json = connection.execute(
                "SELECT result_json FROM jobs WHERE id = ?", (first_job["id"],)
            ).fetchone()["result_json"]
            link = dict(connection.execute("SELECT * FROM vault_magic_links").fetchone())
        require_secret(
            token not in result_json,
            "A vault token leaked into jobs.result_json",
        )
        assert "token_hash" in link
        assert "token" not in link
        require_secret(
            link["token_hash"] == hashlib.sha256(token_bytes).hexdigest(),
            "The vault link was not persisted as the expected one-way hash",
        )
        require_secret(
            all(token not in str(value) for value in link.values()),
            "A plaintext vault token leaked into vault_magic_links",
        )
        assert link["outbound_id"] == first_outbound["id"]

        token_locations = [
            path.resolve()
            for path in tmp_path.rglob("*")
            if path.is_file() and token_bytes in path.read_bytes()
        ]
        assert token_locations == [(workspace / first_outbound["raw_path"]).resolve()]
        assert token_locations[0].suffix == ".eml"

        # Redeem through the public gateway and its real local control boundary.
        vault_control.start()
        gateway_settings = VaultGatewaySettings(
            projection_root=configured.resolved_vault_public_root,
            control_socket=configured.resolved_vault_control_socket,
            workspace_root=tmp_path / "tenants",
        )
        gateway = create_vault_app(gateway_settings)
        with TestClient(gateway, base_url="https://vault.example.com") as client:
            inspected = client.get(f"/v/{token}", follow_redirects=False)
            assert inspected.status_code == 303
            assert inspected.headers["location"] == "/vault/open?state=active"
            exchanged = client.post("/vault/session", follow_redirects=False)
            assert exchanged.status_code == 303
            assert exchanged.headers["location"] == "/vault/app"
            session = client.cookies.get(SESSION_COOKIE)
            require_secret(session is not None, "The vault gateway did not establish a session")
            index = client.get("/vault/")
            assert index.status_code == 200

            identity = VaultControlClient(
                configured.resolved_vault_control_socket
            ).call("session", session=session or "")
            assert identity["ok"] is True
            assert identity["tenant_id"] == tenant["id"]
            subject = service.store.get_vault_subject_by_tenant(tenant["id"])
            assert identity["subject_id"] == subject["id"]

        with service.store.connect() as connection:
            session_row = dict(connection.execute("SELECT * FROM vault_sessions").fetchone())
            used_link = dict(connection.execute("SELECT * FROM vault_magic_links").fetchone())
        assert session_row["tenant_id"] == tenant["id"]
        assert session_row["routing_email"] == "client@example.com"
        require_secret(
            session_row["session_hash"]
            == hashlib.sha256((session or "").encode()).hexdigest(),
            "The vault session was not stored as the expected one-way hash",
        )
        assert used_link["status"] == "used"

        # A later message routes directly to the existing tenant and database.
        later_message_id = "<customer-follow-up@example.com>"
        later_raw = raw_business_mail(
            later_message_id,
            subject="Re: Supplier invoice for review",
            text="Please review this later invoice too.\n",
            in_reply_to=first_outbound["external_message_id"],
        )
        challenge_count = len(service.store.list_verification_outbound())
        with service.store.connect() as connection:
            challenge_row_count = connection.execute(
                "SELECT COUNT(*) FROM verification_challenges"
            ).fetchone()[0]
        mailbox.fetched = [
            FetchedMail(
                "imap-3",
                later_raw,
                synthetic_authentication_evidence("client@example.com"),
            )
        ]
        worker.cycle()
        runtime.release_next()
        second_job = eventually(
            lambda: successful_job(service, later_message_id),
            description="the second accounting job to succeed",
        )

        tenants_after_follow_up = service.store.list_tenants()
        assert len(tenants_after_follow_up) == 1
        assert second_job["tenant_id"] == tenant["id"]
        assert tenants_after_follow_up[0]["odoo_database"] == tenant["odoo_database"]
        assert tenants_after_follow_up[0]["workspace"] == tenant["workspace"]
        assert len(service.store.list_verification_outbound()) == challenge_count
        with service.store.connect() as connection:
            assert connection.execute(
                "SELECT COUNT(*) FROM verification_challenges"
            ).fetchone()[0] == challenge_row_count
        assert service.store.latest_challenge_for_email("client@example.com")[
            "status"
        ] == "verified"

        mailbox.fetched = []
        worker.cycle()
        assert len(mailbox.deliveries) == 3
        second_reply = parsed_message(mailbox.deliveries[2][1])
        second_body = plaintext(mailbox.deliveries[2][1])
        assert str(second_reply["Subject"]) == "Re: Supplier invoice for review"
        assert str(second_reply["In-Reply-To"]) == later_message_id
        assert str(second_reply["References"]).strip() == (
            f"{first_outbound['external_message_id']} {later_message_id}"
        )
        assert second_body.count("View your read-only Eisledger vault:") == 1
        second_match = VAULT_URL.search(second_body)
        if second_match is None:
            raise AssertionError("The second agent reply did not contain a vault magic link")
        second_token = second_match.group(1)
        require_secret(second_token != token, "The second reply reused a vault magic link")
        with service.store.connect() as connection:
            link_statuses = [
                row["status"]
                for row in connection.execute(
                    "SELECT status FROM vault_magic_links ORDER BY issued_at, rowid"
                ).fetchall()
            ]
        assert link_statuses == ["used", "active"]
        assert len(service.store.list_outbound(tenant["id"])) == 2
        assert service.store.list_vault_outbound() == []
        assert runtime.calls == 2

        # Re-fetching the same RFC Message-ID is acknowledged but cannot create
        # another message, job, agent execution, challenge, or reply.
        mailbox.fetched = [
            FetchedMail(
                "imap-4",
                later_raw,
                synthetic_authentication_evidence("client@example.com"),
            )
        ]
        worker.cycle()
        assert mailbox.acknowledged[-1] == "imap-4"
        with service.store.connect() as connection:
            assert connection.execute("SELECT COUNT(*) FROM messages").fetchone()[0] == 2
            assert connection.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 2
        assert len(service.store.list_tenants()) == 1
        assert len(service.store.list_verification_outbound()) == challenge_count
        with service.store.connect() as connection:
            assert connection.execute(
                "SELECT COUNT(*) FROM verification_challenges"
            ).fetchone()[0] == challenge_row_count
        assert len(service.store.list_outbound(tenant["id"])) == 2
        assert len(mailbox.deliveries) == 3
        assert runtime.calls == 2
    finally:
        runtime.release_all()
        worker.stop()
        vault_control.stop()
