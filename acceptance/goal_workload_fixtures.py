"""Offline, hash-verified source loader for the retained JEV three-case campaign.

This reads private HTTP-test evidence, never a client database. The returned
fixture contains original source text and bytes, not old ledger/classification
results. Do not print or commit it: correspondence contains private identities
and historical vault links. Release its mails sequentially to a new tenant.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
from typing import Any

SCENARIOS = ("grandroute", "cignite", "saas")
DEFAULT_CAMPAIGN = Path("/srv/eisledger-jeff-test-library/benchmarks/20260930-new-three")
DEFAULT_TEST_ROOT = Path("/srv/eisledger-jeff-test")
LEGAL_NAMES = {
    "grandroute": "GrandRoute Motors S.à r.l.",
    "cignite": "Cignite Partners sàrl",
    "saas": None,
}


def sha256(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text())


def _inside(root: Path, relative: str) -> Path:
    path = (root / relative).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError("Source path escapes the retained test workspace")
    return path


def load_workload(
    name: str,
    *,
    campaign: Path = DEFAULT_CAMPAIGN,
    test_root: Path = DEFAULT_TEST_ROOT,
) -> dict[str, Any]:
    """Return a matched-input fixture; raise on missing or inconsistent evidence."""
    if name not in SCENARIOS:
        raise ValueError(f"Unknown workload: {name}")
    source_root = campaign / name
    manifest_path = source_root / "manifest.json"
    manifest_bytes = manifest_path.read_bytes()
    manifest = json.loads(manifest_bytes)
    workspace = test_root / "tenants" / manifest["tenant_id"] / "workspace"
    mails = []
    for index, step in enumerate(manifest["steps"], 1):
        source_dir = source_root / f'{index:02}-{step["source_job"]}'
        original = _read_json(source_dir / "main-job.json")
        source = original["message"]
        source_inventory = _read_json(source_dir / "input-manifest.json")
        body_hash = sha256(source["body"].encode("utf-8"))
        if body_hash != source_inventory["body_sha256"]:
            raise ValueError(f"Original body hash mismatch: {name}/{index}")
        replay = _read_json(test_root / "jobs" / step["job_id"] / "job.json")["message"]
        source_attachments = source["attachments"]
        replay_attachments = replay["attachments"]
        expected_attachments = source_inventory["attachments"]
        if not (len(source_attachments) == len(replay_attachments) == len(expected_attachments)):
            raise ValueError(f"Attachment count mismatch: {name}/{index}")
        attachments = []
        for original_attachment, replay_attachment, expected in zip(
            source_attachments, replay_attachments, expected_attachments, strict=True
        ):
            path = _inside(workspace, replay_attachment["stored_path"])
            content = path.read_bytes()
            digest = sha256(content)
            if any(
                digest != item["sha256"] or original_attachment["filename"] != item["filename"]
                for item in (original_attachment, replay_attachment, expected)
            ) or len(content) != expected["bytes"]:
                raise ValueError(f"Attachment identity/hash mismatch: {name}/{index}")
            attachments.append({
                "filename": original_attachment["filename"],
                "content_type": original_attachment["content_type"],
                "sha256": digest,
                "size": len(content),
                "source_path": str(path),
                "content_base64": base64.b64encode(content).decode("ascii"),
            })
        replay_raw = _inside(workspace, replay["raw_path"])
        replay_raw_hash = sha256(replay_raw.read_bytes())
        if replay_raw_hash != replay["raw_sha256"]:
            raise ValueError(f"Replay raw-message hash mismatch: {name}/{index}")
        mails.append({
            "source_job": step["source_job"],
            "source_message_id": source["external_message_id"],
            "subject": source["subject"],
            "text": source["body"],
            "received_at": source["created_at"],
            "body_sha256": body_hash,
            "original_raw_sha256": source.get("raw_sha256"),
            "retained_source_json_path": str(source_dir / "main-job.json"),
            "retained_replay_raw_path": str(replay_raw),
            "retained_replay_raw_sha256": replay_raw_hash,
            "attachments": attachments,
        })
    return {
        "scenario": name,
        "legal_name": LEGAL_NAMES[name],
        "simulation_mode": name == "grandroute",
        "source_manifest_path": str(manifest_path),
        "source_manifest_sha256": sha256(manifest_bytes),
        "source_boundary": "Retained HTTP-test source evidence only; fresh disposable ledger required",
        "mails": mails,
    }


def fixture_summary(fixture: dict[str, Any]) -> dict[str, Any]:
    """Public-safe inventory: no document text, sender, secrets, or source decisions."""
    return {
        "scenario": fixture["scenario"],
        "source_manifest_sha256": fixture["source_manifest_sha256"],
        "stage_count": len(fixture["mails"]),
        "stage_attachment_counts": [len(mail["attachments"]) for mail in fixture["mails"]],
        "unique_document_count": len({
            attachment["sha256"]
            for mail in fixture["mails"] for attachment in mail["attachments"]
        }),
        "body_hashes": [mail["body_sha256"] for mail in fixture["mails"]],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", choices=SCENARIOS)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    fixture = load_workload(args.scenario)
    if args.output:
        private_root = (Path(__file__).resolve().parents[1] / "runtime").resolve()
        output = args.output.resolve()
        if not output.is_relative_to(private_root):
            parser.error("Private source fixtures must be saved inside this worktree's runtime/")
        output.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        # Refuse overwrite, and make private permissions effective at creation.
        fd = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as stream:
            json.dump(fixture, stream, indent=2, ensure_ascii=False)
            stream.write("\n")
    print(json.dumps(fixture_summary(fixture), indent=2))


if __name__ == "__main__":
    main()
