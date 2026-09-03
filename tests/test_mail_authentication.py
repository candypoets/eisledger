from __future__ import annotations

import sqlite3
from email import policy
from email.message import EmailMessage
from pathlib import Path

import pytest

from eisledger.mail_auth import (
    authentication_decision,
    authentication_results_evidence,
    synthetic_authentication_evidence,
)
from eisledger.models import AuthenticationEvidence
from eisledger.service import EisledgerService
from eisledger.store import Store
from test_mail import CountingRuntime, raw_mail, threaded_reply
from test_service import settings


def evidence(
    *,
    sender: str = "client@example.com",
    trusted: bool = True,
    reason: str | None = None,
    authserv_id: str = "mock.receiver.invalid",
    dmarc: str | None = "pass",
    dmarc_domain: str | None = "example.com",
    dkim: str | None = "pass",
    signer: str | None = "example.com",
    identity: str | None = "client@example.com",
    spf: str | None = "pass",
    spf_domain: str | None = "example.com",
    spf_identity: str | None = "client@example.com",
) -> AuthenticationEvidence:
    return AuthenticationEvidence(
        source="synthetic",
        trusted=trusted,
        reason=reason,
        authserv_id=authserv_id,
        dmarc_result=dmarc,
        dmarc_from_domain=dmarc_domain,
        dkim_result=dkim,
        dkim_signing_domain=signer,
        dkim_identity=identity,
        spf_result=spf,
        spf_domain=spf_domain,
        spf_identity=spf_identity,
    )


def authenticated_header(
    *,
    authserv_id: str = "mx.receiver.example",
    dmarc: str = "pass",
    dkim: str = "pass",
    signer: str = "example.com",
) -> str:
    return (
        f"{authserv_id}; dkim={dkim} header.d={signer} "
        f"header.i=client@{signer}; spf=pass "
        "smtp.mailfrom=client@example.com; "
        f"dmarc={dmarc} header.from=example.com"
    )


def raw_with_headers(*values: str) -> bytes:
    message = EmailMessage()
    message["From"] = "Client <client@example.com>"
    message["To"] = "books@example.com"
    message["Message-ID"] = "<auth-header@example.com>"
    message["Subject"] = "Authentication test"
    for value in values:
        message["Authentication-Results"] = value
    message.set_content("Untrusted business input.\n")
    return message.as_bytes(policy=policy.default)


def enrolled_service(tmp_path: Path) -> tuple[EisledgerService, CountingRuntime, dict]:
    runtime = CountingRuntime()
    service = EisledgerService(settings(tmp_path), runtime=runtime)
    service.receive_raw_mail(raw_mail("<auth-enrollment-root@example.com>"))
    reply = threaded_reply(service, "<auth-enrollment-reply@example.com>")
    job, created = service.receive_raw_mail(reply, evidence())
    assert created is True
    assert job is not None
    profile = service.store.sender_authentication_profile("client@example.com")
    assert profile is not None
    return service, runtime, profile


def test_receiver_authentication_results_are_selected_deterministically() -> None:
    parsed = authentication_results_evidence(
        raw_with_headers(authenticated_header()), ("mx.receiver.example",)
    )
    assert parsed.trusted is True
    assert parsed.authserv_id == "mx.receiver.example"
    assert parsed.dmarc_result == "pass"
    assert parsed.dmarc_from_domain == "example.com"
    assert parsed.dkim_result == "pass"
    assert parsed.dkim_signing_domain == "example.com"
    assert parsed.dkim_identity == "client@example.com"
    assert parsed.spf_domain == "example.com"
    assert parsed.spf_identity == "client@example.com"


def test_namecheap_style_spf_fallback_is_receiver_trusted_and_aligned() -> None:
    raw = raw_with_headers(
        "asp-relay-pe.jellyfish.systems; "
        'dkim=none ("invalid DKIM record") '
        "header.d=eisledger.example header.s=privateemail; "
        "dmarc=none; spf=pass "
        "smtp.mailfrom=accounts@eisledger.example"
    ).replace(b"client@example.com", b"accounts@eisledger.example")
    parsed = authentication_results_evidence(
        raw, ("asp-relay-pe.jellyfish.systems",)
    )

    assert parsed.trusted is True
    assert parsed.dkim_result == "none"
    assert parsed.dmarc_result == "none"
    assert parsed.spf_result == "pass"
    assert parsed.spf_domain == "eisledger.example"
    assert parsed.spf_identity == "accounts@eisledger.example"
    assert authentication_decision(
        "accounts@eisledger.example", parsed, enrollment=True
    ) == ("enrollment_pass", "authenticated_aligned_spf")


