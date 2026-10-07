from __future__ import annotations

import copy
import hashlib
import json
import shutil
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from eisledger.company import company_profile
from eisledger.migrations import migrate
from eisledger.store import Store
from eisledger.vault_migrations import migrate_publications
from test_vault import configured_service, verified_tenant, LedgerSource

MIGRATIONS = Path(__file__).resolve().parents[1] / "src/eisledger/migrations"


def legacy_database(path):
    db = sqlite3.connect(path)
    db.executescript((MIGRATIONS / "001_baseline.sql").read_text())
    db.execute("INSERT INTO tenants VALUES ('tnt_1','owner@example.invalid','Old','db','workspace','working','now')")
    db.execute("INSERT INTO messages VALUES (1,'tnt_1','inbound','owner@example.invalid','subject','body','raw','[]','now')")
    db.execute("INSERT INTO jobs VALUES ('job_1','tnt_1',1,'succeeded',NULL,NULL,'now',NULL,NULL)")
    db.execute("INSERT INTO onboarding_inbound_messages VALUES ('first','unknown@example.invalid','raw','first',NULL,'now',NULL,NULL)")
    db.execute("""INSERT INTO verification_challenges
        VALUES ('challenge','unknown@example.invalid','first','pending',0,2,'verify',NULL,'now','later','now',NULL)""")
    db.execute("INSERT INTO vault_subjects VALUES ('subject','tnt_1','active','now',NULL)")
    db.execute("INSERT INTO routing_identities VALUES ('owner@example.invalid','tnt_1','now')")
    db.execute("""INSERT INTO vault_magic_links
        VALUES ('link','subject','tnt_1','owner@example.invalid','token','active','vault','now','later',NULL,NULL)""")
    common = ("sending", 3, "prior error", None, "now")
    db.execute("INSERT INTO outbound_messages VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
               ("reply","tnt_1","job_1","reply-mid","owner@example.invalid","subject","body","tenant.eml",*common))
    db.execute("INSERT INTO verification_outbound_messages VALUES (?,?,?,?,?,?,?,?,?,?)",
               ("verify","challenge","unknown@example.invalid","verify-mid","control.eml",*common))
    db.execute("INSERT INTO vault_outbound_messages VALUES (?,?,?,?,?,?,?,?,?,?,?)",
               ("vault","link","tnt_1","owner@example.invalid","vault-mid","vault.eml",*common))
    db.commit()
    return db


def test_legacy_delivery_migration_preserves_history_and_is_repeatable(tmp_path):
    path = tmp_path / "control.sqlite3"
    db = legacy_database(path)
    original = {}
    for table in ("outbound_messages", "verification_outbound_messages", "vault_outbound_messages"):
        db.row_factory = sqlite3.Row
        original.update({row["id"]: dict(row) for row in db.execute(f"SELECT * FROM {table}")})
    db.close()
    store = Store(path)
    Store(path)
    with store.connect() as db:
        for row in db.execute("SELECT * FROM outbound_deliveries"):
            assert all(row[key] == value for key, value in original[row["id"]].items())
        assert db.execute("SELECT count(*) FROM schema_migrations").fetchone()[0] == 5
        assert not db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE '%outbound_messages'").fetchall()
    store.recover_deliveries()
    with ThreadPoolExecutor(max_workers=4) as executor:
        claimed = list(executor.map(lambda _: store.claim_delivery(), range(4)))
    rows = [row for row in claimed if row]
    assert {row["purpose"] for row in rows} == {"accounting", "verification", "vault"}
    assert len({row["id"] for row in rows}) == 3
    assert all(row["delivery_attempts"] == 4 for row in rows)


def test_migration_failure_rolls_back_legacy_records(tmp_path):
    path = tmp_path / "control.sqlite3"
    db = legacy_database(path)
    # Old schemas allowed duplicate Message-IDs across queues. Refuse a lossy merge.
    db.execute("UPDATE vault_outbound_messages SET external_message_id='reply-mid'")
    db.commit()
    db.close()
    with pytest.raises(sqlite3.IntegrityError):
        Store(path)
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT count(*) FROM outbound_messages").fetchone()[0] == 1
        assert db.execute("SELECT count(*) FROM vault_outbound_messages").fetchone()[0] == 1
        assert not db.execute("SELECT name FROM sqlite_master WHERE name='outbound_deliveries'").fetchall()


def test_applied_migration_edits_and_newer_database_are_rejected(tmp_path):
    directory = tmp_path / "migrations"
    shutil.copytree(MIGRATIONS, directory)
    db = sqlite3.connect(tmp_path / "db")
    migrate(db, directory)
    (directory / "002_outbound_deliveries.sql").write_text("-- changed\n" + (directory / "002_outbound_deliveries.sql").read_text())
    with pytest.raises(ValueError, match="changed"):
        migrate(db, directory)
    with pytest.raises(ValueError, match="newer"):
        (directory / "002_outbound_deliveries.sql").unlink()
        migrate(db, directory)


