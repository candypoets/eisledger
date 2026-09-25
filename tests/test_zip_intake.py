import hashlib
import io
import zipfile

from eisledger.models import InboundAttachment, InboundMail
from eisledger.workspace import WorkspaceManager, _archive_members


def archive(files):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zipped:
        for name, content in files.items():
            zipped.writestr(name, content)
    return out.getvalue()


def test_nested_zip_members_become_verified_inbox_sources(tmp_path):
    invoice = b"%PDF-1.4\ninvoice bytes"
    nested = archive({"invoice.pdf": invoice})
    outer = archive({"docs/invoice.pdf": invoice, "docs/nested.zip": nested,
                     "docs/transactions.csv": b"date,amount\n2023-01-01,10\n",
                     "docs/.DS_Store": b"desktop metadata"})
    manager = WorkspaceManager(tmp_path, tmp_path)
    mail = InboundMail("<zip-test@example.com>", "client@example.com", "Documents", "",
                       (InboundAttachment("batch.zip", "application/zip", outer),), b"raw")
    _, stored = manager.store_inbound("tnt_zip", mail)
    assert [item["filename"] for item in stored] == ["batch.zip", "invoice.pdf", "transactions.csv"]
    assert stored[1]["archive_member_path"] == "batch.zip!docs/invoice.pdf"
    assert stored[2]["content_type"] == "text/csv"
    for item in stored:
        content = (manager.workspace("tnt_zip") / item["stored_path"]).read_bytes()
        assert hashlib.sha256(content).hexdigest() == item["sha256"]


def test_unsafe_zip_is_preserved_without_extracting_members(tmp_path):
    manager = WorkspaceManager(tmp_path, tmp_path)
    content = archive({"../outside.pdf": b"%PDF-1.4"})
    mail = InboundMail("<unsafe@example.com>", "client@example.com", "Documents", "",
                       (InboundAttachment("unsafe.zip", "application/zip", content),), b"raw")
    _, stored = manager.store_inbound("tnt_zip", mail)
    assert len(stored) == 1
    assert stored[0]["archive_error"] == "ZIP member has an unsafe path"
    assert not (tmp_path / "outside.pdf").exists()


def test_zip_expansion_has_size_and_depth_bounds():
    too_many = archive({f"{index}.txt": b"x" for index in range(257)})
    try:
        list(_archive_members(too_many, parent="many.zip"))
    except ValueError as exc:
        assert "limit" in str(exc)
    else:
        raise AssertionError("ZIP member bound was not enforced")