@pytest.mark.parametrize(
    ("candidate", "expected_reason"),
    [
        (None, "missing_evidence"),
        (evidence(dmarc="fail"), "dmarc_failed"),
        (evidence(dmarc_domain="other.example"), "dmarc_from_mismatch"),
        (
            evidence(
                dkim="fail", signer=None, identity=None, spf="fail", spf_domain=None
            ),
            "dkim_failed",
        ),
        (
            evidence(
                dkim=None, signer=None, identity=None, spf=None, spf_domain=None
            ),
            "missing_dkim",
        ),
        (
            evidence(
                signer="attacker.example",
                identity="client@attacker.example",
                spf="fail",
                spf_domain=None,
            ),
            "dkim_misaligned",
        ),
        (
            evidence(
                trusted=False,
                reason="wrong_authserv_id",
                authserv_id="attacker.receiver.invalid",
                dmarc=None,
                dmarc_domain=None,
                dkim=None,
                signer=None,
                identity=None,
            ),
            "wrong_authserv_id",
        ),
        (
            evidence(
                trusted=False,
                reason="malformed_evidence",
                dmarc=None,
                dmarc_domain=None,
                dkim=None,
                signer=None,
                identity=None,
            ),
            "malformed_evidence",
        ),
        (
            evidence(
                trusted=False,
                reason="ambiguous_trusted_headers",
                dmarc=None,
                dmarc_domain=None,
                dkim=None,
                signer=None,
                identity=None,
            ),
            "ambiguous_trusted_headers",
        ),
    ],
)
def test_known_sender_authentication_failures_never_create_work(
    tmp_path: Path,
    candidate: AuthenticationEvidence | None,
    expected_reason: str,
) -> None:
    service, runtime, _ = enrolled_service(tmp_path)
    before_jobs = _count(service, "jobs")
    before_outbound = len(service.store.list_verification_outbound())
    before_status = service.store.tenant_by_email("client@example.com")["status"]
    message_id = f"<rejected-{expected_reason}@example.com>"

    job, created = service.receive_raw_mail(raw_mail(message_id), candidate)

    assert job is None
    assert created is False
    assert _count(service, "jobs") == before_jobs
    assert runtime.calls == 0
    assert service.store.tenant_by_email("client@example.com")["status"] == before_status
    assert len(service.store.list_verification_outbound()) == before_outbound
    decision = service.store.get_authentication_decision(message_id)
    assert decision["decision"] == "rejected"
    assert decision["reason"] == expected_reason
    assert (service.settings.data_root / decision["raw_path"]).is_file()
    events = _audit(service, "mail.authentication_rejected")
    assert events[-1]["authentication_reason"] == expected_reason


def test_repeated_hard_failures_do_not_generate_backscatter(
    tmp_path: Path,
) -> None:
    service, runtime, _ = enrolled_service(tmp_path)
    existing_challenges = len(service.store.list_verification_outbound())
    existing_jobs = _count(service, "jobs")

    for index in range(12):
        assert service.receive_raw_mail(
            raw_mail(f"<hard-dmarc-failure-{index}@example.com>"),
            evidence(dmarc="fail"),
        ) == (None, False)

    assert len(service.store.list_verification_outbound()) == existing_challenges
    assert _count(service, "jobs") == existing_jobs
    assert runtime.calls == 0


def test_failed_replay_cannot_overwrite_a_durable_accepted_decision(
    tmp_path: Path,
) -> None:
    service, _, _ = enrolled_service(tmp_path)
    message_id = "<durable-auth-decision@example.com>"
    raw = raw_mail(message_id)
    job, created = service.receive_raw_mail(raw, evidence())
    assert created is True

    assert service.receive_raw_mail(raw) == (None, False)
    decision = service.store.get_authentication_decision(message_id)
    assert decision["decision"] == "accepted"
    assert decision["reason"] == "authenticated_aligned_dkim"
    assert service.store.job_for_message(job["message_id"])["id"] == job["id"]