def publication(service, tenant):
    subject = service.vault._subject(tenant["id"])
    service.vault.projections.publish(tenant, subject)
    root = service.settings.resolved_vault_public_root / "subjects" / subject["id"] / "current"
    return subject, root, json.loads((root / "manifest.json").read_bytes())


def view_bytes(root, manifest):
    return {name: (root / ref["path"]).read_bytes() for name, ref in manifest["views"].items()}


def test_failed_publication_never_changes_any_previously_published_view(tmp_path, monkeypatch):
    service = configured_service(tmp_path)
    tenant = verified_tenant(service, "atomic@example.invalid")
    subject, root, before = publication(service, tenant)
    original = view_bytes(root, before)
    write = service.vault.projections._write_changed
    writes = []

    def fail_late(path, content):
        writes.append(path)
        if path.name == "summary.json":
            raise OSError("simulated disk failure after accounting views")
        write(path, content)

    monkeypatch.setattr(service.vault.projections, "_write_changed", fail_late)
    with pytest.raises(OSError):
        service.vault.projections.publish(tenant, subject)
    assert len(writes) > 1
    assert json.loads((root / "manifest.json").read_bytes()) == before
    assert view_bytes(root, before) == original
    monkeypatch.setattr(service.vault.projections, "_write_changed", write)
    service.vault.projections.publish(tenant, subject)
    after = json.loads((root / "manifest.json").read_bytes())
    assert after["publication"] != before["publication"]
    assert view_bytes(root, before) == original
    assert all(ref["source"] == "public" for ref in after["views"].values())


@pytest.mark.parametrize("layout", ["workspace", "legacy"])
def test_publication_migration_freezes_existing_views_without_odoo(tmp_path, layout):
    service = configured_service(tmp_path)
    tenant = verified_tenant(service, "migration@example.invalid")
    subject, root, manifest = publication(service, tenant)
    expected = view_bytes(root, manifest)
    old = copy.deepcopy(manifest)
    old["version"] = 5
    if layout == "workspace":
        workspace = service.workspaces.workspace(tenant["id"])
        target = workspace / "reports/accounting/grand-livre.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(expected["grand_livre"])
        old["views"]["grand_livre"] = {"source": "workspace", "path": "reports/accounting/grand-livre.json"}
        (root / "manifest.json").write_text(json.dumps(old))
    else:
        version = "vpub_" + "a" * 20
        old["projection"] = version
        old["views"] = {name: ref["path"] for name, ref in old["views"].items()}
        legacy = root.parent / "versions" / version
        shutil.copytree(root, legacy)
        raw = json.dumps(old).encode()
        (legacy / "manifest.json").write_bytes(raw)
        (root.parent / "current.json").write_text(json.dumps({"version": version, "manifest_sha256": hashlib.sha256(raw).hexdigest()}))
        (root / "manifest.json").unlink()
    migrate_publications(service.settings, service.store)
    current = json.loads((root / "manifest.json").read_bytes())
    assert current["version"] == 6
    assert current["updated_at"] == manifest["updated_at"]
    assert view_bytes(root, current) == expected
    migrate_publications(service.settings, service.store)
    assert json.loads((root / "manifest.json").read_bytes()) == current
    if layout == "workspace":
        target.write_text("changed outside publication")
        assert view_bytes(root, current) == expected


def test_company_ownership_and_email_use_same_published_name(tmp_path):
    service = configured_service(tmp_path)
    tenant = verified_tenant(service, "company@example.invalid")
    workspace = service.workspaces.workspace(tenant["id"])
    path = workspace / "company/profile.json"
    profile = json.loads(path.read_bytes())
    profile.update(legal_name="Old workspace name", vat_number="OLD", vat_filing_frequency="quarterly")
    path.write_text(json.dumps(profile))

    class Source(LedgerSource):
        def read(self, tenant):
            return {**super().read(tenant), "source": "odoo",
                    "companies": [{"id": 1, "name": "Configured SARL", "vat": False}]}

    service.vault.projections.source = Source()
    _, root, manifest = publication(service, tenant)
    company = json.loads(view_bytes(root, manifest)["company"])["company"]
    assert company["legal_name"] == "Configured SARL"
    assert company["vat_number"] is None  # Never fall back to stale intake facts.
    assert company["vat_filing_frequency"] == "Needs confirmation"
    assert service.vault.company_name(tenant) == company["legal_name"]
    assert json.loads(path.read_bytes())["legal_name"] == "Old workspace name"
    with pytest.raises(ValueError, match="exactly one"):
        company_profile(workspace, tenant, {"source": "odoo", "companies": [{}, {}]})
