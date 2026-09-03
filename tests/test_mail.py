from __future__ import annotations

import hashlib
import sqlite3
import time
from dataclasses import replace
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from eisledger.agent_runner import run_job
from eisledger.application import create_app
from eisledger.config import Settings
from eisledger.mail import (
    FetchedMail,
    ImapSmtpMailbox,
    MailParseError,
    MailWorker,
    parse_inbound,
)
from eisledger.mail_auth import synthetic_authentication_evidence
from eisledger.models import AuthenticationEvidence
from eisledger.service import EisledgerService
from eisledger.store import Store
from test_service import mail, settings


def raw_mail(
    message_id: str = "<incoming@example.com>",
    sender: str = "Client <client@example.com>",
    text: str = "Please review this invoice.\n",
    attachment: bool = True,
    subject: str = "Café supplier invoice",
    in_reply_to: str | None = None,
    references: tuple[str, ...] = (),
) -> bytes:
    message = EmailMessage()
    message["From"] = sender
    message["To"] = "books@example.com"
    message["Message-ID"] = message_id
    message["Subject"] = subject
    if in_reply_to is not None:
        message["In-Reply-To"] = in_reply_to
    if references:
        message["References"] = " ".join(references)
    message.set_content(text)
    if attachment:
        message.add_attachment(
            b"synthetic invoice",
            maintype="application",
            subtype="pdf",
            filename="../invoice.pdf",
        )
    return message.as_bytes(policy=policy.default)


def threaded_reply(
    service: EisledgerService,
    message_id: str,
    sender: str = "client@example.com",
    text: str = "yes\n",
    reference: str | None = None,
    use_references: bool = False,
) -> bytes:
    thread_reference = reference or service.store.list_verification_outbound()[-1][
        "external_message_id"
    ]
    return raw_mail(
        message_id,
        sender,
        text=text,
        attachment=False,
        in_reply_to=None if use_references else thread_reference,
        references=(thread_reference,) if use_references else (),
    )


def receive_authenticated(service: EisledgerService, raw: bytes):
    sender = parse_inbound(raw).from_email
    return service.receive_raw_mail(raw, synthetic_authentication_evidence(sender))


def receiver_evidence(sender: str = "client@example.com") -> AuthenticationEvidence:
    synthetic = synthetic_authentication_evidence(sender, "mx.receiver.example")
    return AuthenticationEvidence(
        **{**synthetic.__dict__, "source": "receiver"}
    )


def establish_profile(
    service: EisledgerService,
    tenant: dict,
    message_id: str = "<profile-enrollment@example.com>",
) -> AuthenticationEvidence:
    evidence = (
        receiver_evidence(tenant["email"])
        if service.settings.mail_mode == "imap_smtp"
        else synthetic_authentication_evidence(tenant["email"])
    )
    from eisledger.mail_auth import decision_values

    service.store.establish_synthetic_sender_profile(
        tenant["email"],
        tenant["id"],
        decision_values(
            message_id,
            tenant["email"],
            evidence,
            "accepted",
            "test_profile",
            tenant_id=tenant["id"],
            created_at="2026-01-01T00:00:00+00:00",
        ),
    )
    return evidence


class CountingRuntime:
    def __init__(self):
        self.calls = 0

    def run(
        self,
        job_path: Path,
        host_job_dir: Path,
        host_workspace: Path,
        host_odoo_secret: Path | None = None,
    ) -> dict:
        self.calls += 1
        return run_job(job_path)


class FakeMailbox:
    def __init__(self, fetched: list[FetchedMail] | None = None):
        self.fetched = fetched or []
        self.acknowledged: list[str] = []
        self.deliveries: list[tuple[str, bytes]] = []
        self.delivery_failures = 0
        self.closed = False
        self.on_acknowledge = None

    def fetch_unacknowledged(self) -> list[FetchedMail]:
        return list(self.fetched)

    def acknowledge(self, token: str) -> None:
        if self.on_acknowledge:
            self.on_acknowledge(token)
        self.acknowledged.append(token)

    def deliver(self, recipient: str, raw: bytes) -> None:
        self.deliveries.append((recipient, raw))
        if self.delivery_failures:
            self.delivery_failures -= 1
            raise RuntimeError("synthetic SMTP failure")

    def close(self) -> None:
        self.closed = True


def real_mail_settings(tmp_path: Path) -> Settings:
    return replace(
        settings(tmp_path),
        mail_mode="imap_smtp",
        imap_host="imap.example.com",
        imap_port=993,
        imap_tls_mode="implicit",
        smtp_host="smtp.example.com",
        smtp_port=587,
        smtp_tls_mode="starttls",
        mail_username="operator@example.com",
        mail_password="not-a-real-secret",
        imap_mailbox="INBOX",
        mail_sender="books@example.com",
        mail_poll_interval_seconds=60,
        mail_authentication_mode="authentication_results",
        trusted_authserv_ids=("mx.receiver.example",),
        auth_results_receiver_guarantee=True,
    )


