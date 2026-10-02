from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

SPEC = importlib.util.spec_from_file_location(
    "goal_workload_fixtures", Path(__file__).parents[1] / "acceptance/goal_workload_fixtures.py"
)
assert SPEC and SPEC.loader
loader = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(loader)


def retained(tmp_path: Path):
    campaign = tmp_path / "campaign"
    test = tmp_path / "test"
    source_dir = campaign / "saas" / "01-original-job"
    source_dir.mkdir(parents=True)
    replay_dir = test / "jobs" / "replay-job"
    replay_dir.mkdir(parents=True)
    workspace = test / "tenants" / "test-tenant" / "workspace"
    (workspace / "inbox").mkdir(parents=True)
    content = b"synthetic source bytes"
    (workspace / "inbox/document.pdf").write_bytes(content)
    raw = b"synthetic replay raw message"
    (workspace / "inbox/message.eml").write_bytes(raw)
    attachment = {
        "filename": "document.pdf", "sha256": loader.sha256(content),
        "size": len(content), "stored_path": "inbox/document.pdf",
        "content_type": "application/pdf",
    }
    source = {
        "body": "Original\r\nbody", "subject": "Subject",
        "external_message_id": "<original@example.invalid>",
        "created_at": "2026-09-01T00:00:00+00:00", "attachments": [attachment],
        "raw_sha256": "original-raw-is-not-replay-raw",
    }
    replay = {
        **source, "body": "Original\nbody", "raw_path": "inbox/message.eml",
        "raw_sha256": loader.sha256(raw),
    }
    (source_dir / "main-job.json").write_text(json.dumps({
        "message": source, "previous_preparations": [{"secret_future_decision": True}],
    }))
    (source_dir / "input-manifest.json").write_text(json.dumps({
        "body_sha256": loader.sha256(source["body"].encode()),
        "attachments": [{"filename": "document.pdf", "sha256": loader.sha256(content), "bytes": len(content)}],
    }))
    (replay_dir / "job.json").write_text(json.dumps({"message": replay}))
    (campaign / "saas" / "manifest.json").write_text(json.dumps({
        "tenant_id": "test-tenant", "steps": [{"source_job": "original-job", "job_id": "replay-job"}],
    }))
    return campaign, test, source_dir, replay_dir, workspace


def test_original_body_is_preserved_and_prior_decisions_are_not_loaded(tmp_path):
    campaign, test, *_ = retained(tmp_path)
    fixture = loader.load_workload("saas", campaign=campaign, test_root=test)
    mail = fixture["mails"][0]
    assert mail["text"] == "Original\r\nbody"
    assert fixture["legal_name"] is None
    assert mail["original_raw_sha256"] != mail["retained_replay_raw_sha256"]
    assert "secret_future_decision" not in json.dumps(fixture)


def test_changed_source_bytes_fail_before_fixture_admission(tmp_path):
    campaign, test, _, _, workspace = retained(tmp_path)
    (workspace / "inbox/document.pdf").write_bytes(b"modified attachment")
    with pytest.raises(ValueError, match="identity/hash mismatch"):
        loader.load_workload("saas", campaign=campaign, test_root=test)


def test_changed_source_body_fails_before_fixture_admission(tmp_path):
    campaign, test, source_dir, *_ = retained(tmp_path)
    path = source_dir / "main-job.json"
    source = json.loads(path.read_text())
    source["message"]["body"] = "Changed"
    path.write_text(json.dumps(source))
    with pytest.raises(ValueError, match="body hash mismatch"):
        loader.load_workload("saas", campaign=campaign, test_root=test)


def test_replay_source_cannot_escape_retained_workspace(tmp_path):
    campaign, test, _, replay_dir, _ = retained(tmp_path)
    path = replay_dir / "job.json"
    job = json.loads(path.read_text())
    job["message"]["attachments"][0]["stored_path"] = "../../outside.pdf"
    path.write_text(json.dumps(job))
    with pytest.raises(ValueError, match="escapes"):
        loader.load_workload("saas", campaign=campaign, test_root=test)
