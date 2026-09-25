from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import hashlib

import pytest
from test_email_contributors import raw, setup  # noqa: F401

from eisledger.contributors import fingerprint
from eisledger.mail import parse_inbound
from eisledger.mail_auth import authentication_results_evidence
from eisledger.mail_recovery import recover_owner_cc


@pytest.fixture
def rejected(setup):
    service, tenant, _a, _second, _b = setup
    service.settings = replace(service.settings, mail_mode="imap_smtp",
                               mail_authentication_mode="authentication_results",
                               trusted_authserv_ids=("mock.receiver.invalid",),
                               auth_results_receiver_guarantee=True)
    content = raw("<recover@example.com>", sender=tenant["email"], to="books@example.com",
                  cc="ordinary@example.net", Authentication_Results=(
                      "mock.receiver.invalid; dmarc=pass header.from=eisledger.example; "
                      "dkim=pass header.d=eisledger.example header.i=client@eisledger.example; "
                      "spf=pass smtp.mailfrom=client@eisledger.example"))
    mail = parse_inbound(content)
    evidence = authentication_results_evidence(content, service.settings.trusted_authserv_ids)
    service.store.bind_mail_fingerprint(mail.message_id, fingerprint(mail))
    service._reject_contribution(mail, evidence, "contributor_verified_client_missing")
    profile = service.workspaces.workspace(tenant["id"]) / "company" / "profile.json"
    args = dict(message_id=mail.message_id, tenant_id=tenant["id"],
                raw_sha256=hashlib.sha256(content).hexdigest(),
                profile_sha256=hashlib.sha256(profile.read_bytes()).hexdigest(),
                operator="test operator", authorization="User approves current fixture context and owner reply")
    return service, tenant, content, args


def test_recovery_preserves_rejection_and_bytes_atomic_idempotent(rejected):
    service, tenant, content, args = rejected
    original = service.store.get_authentication_decision(args["message_id"])
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: recover_owner_cc(service, **args), range(2)))
    assert sorted(created for _, created in results) == [False, True]
    assert results[0][0]["id"] == results[1][0]["id"]
    assert service.store.get_authentication_decision(args["message_id"]) == original
    message = service.store.get_message(results[0][0]["message_id"])
    assert message["authentication"]["decision"] == "accepted"
    assert message["original_authentication"]["decision"] == "rejected"
    assert message["recovery"]["profile_sha256"] == args["profile_sha256"]
    assert service.workspaces.read_inbound(tenant["id"], message["raw_path"]) == content
    assert service.workspaces.read_control_mail(original["raw_path"]) == content
    with service.store.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM inbound_mail_recoveries").fetchone()[0] == 1
        assert db.execute("SELECT COUNT(*) FROM audit_events WHERE event_type='mail.owner_cc_recovered'").fetchone()[0] == 1
        assert db.execute("SELECT disposition FROM mail_intake_fingerprints WHERE external_message_id=?",
                          (args["message_id"],)).fetchone()[0] == "accepted"
    assert service.store.list_outbound(tenant["id"]) == []


@pytest.mark.parametrize("change", ["raw", "context", "tenant", "profile", "recipient", "boundary", "fingerprint"])
def test_recovery_preconditions_fail_closed(rejected, change):
    service, tenant, _content, args = rejected
    if change == "raw":
        args["raw_sha256"] = "0" * 64
    elif change == "context":
        args["profile_sha256"] = "0" * 64
    elif change == "tenant":
        args["tenant_id"] = "tnt_wrong"
    elif change == "boundary":
        service.settings = replace(service.settings, auth_results_receiver_guarantee=False)
    else:
        with service.store.connect() as db:
            if change == "profile":
                db.execute("UPDATE sender_authentication_profiles SET status='suspended' WHERE routing_email=?", (tenant["email"],))
            elif change == "recipient":
                db.execute("INSERT INTO routing_identities(email,tenant_id,verified_at) VALUES (?,?,?)",
                           ("ordinary@example.net", tenant["id"], "2026-09-08"))
            else:
                db.execute("UPDATE mail_intake_fingerprints SET fingerprint='wrong'")
    with pytest.raises(ValueError):
        recover_owner_cc(service, **args)
    assert service.store.message_by_external_id(args["message_id"]) is None
    with service.store.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM inbound_mail_recoveries").fetchone()[0] == 0
        assert db.execute("SELECT disposition FROM mail_intake_fingerprints WHERE external_message_id=?",
                          (args["message_id"],)).fetchone()[0] == "rejected"


def test_recovery_storage_failure_rolls_back_without_release(rejected, monkeypatch):
    service, _tenant, _content, args = rejected
    def fail(*_):
        raise OSError("storage failed")
    monkeypatch.setattr(service.workspaces, "store_inbound", fail)
    with pytest.raises(OSError):
        recover_owner_cc(service, **args)
    assert service.store.message_by_external_id(args["message_id"]) is None
    assert service.store.get_authentication_decision(args["message_id"])["decision"] == "rejected"
    with service.store.connect() as db:
        assert db.execute("SELECT disposition FROM mail_intake_fingerprints WHERE external_message_id=?",
                          (args["message_id"],)).fetchone()[0] == "rejected"


def test_job_start_serializes_tenant_across_service_instances(rejected):
    service, tenant, _content, args = rejected
    first, _ = recover_owner_cc(service, **args)
    with service.store.connect() as db:
        db.execute("INSERT INTO jobs(id,tenant_id,message_id,status,created_at) VALUES (?,?,?,?,?)",
                   ("job_another", tenant["id"], first["message_id"], "queued", "2099-01-01"))
    assert service.store.start_job(first["id"])
    assert not service.store.start_job("job_another")
    service.store.finish_job(first["id"], {})
    assert service.store.start_job("job_another")


def test_recovery_retry_cannot_rebind_and_receiver_evidence_cannot_be_rewritten(rejected):
    service, _tenant, _content, args = rejected
    recover_owner_cc(service, **args)
    with pytest.raises(ValueError, match="binding"):
        recover_owner_cc(service, **{**args, "profile_sha256": "0" * 64})
    with service.store.connect() as db:
        db.execute("UPDATE inbound_authentication_decisions SET dkim_identity='forged@example.com' WHERE external_message_id=?",
                   (args["message_id"],))
    with pytest.raises(ValueError, match="receiver evidence"):
        recover_owner_cc(service, **args)