def test_parse_normal_mime_thread_headers_and_preserve_exact_raw(
    tmp_path: Path,
) -> None:
    raw = raw_mail(
        in_reply_to="<challenge@example.com>",
        references=("<older@example.com>", "<challenge@example.com>"),
    )
    parsed = parse_inbound(raw)
    assert parsed.message_id == "<incoming@example.com>"
    assert parsed.from_email == "client@example.com"
    assert parsed.subject == "Café supplier invoice"
    assert "Please review" in parsed.text
    assert parsed.attachments[0].filename == "../invoice.pdf"
    assert parsed.attachments[0].content == b"synthetic invoice"
    assert parsed.in_reply_to == ("<challenge@example.com>",)
    assert parsed.references == (
        "<older@example.com>",
        "<challenge@example.com>",
    )

    service = EisledgerService(settings(tmp_path))
    tenant, _ = service.create_client("client@example.com")
    evidence = establish_profile(service, tenant)
    job, _ = service.receive_raw_mail(raw, evidence)
    message = service.store.get_message(job["message_id"])
    stored_raw = service.workspaces.workspace(job["tenant_id"]) / message["raw_path"]
    assert stored_raw.read_bytes() == raw
    assert Path(message["attachments"][0]["stored_path"]).name == "01_invoice.pdf"


def test_malformed_thread_header_is_preserved_but_not_trusted() -> None:
    raw = raw_mail(attachment=False).replace(
        b"Subject:", b"In-Reply-To: not-a-message-id\nSubject:", 1
    )
    parsed = parse_inbound(raw)
    assert parsed.in_reply_to == ()
    assert parsed.raw == raw


def test_parse_rejects_missing_message_id_and_oversized_attachment() -> None:
    missing_id = EmailMessage()
    missing_id["From"] = "client@example.com"
    missing_id.set_content("hello")
    with pytest.raises(MailParseError, match="Message-ID"):
        parse_inbound(missing_id.as_bytes())

    oversized = EmailMessage()
    oversized["From"] = "client@example.com"
    oversized["Message-ID"] = "<large@example.com>"
    oversized.add_attachment(
        b"x" * (25 * 1024 * 1024 + 1),
        maintype="application",
        subtype="octet-stream",
        filename="large.bin",
    )
    with pytest.raises(MailParseError, match="25 MiB"):
        parse_inbound(oversized.as_bytes())


def test_unknown_first_mail_creates_only_durable_verification_state(
    tmp_path: Path, monkeypatch
) -> None:
    runtime = CountingRuntime()
    service = EisledgerService(settings(tmp_path), runtime=runtime)
    monkeypatch.setattr(
        service.odoo,
        "provision",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            AssertionError("unknown mail must not provision Odoo")
        ),
    )

    job, created = service.receive_raw_mail(
        raw_mail("<hello@example.com>", text="Hello\n", attachment=False)
    )

    assert job is None
    assert created is False
    assert service.store.list_tenants() == []
    assert runtime.calls == 0
    assert not (tmp_path / "tenants").exists()
    with service.store.connect() as connection:
        assert connection.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 0
        challenge = dict(
            connection.execute("SELECT * FROM verification_challenges").fetchone()
        )
    assert challenge["status"] == "pending"
    assert challenge["challenge_kind"] == "reply_thread"
    assert challenge["code_hash"] == ""
    assert challenge["failed_attempts"] == 0
    outbound = service.store.list_verification_outbound()
    assert len(outbound) == 1
    assert outbound[0]["delivery_status"] == "pending"
    preserved = service.workspaces.read_control_mail(outbound[0]["raw_path"])
    challenge_mail = BytesParser(policy=policy.default).parsebytes(preserved)
    body = challenge_mail.get_body(preferencelist=("plain",)).get_content()
    assert "Reply to this email to confirm your address" in body
    assert "VERIFY" not in body.upper()
    assert "code" not in body.lower()
    assert str(challenge_mail["Message-ID"]) == outbound[0]["external_message_id"]


def test_authenticated_first_contact_immediately_creates_and_routes_tenant(
    tmp_path: Path,
) -> None:
    service = EisledgerService(settings(tmp_path))
    raw = raw_mail("<authenticated-first-contact@example.com>")

    job, created = receive_authenticated(service, raw)

    assert created is True
    assert job is not None
    tenant = service.store.tenant_by_email("client@example.com")
    assert tenant is not None
    assert job["tenant_id"] == tenant["id"]
    assert service.store.list_verification_outbound() == []
    assert service.store.latest_challenge_for_email("client@example.com") is None
    profile = service.store.sender_authentication_profile("client@example.com")
    assert profile["status"] == "active"
    assert profile["enrolled_from_message_id"] == (
        "<authenticated-first-contact@example.com>"
    )
    decision = service.store.get_authentication_decision(
        "<authenticated-first-contact@example.com>"
    )
    assert decision["decision"] == "accepted"
    assert decision["reason"] == "authenticated_aligned_dkim"


def test_exact_spf_first_contact_is_immediate_verification(tmp_path: Path) -> None:
    service = EisledgerService(settings(tmp_path))
    raw = raw_mail("<exact-spf-first-contact@example.com>")
    authentication = replace(
        receiver_evidence(),
        source="synthetic",
        dmarc_result="none",
        dmarc_from_domain=None,
        dkim_result="none",
        dkim_signing_domain=None,
        dkim_identity=None,
        spf_result="pass",
        spf_domain="example.com",
        spf_identity="client@example.com",
    )

    job, created = service.receive_raw_mail(raw, authentication)

    assert created is True
    assert job is not None
    assert service.store.list_verification_outbound() == []
    assert service.store.latest_challenge_for_email("client@example.com") is None
    profile = service.store.sender_authentication_profile("client@example.com")
    assert profile["spf_identity"] == "client@example.com"
    decision = service.store.get_authentication_decision(
        "<exact-spf-first-contact@example.com>"
    )
    assert decision["decision"] == "accepted"
    assert decision["reason"] == "authenticated_aligned_spf"