def test_changed_aligned_signer_suspends_profile_until_explicit_review(
    tmp_path: Path,
) -> None:
    service, _, profile = enrolled_service(tmp_path)
    changed = evidence(
        signer="mail.example.com", identity="client@mail.example.com"
    )
    message_id = "<changed-signer@example.com>"

    assert service.receive_raw_mail(raw_mail(message_id), changed) == (None, False)
    suspended = service.store.sender_authentication_profile("client@example.com")
    assert suspended["status"] == "review_required"
    assert suspended["dkim_signing_domain"] == profile["dkim_signing_domain"]

    service.approve_sender_authentication_change(
        "client@example.com", message_id, "security-review"
    )
    active = service.store.sender_authentication_profile("client@example.com")
    assert active["status"] == "active"
    assert active["dkim_signing_domain"] == "mail.example.com"

    fresh, created = service.receive_raw_mail(
        raw_mail("<after-signer-review@example.com>"), changed
    )
    assert created is True
    assert fresh is not None
    # The quarantined transition message is evidence only and is never released.
    assert service.store.message_by_external_id(message_id) is None


def test_legacy_route_requires_reviewed_profile_then_a_fresh_message(
    tmp_path: Path,
) -> None:
    service = EisledgerService(settings(tmp_path))
    tenant, _ = service.create_client("legacy@example.com")
    legacy_evidence = synthetic_authentication_evidence("legacy@example.com")
    candidate_id = "<legacy-profile-candidate@example.com>"

    assert service.receive_raw_mail(
        raw_mail(candidate_id, sender="legacy@example.com"), legacy_evidence
    ) == (None, False)
    candidate = service.store.get_authentication_decision(candidate_id)
    assert candidate["reason"] == "profile_missing"
    assert service.store.message_by_external_id(candidate_id) is None

    profile = service.approve_sender_authentication_change(
        "legacy@example.com", candidate_id, "security-review"
    )
    assert profile["tenant_id"] == tenant["id"]
    assert profile["status"] == "active"
    assert service.store.message_by_external_id(candidate_id) is None

    fresh, created = service.receive_raw_mail(
        raw_mail(
            "<legacy-after-review@example.com>", sender="legacy@example.com"
        ),
        legacy_evidence,
    )
    assert created is True
    assert fresh["tenant_id"] == tenant["id"]


def test_raw_authentication_results_cannot_override_adapter_verdict(
    tmp_path: Path,
) -> None:
    service, runtime, _ = enrolled_service(tmp_path)
    raw = raw_mail("<forged-auth-results@example.com>").replace(
        b"From:",
        (
            "Authentication-Results: "
            + authenticated_header()
            + "\nFrom:"
        ).encode(),
        1,
    )
    adapter_verdict = evidence(
        trusted=False,
        reason="wrong_authserv_id",
        dmarc=None,
        dmarc_domain=None,
        dkim=None,
        signer=None,
        identity=None,
    )

    assert service.receive_raw_mail(raw, adapter_verdict) == (None, False)
    assert service.store.message_by_external_id("<forged-auth-results@example.com>") is None
    assert runtime.calls == 0


def test_multiple_headers_claiming_trusted_authserv_id_are_ambiguous() -> None:
    parsed = authentication_results_evidence(
        raw_with_headers(authenticated_header(), authenticated_header()),
        ("mx.receiver.example",),
    )
    assert parsed.trusted is False
    assert parsed.reason == "ambiguous_trusted_headers"


def test_verification_reply_enrolls_profile_once_and_new_root_reuses_tenant(
    tmp_path: Path,
) -> None:
    service, _, profile = enrolled_service(tmp_path)
    assert profile["normalized_from"] == "client@example.com"
    assert profile["trusted_authserv_id"] == "mock.receiver.invalid"
    assert profile["dmarc_result"] == "pass"
    assert profile["dkim_signing_domain"] == "example.com"
    assert profile["dkim_identity"] == "client@example.com"
    assert profile["spf_domain"] == "example.com"
    assert profile["enrolled_from_message_id"] == "<auth-enrollment-reply@example.com>"

    later_raw = raw_mail("<authenticated-new-root@example.com>")
    later, created = service.receive_raw_mail(later_raw, evidence())
    assert created is True
    assert later["tenant_id"] == profile["tenant_id"]
    duplicate, duplicate_created = service.receive_raw_mail(later_raw, evidence())
    assert duplicate_created is False
    assert duplicate["id"] == later["id"]
    assert _count(service, "jobs") == 2
    assert _count(service, "sender_authentication_profiles") == 1
    assert _count(service, "verification_challenges") == 1


