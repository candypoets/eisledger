from __future__ import annotations

import base64
import importlib.util
import json
from pathlib import Path

import pytest

SPEC = importlib.util.spec_from_file_location(
    "goal_full_year_fixtures", Path(__file__).parents[1] / "acceptance/goal_full_year_fixtures.py"
)
assert SPEC and SPEC.loader
loader = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(loader)


def source_pack(tmp_path, name="consulting"):
    root = tmp_path / "pack"
    case = root / name
    documents = case / "documents"
    documents.mkdir(parents=True)
    files = {"company.pdf": b"synthetic source PDF", "bank.csv": b"ref,amount\r\nA,10\r\n"}
    for filename, content in files.items():
        (documents / filename).write_bytes(content)
    manifest = {
        "scenario": name, "status": "ready", "company": "Synthetic Source Company",
        "stages": [{"key": f"secret_future_control_{index}",
                    "text": f"Original body {index}\r\nExact Unicode é\n",
                    "files": ["company.pdf"] if index != 1 else ["bank.csv"]}
                   for index in range(8)],
        "files": {filename: {"sha256": loader.sha256(content), "bytes": len(content)}
                  for filename, content in files.items()},
        "authoring_resource": {"database": "never_connect_or_clone"},
        "source_authoring": {"classified_account": "do_not_feed_model"},
        "frozen_odoo_source_sha256": "authoring_hash_not_model_input",
    }
    path = case / "manifest.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    (case / "private-expectations.json").write_text("must not read: invalid JSON")
    (root / (name + "-odoo-source.json")).write_text("must not read: authoring ledger")
    (root / (name + "-inputs.json")).write_text("must not read: classification oracle")
    return root, path, documents, manifest, files


def replace_manifest(path, manifest):
    path.write_text(json.dumps(manifest), encoding="utf-8")


@pytest.mark.parametrize("name", loader.SCENARIOS)
def test_exact_source_inputs_and_explicit_absent_transport_for_all_journeys(tmp_path, name):
    root, path, _, manifest, files = source_pack(tmp_path, name)
    fixture = loader.load_full_year_workload(name, pack=root)
    assert fixture["legal_name"] == manifest["company"]
    assert fixture["simulation_mode"] is True
    assert fixture["source_manifest_sha256"] == loader.sha256(path.read_bytes())
    assert len(fixture["mails"]) == 8
    for index, mail in enumerate(fixture["mails"]):
        assert mail["text"] == manifest["stages"][index]["text"]
        assert mail["body_sha256"] == loader.sha256(mail["text"].encode("utf-8"))
        assert mail["source_message_id"] is None
        assert mail["received_at"] is None and mail["original_received_at"] is None
        assert mail["original_raw_sha256"] is None
        assert mail["retained_replay_raw_path"] is None
        assert mail["retained_replay_raw_sha256"] is None
        assert mail["retained_source_json_pointer"] == f"/stages/{index}"
        assert mail["transport_provenance"]["accepted_timestamp_authority"] == "trusted_benchmark_admission_clock"
        for attachment in mail["attachments"]:
            assert base64.b64decode(attachment["content_base64"]) == files[attachment["filename"]]
            assert attachment["sha256"] == loader.sha256(files[attachment["filename"]])
    assert fixture["mails"][0]["attachments"] == fixture["mails"][2]["attachments"]
    assert fixture["mails"][0]["source_identity"] != fixture["mails"][2]["source_identity"]
    serialized = json.dumps(fixture)
    for forbidden in ("secret_future_control", "never_connect_or_clone", "classified_account",
                      "authoring_hash_not_model_input", "classification oracle"):
        assert forbidden not in serialized
    summary = loader.fixture_summary(fixture)
    assert summary["unique_document_count"] == 2
    assert "Original body" not in json.dumps(summary)


def test_changed_source_hash_or_size_is_not_admitted(tmp_path):
    root, path, docs, manifest, _ = source_pack(tmp_path)
    (docs / "company.pdf").write_bytes(b"changed")
    with pytest.raises(ValueError, match="identity/hash mismatch"):
        loader.load_full_year_workload("consulting", pack=root)
    manifest["files"]["company.pdf"]["sha256"] = loader.sha256(b"changed")
    replace_manifest(path, manifest)
    with pytest.raises(ValueError, match="identity/hash mismatch"):
        loader.load_full_year_workload("consulting", pack=root)