def test_duplicate_unknown_message_id_does_not_create_another_challenge(
    tmp_path: Path,
) -> None:
    service = EisledgerService(settings(tmp_path))
    raw = raw_mail("<first-contact@example.com>", text="Hello\n", attachment=False)
    service.receive_raw_mail(raw)
    service.receive_raw_mail(raw)

    with service.store.connect() as connection:
        assert connection.execute(
            "SELECT COUNT(*) FROM onboarding_inbound_messages"
        ).fetchone()[0] == 1
        assert connection.execute(
            "SELECT COUNT(*) FROM verification_challenges"
        ).fetchone()[0] == 1
    assert len(service.store.list_verification_outbound()) == 1
    assert service.store.list_tenants() == []


def test_valid_same_address_reply_provisions_and_releases_original_once(
    tmp_path: Path, monkeypatch
) -> None:
    runtime = CountingRuntime()
    service = EisledgerService(settings(tmp_path), runtime=runtime)
    provision_calls = 0
    provision = service.odoo.provision

    def counted_provision(*args, **kwargs):
        nonlocal provision_calls
        provision_calls += 1
        return provision(*args, **kwargs)

    monkeypatch.setattr(service.odoo, "provision", counted_provision)
    original_id = "<preserved-business@example.com>"
    original_raw = raw_mail(original_id)
    service.receive_raw_mail(original_raw)
    reply = threaded_reply(
        service,
        "<verification@example.com>",
        sender="Client <CLIENT@EXAMPLE.COM>",
        text="yes\n",
        use_references=True,
    )

    job, created = receive_authenticated(service, reply)
    assert created is True
    assert job["status"] == "queued"
    assert len(service.store.list_tenants()) == 1
    assert provision_calls == 1
    challenge = service.store.latest_challenge_for_email("client@example.com")
    assert challenge["status"] == "verified"
    staged = service.store.get_onboarding_inbound(original_id)
    assert staged["released_at"] is not None
    assert service.workspaces.read_control_mail(staged["raw_path"]) == original_raw
    verification = service.store.get_onboarding_inbound(
        "<verification@example.com>"
    )
    assert verification["kind"] == "verification"
    assert service.workspaces.read_control_mail(verification["raw_path"]) == reply

    service.process_job(job["id"])
    duplicate, duplicate_created = receive_authenticated(service, reply)
    service.process_job(duplicate["id"])
    assert duplicate_created is False
    assert duplicate["id"] == job["id"]
    assert runtime.calls == 1
    assert provision_calls == 1
    with service.store.connect() as connection:
        assert connection.execute("SELECT COUNT(*) FROM messages").fetchone()[0] == 1
        assert connection.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 1
        identity = connection.execute(
            "SELECT * FROM routing_identities WHERE email = 'client@example.com'"
        ).fetchone()
    assert identity["tenant_id"] == job["tenant_id"]


def test_unthreaded_cross_address_expired_and_malformed_replies_never_provision(
    tmp_path: Path,
) -> None:
    runtime = CountingRuntime()
    service = EisledgerService(settings(tmp_path), runtime=runtime)
    service.receive_raw_mail(raw_mail("<original-invalid@example.com>"))

    service.receive_raw_mail(
        raw_mail(
            "<unthreaded@example.com>",
            text="yes\n",
            attachment=False,
        )
    )
    service.receive_raw_mail(
        raw_mail(
            "<subject-imitation@example.com>",
            text="yes\n",
            attachment=False,
            subject="Re: Confirm your email for Eisledger",
        )
    )
    malformed = raw_mail("<malformed@example.com>", attachment=False).replace(
        b"Subject:", b"In-Reply-To: not-a-message-id\nSubject:", 1
    )
    service.receive_raw_mail(malformed)
    service.receive_raw_mail(malformed)
    cross_address = threaded_reply(
        service, "<cross-address@example.com>", sender="other@example.com"
    )
    service.receive_raw_mail(cross_address)
    service.receive_raw_mail(cross_address)

    challenge = service.store.latest_challenge_for_email("client@example.com")
    with service.store.connect() as connection:
        connection.execute(
            """UPDATE verification_challenges
               SET expires_at = '2000-01-01T00:00:00+00:00'
               WHERE id = ?""",
            (challenge["id"],),
        )
    expired = threaded_reply(service, "<expired@example.com>")
    receive_authenticated(service, expired)
    receive_authenticated(service, expired)

    assert service.store.list_tenants() == []
    assert runtime.calls == 0
    assert len(service.store.list_verification_outbound()) == 1
    assert service.store.latest_challenge_for_email("other@example.com") is None
    assert service.store.latest_challenge_for_email("client@example.com")[
        "status"
    ] == "expired"
    with service.store.connect() as connection:
        assert connection.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 0