def test_receiver_trusted_aligned_spf_can_enroll_and_route_without_dkim_or_dmarc(
    tmp_path: Path,
) -> None:
    runtime = CountingRuntime()
    service = EisledgerService(settings(tmp_path), runtime=runtime)
    service.receive_raw_mail(raw_mail("<spf-root@example.com>"))
    reply = threaded_reply(service, "<spf-enrollment@example.com>")
    spf_only = evidence(
        dmarc="none",
        dmarc_domain=None,
        dkim="none",
        signer=None,
        identity=None,
        spf="pass",
        spf_domain="example.com",
        spf_identity="client@example.com",
    )

    first, created = service.receive_raw_mail(reply, spf_only)

    assert created is True
    assert first is not None
    profile = service.store.sender_authentication_profile("client@example.com")
    assert profile["dmarc_result"] == "none"
    assert profile["dkim_signing_domain"] == ""
    assert profile["spf_domain"] == "example.com"
    assert profile["spf_identity"] == "client@example.com"
    later, later_created = service.receive_raw_mail(
        raw_mail("<spf-later@example.com>"), spf_only
    )
    assert later_created is True
    assert later["tenant_id"] == profile["tenant_id"]
    decision = service.store.get_authentication_decision("<spf-later@example.com>")
    assert decision["reason"] == "authenticated_aligned_spf"


def test_spf_fallback_rejects_a_spoofed_from_domain(tmp_path: Path) -> None:
    service, runtime, _ = enrolled_service(tmp_path)
    spoof = evidence(
        dmarc="none",
        dmarc_domain=None,
        dkim="none",
        signer=None,
        identity=None,
        spf="pass",
        spf_domain="attacker.example",
        spf_identity="client@attacker.example",
    )

    assert service.receive_raw_mail(
        raw_mail("<spf-spoof@example.com>"), spoof
    ) == (None, False)
    assert runtime.calls == 0
    decision = service.store.get_authentication_decision("<spf-spoof@example.com>")
    assert decision["reason"] == "spf_misaligned"


def test_spf_fallback_rejects_a_different_local_part_on_the_same_domain(
    tmp_path: Path,
) -> None:
    service = EisledgerService(settings(tmp_path))
    wrong_mailbox = evidence(
        dmarc="none",
        dmarc_domain=None,
        dkim="none",
        signer=None,
        identity=None,
        spf="pass",
        spf_domain="example.com",
        spf_identity="attacker@example.com",
    )

    assert service.receive_raw_mail(
        raw_mail("<spf-same-domain-spoof@example.com>"), wrong_mailbox
    ) == (None, False)
    assert service.store.list_tenants() == []
    assert authentication_decision(
        "client@example.com", wrong_mailbox, enrollment=True
    ) == ("rejected", "spf_misaligned")


def test_verification_reply_missing_authentication_never_provisions(
    tmp_path: Path,
) -> None:
    runtime = CountingRuntime()
    service = EisledgerService(settings(tmp_path), runtime=runtime)
    service.receive_raw_mail(raw_mail("<unauthenticated-root@example.com>"))
    reply = threaded_reply(service, "<unauthenticated-reply@example.com>")

    assert service.receive_raw_mail(reply) == (None, False)
    assert service.store.list_tenants() == []
    assert _count(service, "jobs") == 0
    assert runtime.calls == 0
    decision = service.store.get_authentication_decision(
        "<unauthenticated-reply@example.com>"
    )
    assert decision["reason"] == "missing_evidence"