def test_manifest_pin_rejects_changed_body_before_admission(tmp_path):
    root, path, _, manifest, _ = source_pack(tmp_path)
    pin = loader.sha256(path.read_bytes())
    original = loader.load_full_year_workload("consulting", pack=root, expected_manifest_sha256=pin)
    manifest["stages"][0]["text"] = "changed body"
    replace_manifest(path, manifest)
    with pytest.raises(ValueError, match="manifest hash mismatch"):
        loader.load_full_year_workload("consulting", pack=root, expected_manifest_sha256=pin)
    changed = loader.load_full_year_workload("consulting", pack=root)
    assert changed["mails"][0]["body_sha256"] != original["mails"][0]["body_sha256"]
    assert changed["mails"][0]["source_identity"] != original["mails"][0]["source_identity"]


@pytest.mark.parametrize("filename", ["../outside.pdf", "/outside.pdf", "nested/a.pdf", "a\\b.pdf", ".", ""])
def test_path_escape_names_rejected(tmp_path, filename):
    root, path, _, manifest, _ = source_pack(tmp_path)
    manifest["stages"][0]["files"] = [filename]
    replace_manifest(path, manifest)
    with pytest.raises(ValueError, match="contained basename"):
        loader.load_full_year_workload("consulting", pack=root)


def test_source_symlink_escape_rejected(tmp_path):
    root, _, docs, _, files = source_pack(tmp_path)
    outside = tmp_path / "outside.pdf"
    outside.write_bytes(files["company.pdf"])
    (docs / "company.pdf").unlink()
    (docs / "company.pdf").symlink_to(outside)
    with pytest.raises(ValueError, match="symlinks"):
        loader.load_full_year_workload("consulting", pack=root)


def test_contained_attachment_symlink_is_also_rejected(tmp_path):
    root, _, docs, _, files = source_pack(tmp_path)
    target = docs / "original.pdf"
    target.write_bytes(files["company.pdf"])
    (docs / "company.pdf").unlink()
    (docs / "company.pdf").symlink_to(target)
    with pytest.raises(ValueError, match="symlinks"):
        loader.load_full_year_workload("consulting", pack=root)


def test_private_oracle_pdf_is_not_model_input_even_if_hash_verified(tmp_path):
    root, path, docs, manifest, _ = source_pack(tmp_path)
    content = b"evaluator-only answers disguised as PDF"
    (docs / "private-oracle.pdf").write_bytes(content)
    manifest["files"]["private-oracle.pdf"] = {"sha256": loader.sha256(content), "bytes": len(content)}
    manifest["stages"][0]["files"].append("private-oracle.pdf")
    replace_manifest(path, manifest)
    with pytest.raises(ValueError, match="Private evaluation"):
        loader.load_full_year_workload("consulting", pack=root)


def test_case_directory_symlink_escape_rejected(tmp_path):
    root, _, _, _, _ = source_pack(tmp_path)
    outside = tmp_path / "outside_case"
    (root / "consulting").rename(outside)
    (root / "consulting").symlink_to(outside, target_is_directory=True)
    with pytest.raises(ValueError, match="escapes"):
        loader.load_full_year_workload("consulting", pack=root)


@pytest.mark.parametrize("change,expected", [
    ("unknown_file", "missing from source inventory"),
    ("duplicate", "Duplicate attachment"),
    ("unused_file", "not released"),
    ("not_ready", "must be ready"),
    ("wrong_case", "match the selected workload"),
    ("seven_stages", "eight original stages"),
    ("bad_body", "body must be a string"),
    ("bad_size", "nonnegative integer"),
    ("bad_hash", "exact lowercase"),
])
def test_inconsistent_manifest_is_rejected(tmp_path, change, expected):
    root, path, _, manifest, _ = source_pack(tmp_path)
    if change == "unknown_file":
        manifest["stages"][0]["files"] = ["not-delivered.pdf"]
    elif change == "duplicate":
        manifest["stages"][0]["files"] *= 2
    elif change == "unused_file":
        manifest["stages"][1]["files"] = ["company.pdf"]
    elif change == "not_ready":
        manifest["status"] = "draft"
    elif change == "wrong_case":
        manifest["scenario"] = "payroll"
    elif change == "seven_stages":
        manifest["stages"].pop()
    elif change == "bad_body":
        manifest["stages"][0]["text"] = None
    elif change == "bad_size":
        manifest["files"]["company.pdf"]["bytes"] = True
    elif change == "bad_hash":
        manifest["files"]["company.pdf"]["sha256"] = "not-a-hash"
    replace_manifest(path, manifest)
    with pytest.raises(ValueError, match=expected):
        loader.load_full_year_workload("consulting", pack=root)


def test_unknown_case_never_opens_source_pack(tmp_path):
    with pytest.raises(ValueError, match="Unknown full-year"):
        loader.load_full_year_workload("unknown", pack=tmp_path / "missing")