def test_stale_superseded_reference_never_provisions(tmp_path: Path) -> None:
    configured = replace(
        settings(tmp_path),
        verification_resend_cooldown_seconds=0,
        verification_max_resends=2,
    )
    service = EisledgerService(configured)
    service.receive_raw_mail(raw_mail("<stale-original@example.com>"))
    original_outbound = service.store.list_verification_outbound()[0]
    challenge = service.store.latest_challenge_for_email("client@example.com")
    with service.store.connect() as connection:
        connection.execute(
            """UPDATE verification_challenges
               SET status = 'expired', last_sent_at = '2000-01-01T00:00:00+00:00'
               WHERE id = ?""",
            (challenge["id"],),
        )
    service.receive_raw_mail(raw_mail("<rotate@example.com>", attachment=False))
    assert len(service.store.list_verification_outbound()) == 2
    stale = threaded_reply(
        service,
        "<stale-reply@example.com>",
        reference=original_outbound["external_message_id"],
    )
    service.receive_raw_mail(stale)
    service.receive_raw_mail(stale)
    assert service.store.list_tenants() == []


def test_challenge_resends_are_bounded_and_reuse_exact_bytes(tmp_path: Path) -> None:
    configured = replace(
        settings(tmp_path),
        verification_resend_cooldown_seconds=0,
        verification_max_resends=1,
    )
    resend_service = EisledgerService(
        replace(configured, data_root=tmp_path / "resend", host_data_root=tmp_path / "resend")
    )
    resend_service.receive_raw_mail(raw_mail("<resend-original@example.com>"))
    outbound = resend_service.store.claim_verification_outbound()
    resend_service.store.mark_verification_outbound_sent(outbound["id"])
    preserved = resend_service.workspaces.read_control_mail(outbound["raw_path"])
    resend_service.receive_raw_mail(
        raw_mail("<resend-one@example.com>", attachment=False)
    )
    resent = resend_service.store.claim_verification_outbound()
    assert resent["id"] == outbound["id"]
    assert hashlib.sha256(
        resend_service.workspaces.read_control_mail(resent["raw_path"])
    ).digest() == hashlib.sha256(preserved).digest()
    resend_service.store.mark_verification_outbound_sent(resent["id"])

    resend_service.receive_raw_mail(
        raw_mail("<resend-two@example.com>", attachment=False)
    )
    assert resend_service.store.claim_verification_outbound() is None
    assert len(resend_service.store.list_verification_outbound()) == 1


def test_verification_smtp_retry_reuses_exact_preserved_message(tmp_path: Path) -> None:
    service = EisledgerService(settings(tmp_path))
    adapter = FakeMailbox(
        [
            FetchedMail(
                "1:12",
                raw_mail("<smtp-challenge@example.com>", attachment=False),
            )
        ]
    )
    adapter.delivery_failures = 1
    worker = MailWorker(service, adapter, 60)
    with pytest.raises(RuntimeError, match="synthetic SMTP failure"):
        worker.cycle()
    pending = service.store.list_verification_outbound()[0]
    assert pending["delivery_status"] == "pending"
    assert pending["delivery_attempts"] == 1

    worker.cycle()
    delivered = service.store.list_verification_outbound()[0]
    assert delivered["delivery_status"] == "sent"
    assert delivered["delivery_attempts"] == 2
    assert hashlib.sha256(adapter.deliveries[0][1]).digest() == hashlib.sha256(
        adapter.deliveries[1][1]
    ).digest()
    first = BytesParser(policy=policy.default).parsebytes(adapter.deliveries[0][1])
    second = BytesParser(policy=policy.default).parsebytes(adapter.deliveries[1][1])
    assert first["Message-ID"] == second["Message-ID"]
    assert str(first["Message-ID"]) == delivered["external_message_id"]
    assert service.store.list_tenants() == []


def test_verification_recovery_finishes_provisioning_and_release(
    tmp_path: Path, monkeypatch
) -> None:
    service = EisledgerService(settings(tmp_path))
    service.receive_raw_mail(raw_mail("<recover-original@example.com>"))
    reply = threaded_reply(service, "<recover-verification@example.com>")
    provision = service.odoo.provision
    provision_calls = 0

    def interrupted_once(*args, **kwargs):
        nonlocal provision_calls
        provision_calls += 1
        if provision_calls == 1:
            raise RuntimeError("synthetic provisioning interruption")
        return provision(*args, **kwargs)

    monkeypatch.setattr(service.odoo, "provision", interrupted_once)
    with pytest.raises(RuntimeError, match="synthetic provisioning interruption"):
        receive_authenticated(service, reply)
    challenge = service.store.latest_challenge_for_email("client@example.com")
    assert challenge["status"] == "verifying"
    assert len(service.store.list_tenants()) == 1
    assert service.store.list_tenants()[0]["status"] == "provisioning_failed"

    recovered = service.recover_onboarding()
    assert len(recovered) == 1
    assert recovered[0]["status"] == "queued"
    assert len(service.store.list_tenants()) == 1
    assert provision_calls == 2
    assert service.store.get_onboarding_inbound(
        "<recover-original@example.com>"
    )["released_at"] is not None
    profile = service.store.sender_authentication_profile("client@example.com")
    assert profile["enrolled_from_message_id"] == "<recover-verification@example.com>"
    with service.store.connect() as connection:
        assert connection.execute(
            "SELECT COUNT(*) FROM sender_authentication_profiles"
        ).fetchone()[0] == 1