def test_migration_adds_empty_profiles_and_legacy_routes_fail_closed(
    tmp_path: Path,
) -> None:
    database = tmp_path / "legacy.sqlite3"
    with sqlite3.connect(database) as connection:
        connection.executescript(
            """CREATE TABLE tenants (
                id TEXT PRIMARY KEY, email TEXT NOT NULL UNIQUE, legal_name TEXT,
                odoo_database TEXT NOT NULL UNIQUE, workspace TEXT NOT NULL UNIQUE,
                status TEXT NOT NULL, created_at TEXT NOT NULL
            );
            CREATE TABLE routing_identities (
                email TEXT PRIMARY KEY, tenant_id TEXT NOT NULL, verified_at TEXT NOT NULL
            );
            CREATE TABLE messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT, tenant_id TEXT NOT NULL,
                external_message_id TEXT NOT NULL UNIQUE, sender TEXT NOT NULL,
                subject TEXT NOT NULL, body TEXT NOT NULL, raw_path TEXT NOT NULL,
                attachments_json TEXT NOT NULL, created_at TEXT NOT NULL
            );
            CREATE TABLE jobs (
                id TEXT PRIMARY KEY, tenant_id TEXT NOT NULL, message_id INTEGER NOT NULL,
                status TEXT NOT NULL, result_json TEXT, error TEXT, created_at TEXT NOT NULL,
                started_at TEXT, finished_at TEXT
            );"""
        )
        connection.execute(
            """INSERT INTO tenants VALUES
               ('tnt_legacy', 'legacy@example.com', NULL, 'acct_tnt_legacy',
                'tenants/tnt_legacy/workspace', 'ready', '2026-01-01')"""
        )
        connection.execute(
            """INSERT INTO routing_identities VALUES
               ('legacy@example.com', 'tnt_legacy', '2026-01-01')"""
        )
        connection.execute(
            """INSERT INTO messages VALUES
               (1, 'tnt_legacy', '<legacy-untrusted@example.com>',
                'legacy@example.com', 'Legacy', 'Body', 'inbox/legacy/message.eml',
                '[]', '2026-01-01')"""
        )
        connection.execute(
            """INSERT INTO jobs
               VALUES ('job_legacy', 'tnt_legacy', 1, 'queued', NULL, NULL,
                       '2026-01-01', NULL, NULL)"""
        )

    store = Store(database)
    assert store.sender_authentication_profile("legacy@example.com") is None
    migrated_job = store.get_job("job_legacy")
    assert migrated_job["status"] == "failed"
    assert migrated_job["error"] == (
        "sender authentication unavailable after security upgrade"
    )
    assert migrated_job["finished_at"] is not None
    assert store.recoverable_jobs() == []
    with store.connect() as connection:
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
    assert "sender_authentication_profiles" in tables
    assert "inbound_authentication_decisions" in tables


def test_migration_never_recovers_an_unauthenticated_verification_reply(
    tmp_path: Path,
) -> None:
    database = tmp_path / "interrupted.sqlite3"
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
                code_hash TEXT NOT NULL, challenge_kind TEXT NOT NULL,
                status TEXT NOT NULL, failed_attempts INTEGER NOT NULL,
                max_attempts INTEGER NOT NULL, resend_count INTEGER NOT NULL,
                max_resends INTEGER NOT NULL, current_outbound_id TEXT NOT NULL,
                verification_external_message_id TEXT, created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL, last_sent_at TEXT NOT NULL,
                verified_at TEXT
            );"""
        )
        connection.execute(
            """INSERT INTO onboarding_inbound_messages VALUES
               ('<legacy-root@example.com>', 'legacy@example.com',
                'control/root.eml', 'original', 'vrf_interrupted',
                '2026-01-01', NULL, NULL)"""
        )
        connection.execute(
            """INSERT INTO verification_challenges VALUES
               ('vrf_interrupted', 'legacy@example.com',
                '<legacy-root@example.com>', '', 'reply_thread', 'verifying',
                0, 0, 0, 1, 'vmail_interrupted',
                '<legacy-reply@example.com>', '2026-01-01', '2026-01-02',
                '2026-01-01', NULL)"""
        )

    store = Store(database)
    assert store.get_challenge("vrf_interrupted")["status"] == (
        "authentication_review_required"
    )
    assert store.recoverable_verifications() == []


def _count(service: EisledgerService, table: str) -> int:
    assert table in {
        "jobs",
        "verification_challenges",
        "sender_authentication_profiles",
    }
    with service.store.connect() as connection:
        return int(connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])


def _audit(service: EisledgerService, event_type: str) -> list[dict]:
    import json

    with service.store.connect() as connection:
        rows = connection.execute(
            "SELECT details_json FROM audit_events WHERE event_type = ? ORDER BY id",
            (event_type,),
        ).fetchall()
    return [json.loads(row["details_json"]) for row in rows]