def test_inbound_is_acknowledged_only_after_durable_acceptance(tmp_path: Path) -> None:
    service = EisledgerService(settings(tmp_path))
    adapter = FakeMailbox([FetchedMail("1:7", raw_mail())])

    def assert_accepted(_: str) -> None:
        staged = service.store.get_onboarding_inbound("<incoming@example.com>")
        assert staged is not None
        assert service.store.latest_challenge_for_email("client@example.com") is not None
        assert len(service.store.list_verification_outbound()) == 1

    adapter.on_acknowledge = assert_accepted
    worker = MailWorker(service, adapter, 60)
    worker.cycle()
    worker.stop()
    assert adapter.acknowledged == ["1:7"]


def test_inbound_failure_is_not_acknowledged(tmp_path: Path, monkeypatch) -> None:
    service = EisledgerService(settings(tmp_path))
    adapter = FakeMailbox([FetchedMail("1:8", raw_mail())])
    worker = MailWorker(service, adapter, 60)
    monkeypatch.setattr(
        service, "receive_raw_mail", lambda _: (_ for _ in ()).throw(OSError("disk full"))
    )
    with pytest.raises(OSError, match="disk full"):
        worker.cycle()
    assert adapter.acknowledged == []


def test_malformed_inbound_is_durably_quarantined_before_ack(tmp_path: Path) -> None:
    service = EisledgerService(settings(tmp_path))
    malformed = b"From: client@example.com\r\n\r\nNo Message-ID"
    adapter = FakeMailbox([FetchedMail("1:9", malformed)])

    def assert_quarantined(_: str) -> None:
        assert list((tmp_path / "control" / "mail-quarantine").rglob("*.eml"))

    adapter.on_acknowledge = assert_quarantined
    MailWorker(service, adapter, 60).cycle()
    assert adapter.acknowledged == ["1:9"]


def test_duplicate_fetch_resolves_to_existing_job(tmp_path: Path) -> None:
    service = EisledgerService(settings(tmp_path))
    raw = raw_mail()
    service.receive_raw_mail(raw)
    adapter = FakeMailbox([FetchedMail("1:10", raw)])
    worker = MailWorker(service, adapter, 60)
    worker.cycle()
    worker.stop()
    assert adapter.acknowledged == ["1:10"]
    assert service.store.get_onboarding_inbound("<incoming@example.com>") is not None
    assert len(service.store.list_verification_outbound()) == 1
    assert service.store.list_tenants() == []


def test_acknowledgement_failure_does_not_duplicate_challenge(
    tmp_path: Path,
) -> None:
    service = EisledgerService(settings(tmp_path))
    raw = raw_mail("<ack-retry@example.com>")
    first_adapter = FakeMailbox([FetchedMail("1:11", raw)])
    first_adapter.on_acknowledge = lambda _: (_ for _ in ()).throw(
        OSError("synthetic IMAP failure")
    )
    first_worker = MailWorker(service, first_adapter, 60)
    with pytest.raises(OSError, match="synthetic IMAP failure"):
        first_worker.cycle()
    first_worker.stop()

    assert service.store.get_onboarding_inbound("<ack-retry@example.com>") is not None

    retry_adapter = FakeMailbox([FetchedMail("1:11", raw)])
    MailWorker(service, retry_adapter, 60).cycle()
    assert retry_adapter.acknowledged == ["1:11"]
    assert len(service.store.list_verification_outbound()) == 1
    assert service.store.list_tenants() == []


def test_outbound_retry_reuses_raw_message_and_stable_message_id(tmp_path: Path) -> None:
    configured = replace(settings(tmp_path), mail_sender="books@example.com")
    service = EisledgerService(configured)
    service.create_client("client@example.com")
    job, _ = service.receive_mail(mail("<reply-source@example.com>"))
    service.process_job(job["id"])
    outbound = service.store.list_outbound(job["tenant_id"])[0]
    assert outbound["delivery_status"] == "pending"

    adapter = FakeMailbox()
    adapter.delivery_failures = 1
    worker = MailWorker(service, adapter, 60)
    with pytest.raises(RuntimeError, match="synthetic SMTP failure"):
        worker.cycle()
    after_failure = service.store.get_outbound(outbound["id"])
    assert after_failure["delivery_status"] == "pending"
    assert after_failure["delivery_attempts"] == 1

    worker.cycle()
    delivered = service.store.get_outbound(outbound["id"])
    assert delivered["delivery_status"] == "sent"
    assert delivered["delivery_attempts"] == 2
    assert adapter.deliveries[0][1] == adapter.deliveries[1][1]
    parsed = BytesParser(policy=policy.default).parsebytes(adapter.deliveries[1][1])
    assert parsed["Message-ID"] == delivered["external_message_id"]
    assert parsed["In-Reply-To"] == "<reply-source@example.com>"


def test_real_mail_configuration_requires_complete_valid_values(tmp_path: Path) -> None:
    incomplete = replace(settings(tmp_path), mail_mode="imap_smtp")
    with pytest.raises(ValueError) as exc_info:
        incomplete.validate_mail()
    message = str(exc_info.value)
    assert "EISLEDGER_MAIL_PASSWORD" in message
    assert "not-a-real-secret" not in message

    configured = real_mail_settings(tmp_path)
    configured.validate_mail()
    assert "not-a-real-secret" not in repr(configured)
    assert "operator@example.com" not in repr(configured)

    with pytest.raises(ValueError, match="EISLEDGER_SMTP_TLS_MODE"):
        replace(configured, smtp_tls_mode="sometimes").validate_mail()
    with pytest.raises(ValueError, match="AUTHENTICATION_MODE"):
        replace(configured, mail_authentication_mode="synthetic").validate_mail()
    with pytest.raises(ValueError, match="TRUSTED_AUTHSERV_IDS"):
        replace(configured, trusted_authserv_ids=()).validate_mail()
    with pytest.raises(ValueError, match="TRUSTED_AUTHSERV_IDS"):
        replace(configured, trusted_authserv_ids=("mx..receiver.example",)).validate_mail()
    with pytest.raises(ValueError, match="header-stripping guarantee"):
        replace(configured, auth_results_receiver_guarantee=False).validate_mail()


def test_mail_credentials_never_enter_workspace_jobs_or_control_data(
    tmp_path: Path,
) -> None:
    configured = real_mail_settings(tmp_path)
    service = EisledgerService(configured)
    tenant, _ = service.create_client("client@example.com")
    evidence = establish_profile(service, tenant)
    job, _ = service.receive_raw_mail(raw_mail(), evidence)
    service.process_job(job["id"])

    persisted = b"".join(
        path.read_bytes()
        for path in tmp_path.rglob("*")
        if path.is_file()
    )
    assert b"not-a-real-secret" not in persisted
    assert b"operator@example.com" not in persisted


def test_settings_from_env_keeps_mock_default_and_loads_explicit_real_mode(
    tmp_path: Path, monkeypatch
) -> None:
    names = [
        "EISLEDGER_MAIL_MODE",
        "EISLEDGER_IMAP_HOST",
        "EISLEDGER_IMAP_PORT",
        "EISLEDGER_IMAP_TLS_MODE",
        "EISLEDGER_SMTP_HOST",
        "EISLEDGER_SMTP_PORT",
        "EISLEDGER_SMTP_TLS_MODE",
        "EISLEDGER_MAIL_USERNAME",
        "EISLEDGER_MAIL_PASSWORD",
        "EISLEDGER_IMAP_MAILBOX",
        "EISLEDGER_MAIL_SENDER",
        "EISLEDGER_MAIL_AUTHENTICATION_MODE",
        "EISLEDGER_MAIL_TRUSTED_AUTHSERV_IDS",
        "EISLEDGER_MAIL_AUTH_RESULTS_RECEIVER_GUARANTEE",
    ]
    for name in names:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("EISLEDGER_DATA_ROOT", str(tmp_path))
    defaults = Settings.from_env()
    assert defaults.mail_mode == "mock"
    assert defaults.verification_expiry_hours == 24

    configured = real_mail_settings(tmp_path)
    values = {
        "EISLEDGER_MAIL_MODE": configured.mail_mode,
        "EISLEDGER_IMAP_HOST": configured.imap_host,
        "EISLEDGER_IMAP_PORT": str(configured.imap_port),
        "EISLEDGER_IMAP_TLS_MODE": configured.imap_tls_mode,
        "EISLEDGER_SMTP_HOST": configured.smtp_host,
        "EISLEDGER_SMTP_PORT": str(configured.smtp_port),
        "EISLEDGER_SMTP_TLS_MODE": configured.smtp_tls_mode,
        "EISLEDGER_MAIL_USERNAME": configured.mail_username,
        "EISLEDGER_MAIL_PASSWORD": configured.mail_password,
        "EISLEDGER_IMAP_MAILBOX": configured.imap_mailbox,
        "EISLEDGER_MAIL_SENDER": configured.mail_sender,
        "EISLEDGER_MAIL_AUTHENTICATION_MODE": configured.mail_authentication_mode,
        "EISLEDGER_MAIL_TRUSTED_AUTHSERV_IDS": ",".join(
            configured.trusted_authserv_ids
        ),
        "EISLEDGER_MAIL_AUTH_RESULTS_RECEIVER_GUARANTEE": "receiver_strips_forged",
    }
    for name, value in values.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("EISLEDGER_VERIFICATION_EXPIRY_HOURS", "12")
    loaded = Settings.from_env()
    assert loaded.mail_mode == "imap_smtp"
    assert loaded.imap_port == 993
    assert loaded.mail_sender == "books@example.com"
    assert loaded.verification_expiry_hours == 12
    assert loaded.mail_authentication_mode == "authentication_results"
    assert loaded.trusted_authserv_ids == ("mx.receiver.example",)
    assert loaded.auth_results_receiver_guarantee is True


def test_standard_library_adapter_peeks_acknowledges_and_sends_exact_bytes(
    tmp_path: Path, monkeypatch
) -> None:
    raw = raw_mail()
    imap_instances = []
    smtp_instances = []

    class FakeImap:
        def __init__(self, *args, **kwargs):
            self.commands = []
            imap_instances.append(self)

        def login(self, username, password):
            self.commands.append(("login", username, password))

        def select(self, mailbox):
            self.commands.append(("select", mailbox))
            return "OK", [b"1"]

        def response(self, name):
            return name, [b"42"]

        def uid(self, command, *args):
            self.commands.append((command, *args))
            if command == "SEARCH":
                return "OK", [b"7"]
            if command == "FETCH":
                return "OK", [(b"7 (BODY[] {1}", raw), b")"]
            return "OK", [None]

        def logout(self):
            self.commands.append(("logout",))

    class FakeSmtp:
        def __init__(self, *args, **kwargs):
            self.commands = []
            smtp_instances.append(self)

        def ehlo(self):
            self.commands.append(("ehlo",))

        def starttls(self, context):
            self.commands.append(("starttls", context))

        def login(self, username, password):
            self.commands.append(("login", username, password))

        def sendmail(self, sender, recipients, content):
            self.commands.append(("sendmail", sender, recipients, content))

        def quit(self):
            self.commands.append(("quit",))

    monkeypatch.setattr("eisledger.mail.imaplib.IMAP4_SSL", FakeImap)
    monkeypatch.setattr("eisledger.mail.smtplib.SMTP", FakeSmtp)
    adapter = ImapSmtpMailbox(real_mail_settings(tmp_path))
    fetched = adapter.fetch_unacknowledged()
    assert len(fetched) == 1
    assert fetched[0].token == "42:7"
    assert fetched[0].raw == raw
    assert fetched[0].authentication is not None
    assert fetched[0].authentication.trusted is False
    assert fetched[0].authentication.reason == "missing_evidence"
    assert ("FETCH", b"7", "(BODY.PEEK[])") in imap_instances[0].commands

    adapter.acknowledge(fetched[0].token)
    assert ("STORE", "7", "+FLAGS.SILENT", r"(\Seen)") in imap_instances[1].commands

    adapter.deliver("client@example.com", raw)
    send = next(command for command in smtp_instances[0].commands if command[0] == "sendmail")
    assert send[1:] == ("books@example.com", ["client@example.com"], raw)


def test_store_upgrades_existing_outbound_schema(tmp_path: Path) -> None:
    database = tmp_path / "legacy.sqlite3"
    with sqlite3.connect(database) as connection:
        connection.executescript(
            """CREATE TABLE tenants (
                id TEXT PRIMARY KEY, email TEXT NOT NULL UNIQUE, legal_name TEXT,
                odoo_database TEXT NOT NULL UNIQUE, workspace TEXT NOT NULL UNIQUE,
                status TEXT NOT NULL, created_at TEXT NOT NULL
            );
            CREATE TABLE messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id TEXT NOT NULL REFERENCES tenants(id),
                external_message_id TEXT NOT NULL UNIQUE, sender TEXT NOT NULL,
                subject TEXT NOT NULL, body TEXT NOT NULL, raw_path TEXT NOT NULL,
                attachments_json TEXT NOT NULL, created_at TEXT NOT NULL
            );
            CREATE TABLE jobs (
                id TEXT PRIMARY KEY, tenant_id TEXT NOT NULL REFERENCES tenants(id),
                message_id INTEGER NOT NULL REFERENCES messages(id), status TEXT NOT NULL,
                result_json TEXT, error TEXT, created_at TEXT NOT NULL,
                started_at TEXT, finished_at TEXT
            );
            CREATE TABLE outbound_messages (
                id TEXT PRIMARY KEY, tenant_id TEXT, job_id TEXT, recipient TEXT,
                subject TEXT, body TEXT, raw_path TEXT, created_at TEXT
            );"""
        )
        connection.execute(
            """INSERT INTO tenants VALUES
               ('tnt_old', 'client@example.com', NULL, 'acct_tnt_old',
                'tenants/tnt_old/workspace', 'ready', '2026-01-01')"""
        )
        connection.execute(
            """INSERT INTO messages VALUES
               (1, 'tnt_old', '<source@example.com>', 'client@example.com',
                'Source', 'Body', 'inbox/source/message.eml', '[]', '2026-01-01')"""
        )
        connection.execute(
            """INSERT INTO jobs VALUES
               ('job_old', 'tnt_old', 1, 'succeeded', NULL, NULL,
                '2026-01-01', '2026-01-01', '2026-01-01')"""
        )
        connection.execute(
            """INSERT INTO outbound_messages VALUES
               ('mail_old', 'tnt_old', 'job_old', 'client@example.com',
                'Subject', 'Body', 'outbox/mail_old.eml', '2026-01-01')"""
        )
    store = Store(database)
    outbound = store.get_outbound("mail_old")
    assert outbound["delivery_status"] == "sent"
    assert outbound["delivered_at"] == "2026-01-01"
    assert outbound["delivery_attempts"] == 0
    assert outbound["external_message_id"] == "<legacy-mail_old@eisledger.invalid>"
    assert store.claim_outbound() is None

    # Simulate a database already touched by the earlier uncommitted migration,
    # alongside a genuinely new pending reply from the real-mail implementation.
    with store.connect() as connection:
        connection.execute(
            """UPDATE outbound_messages
               SET delivery_status = 'pending', delivered_at = NULL
               WHERE id = 'mail_old'"""
        )
    store.create_outbound(
        {
            "id": "mail_new",
            "tenant_id": "tnt_old",
            "job_id": "job_old",
            "external_message_id": "<reply-job_old@example.com>",
            "recipient": "client@example.com",
            "subject": "New subject",
            "body": "New body",
            "raw_path": "outbox/mail_new.eml",
            "created_at": "2026-02-01",
        }
    )

    repaired = Store(database)
    assert repaired.get_outbound("mail_old")["delivery_status"] == "sent"
    assert repaired.get_outbound("mail_old")["delivered_at"] == "2026-01-01"
    assert repaired.get_outbound("mail_new")["delivery_status"] == "pending"
    assert repaired.get_outbound("mail_new")["delivered_at"] is None
    assert repaired.claim_outbound()["id"] == "mail_new"


def test_legacy_code_challenge_requires_fresh_reply_thread_challenge(
    tmp_path: Path,
) -> None:
    database = tmp_path / "control" / "eisledger.sqlite3"
    database.parent.mkdir(parents=True)
    with sqlite3.connect(database) as connection:
        connection.executescript(
            """CREATE TABLE onboarding_inbound_messages (
                external_message_id TEXT PRIMARY KEY, sender TEXT NOT NULL,
                raw_path TEXT NOT NULL, kind TEXT NOT NULL, challenge_id TEXT,
                received_at TEXT NOT NULL, handled_at TEXT, released_at TEXT
            );
            CREATE TABLE verification_challenges (
                id TEXT PRIMARY KEY, email TEXT NOT NULL UNIQUE,
                original_external_message_id TEXT NOT NULL UNIQUE,
                code_hash TEXT NOT NULL, status TEXT NOT NULL,
                failed_attempts INTEGER NOT NULL DEFAULT 0,
                max_attempts INTEGER NOT NULL,
                resend_count INTEGER NOT NULL DEFAULT 0,
                max_resends INTEGER NOT NULL, current_outbound_id TEXT NOT NULL,
                verification_external_message_id TEXT, created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL, last_sent_at TEXT NOT NULL,
                verified_at TEXT
            );
            CREATE TABLE verification_outbound_messages (
                id TEXT PRIMARY KEY, challenge_id TEXT NOT NULL,
                recipient TEXT NOT NULL, external_message_id TEXT NOT NULL UNIQUE,
                raw_path TEXT NOT NULL, delivery_status TEXT NOT NULL DEFAULT 'pending',
                delivery_attempts INTEGER NOT NULL DEFAULT 0,
                last_delivery_error TEXT, delivered_at TEXT, created_at TEXT NOT NULL
            );"""
        )
        connection.execute(
            """INSERT INTO onboarding_inbound_messages
               VALUES ('<legacy-original@example.com>', 'client@example.com',
                       'mail-onboarding/legacy.eml', 'original', 'vrf_legacy',
                       '2000-01-01T00:00:00+00:00', NULL, NULL)"""
        )
        connection.execute(
            """INSERT INTO verification_challenges
               VALUES ('vrf_legacy', 'client@example.com',
                       '<legacy-original@example.com>', 'old-code-hash', 'pending',
                       0, 5, 2, 0, 'vmail_legacy', NULL,
                       '2000-01-01T00:00:00+00:00',
                       '2099-01-01T00:00:00+00:00',
                       '2000-01-01T00:00:00+00:00', NULL)"""
        )
        connection.execute(
            """INSERT INTO verification_outbound_messages
               (id, challenge_id, recipient, external_message_id, raw_path,
                delivery_status, created_at)
               VALUES ('vmail_legacy', 'vrf_legacy', 'client@example.com',
                       '<legacy-code-mail@example.com>', 'legacy-outbound.eml',
                       'pending', '2000-01-01T00:00:00+00:00')"""
        )

    service = EisledgerService(settings(tmp_path))
    migrated = service.store.get_challenge("vrf_legacy")
    assert migrated["challenge_kind"] == "legacy_code"
    assert migrated["resend_count"] == 0
    assert migrated["max_resends"] == 1
    assert service.store.get_verification_outbound("vmail_legacy")[
        "delivery_status"
    ] == "superseded"
    assert service.store.claim_verification_outbound() is None

    service.receive_raw_mail(
        raw_mail(
            "<legacy-code-reply@example.com>",
            attachment=False,
            in_reply_to="<legacy-code-mail@example.com>",
        )
    )
    current = service.store.get_challenge("vrf_legacy")
    assert current["challenge_kind"] == "reply_thread"
    assert current["status"] == "pending"
    assert current["current_outbound_id"] != "vmail_legacy"
    assert service.store.list_tenants() == []
    with service.store.connect() as connection:
        assert connection.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 0


def test_fastapi_lifespan_starts_and_stops_real_mail_worker(tmp_path: Path) -> None:
    configured = real_mail_settings(tmp_path)
    service = EisledgerService(configured)
    adapter = FakeMailbox()
    application = create_app(configured, service, adapter)

    with TestClient(application) as client:
        for _ in range(50):
            response = client.get("/health")
            if response.json()["mail"]["last_success_at"]:
                break
            time.sleep(0.01)
        payload = response.json()
        assert payload["mail"]["mode"] == "imap_smtp"
        assert payload["mail"]["authentication"] == {
            "mode": "authentication_results",
            "required": True,
            "trusted_boundary_configured": True,
            "trusted_authserv_count": 1,
        }
        assert payload["mail"]["running"] is True
        assert payload["mail"]["last_error"] is None
        assert "not-a-real-secret" not in response.text
    assert adapter.closed is True
