"""No live Odoo: exercise dependent calls, partial commits and one-use receipts."""
import json
import os
import stat
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from eisledger import odoo_cli
from eisledger.odoo_batch import load_plan, run_batch, validate_plan


def step(name, method, args=None, kwargs=None):
    return {"id": name, "model": "example.model", "method": method,
            "args": args or [], "kwargs": kwargs or {}}


def events(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def invoke(monkeypatch, path, receipt):
    monkeypatch.setattr(sys, "argv", ["eisledger-odoo", "batch", str(path), "--receipt", str(receipt)])
    odoo_cli.main()


def test_batch_reuses_client_and_actual_ids_with_durable_success_before_next_call(tmp_path, monkeypatch, capsys):
    receipt = tmp_path / "receipt.jsonl"
    plan = {"steps": [step("create", "create", [{"name": "Test"}]),
        step("post", "action_post", [[{"$ref": "create"}]]),
        step("read", "read", [[{"$ref": "create"}], ["state"]])]}
    path = tmp_path / "plan.json"; path.write_text(json.dumps(plan))
    calls = []; clients = []
    def execute(model, method, args, kwargs):
        calls.append((model, method, args, kwargs))
        if method == "create": return 91
        assert args[0] == [91]
        assert any(row.get("id") == "create" and row.get("result") == 91 for row in events(receipt))
        return [{"id": 91, "state": "posted"}] if method == "read" else True
    def factory():
        clients.append(1)
        return SimpleNamespace(execute_kw=execute)
    monkeypatch.setattr(odoo_cli, "_client", factory)
    invoke(monkeypatch, path, receipt)
    assert len(clients) == 1 and len(calls) == 3
    assert events(receipt)[-1] == {"status": "completed", "completed_steps": ["create", "post", "read"]}
    assert [json.loads(line) for line in capsys.readouterr().out.splitlines()] == events(receipt)
    assert receipt.stat().st_mode & 0o777 == 0o600


def test_failed_middle_call_cannot_be_hidden_by_a_successful_later_read(tmp_path, monkeypatch, capsys):
    calls = []
    def execute(model, method, args, kwargs):
        calls.append(method)
        if method == "write":
            raise RuntimeError("Invalid field. private-password at https://user:private-password@server/jsonrpc")
        return 13
    client = SimpleNamespace(execute_kw=execute, credentials=SimpleNamespace(password="private-password"))
    monkeypatch.setattr(odoo_cli, "_client", lambda: client)
    path = tmp_path / "plan.json"; receipt = tmp_path / "receipt.jsonl"
    path.write_text(json.dumps({"steps": [step("create", "create", [{}]),
        step("update", "write", [[{"$ref": "create"}], {"name": "Test"}]),
        step("read", "read", [[{"$ref": "create"}]])]}))
    with pytest.raises(SystemExit) as error:
        invoke(monkeypatch, path, receipt)
    assert error.value.code == 1 and calls == ["create", "write"]
    result = events(receipt)[-1]
    assert result["completed_steps"] == ["create"]
    assert result["outcome"] == "unknown_read_back_before_retry"
    assert "private-password" not in receipt.read_text() + capsys.readouterr().out
    assert "Invalid field" in result["message"]


def test_lost_response_is_not_retried_or_misrepresented_as_rollback(tmp_path):
    committed = []
    def execute(*_):
        committed.append(71)
        raise TimeoutError("response lost after server commit")
    receipt = tmp_path / "receipt"
    steps = validate_plan({"steps": [step("create", "create", [{}]), step("later", "custom_method")]}, odoo_cli._validate_call)
    assert not run_batch(steps, receipt, lambda: SimpleNamespace(execute_kw=execute), odoo_cli._validate_call, lambda _: None)
    assert committed == [71]
    assert events(receipt)[-1]["outcome"] == "unknown_read_back_before_retry"
    with pytest.raises(FileExistsError):
        run_batch(steps, receipt, lambda: pytest.fail("must not retry"), odoo_cli._validate_call)
    assert committed == [71]


def test_interrupted_rpc_leaves_started_receipt_and_no_automatic_resume(tmp_path):
    def execute(*_): raise KeyboardInterrupt
    receipt = tmp_path / "receipt"
    with pytest.raises(KeyboardInterrupt):
        run_batch([step("create", "create", [{}])], receipt,
                  lambda: SimpleNamespace(execute_kw=execute), odoo_cli._validate_call, lambda _: None)
    assert events(receipt)[-1]["status"] == "running"
    with pytest.raises(FileExistsError):
        run_batch([step("create", "create", [{}])], receipt, lambda: pytest.fail("no replay"), odoo_cli._validate_call)


@pytest.mark.parametrize("symlink", [False, True])
def test_existing_receipt_refused_before_loading_credentials(tmp_path, monkeypatch, symlink):
    path = tmp_path / "plan.json"; path.write_text(json.dumps({"steps": [step("read", "read", [[1]])]}))
    retained = tmp_path / "retained"; retained.write_text("old")
    receipt = tmp_path / "receipt"
    if symlink: receipt.symlink_to(retained)
    else: receipt.write_text("old")
    monkeypatch.setattr(odoo_cli, "_client", lambda: pytest.fail("must not connect"))
    with pytest.raises(SystemExit) as exc:
        invoke(monkeypatch, path, receipt)
    assert exc.value.code == 2
    assert receipt.read_text() == retained.read_text() == "old"


@pytest.mark.parametrize("plan", [
    [], {}, {"steps": []}, {"steps": [], "extra": True},
    {"steps": [step("one", "read"), step("one", "write")]},
    {"steps": [{**step("one", "read"), "extra": True}]},
    {"steps": [step("one", "write", [[1, {"name": "PRIVATE"}]])]},
    {"steps": [step("one", "read", [{"$ref": "later"}]), step("later", "create")]},
    {"steps": [step("one", "read", [{"$ref": "one"}])]},
    {"steps": [step("one", "read"), step("two", "read", [{"$ref": "one", "path": [True]}])]},
    {"steps": [step("one", "read"), step("two", "read", [{"$ref": "one", "extra": 1}])]},
])
def test_whole_plan_validation_precedes_every_rpc(tmp_path, monkeypatch, capsys, plan):
    path = tmp_path / "plan.json"; path.write_text(json.dumps(plan))
    receipt = tmp_path / "receipt"
    monkeypatch.setattr(odoo_cli, "_client", lambda: pytest.fail("must not connect"))
    with pytest.raises(SystemExit) as exc:
        invoke(monkeypatch, path, receipt)
    assert exc.value.code == 2 and not receipt.exists()
    assert "PRIVATE" not in capsys.readouterr().err


@pytest.mark.parametrize("bad", ['{"private":', '{"steps": NaN}', '{"steps": Infinity}', '{"steps": 1e400}'])
def test_non_json_and_non_finite_plan_rejected_without_echo(tmp_path, bad):
    path = tmp_path / "plan"; path.write_text(bad)
    with pytest.raises(ValueError, match="valid finite JSON"):
        load_plan(path, odoo_cli._validate_call)


@pytest.mark.parametrize("path,result", [([0, "id"], []), (["id"], []), ([0, "missing"], [{"id": 1}])])
def test_bad_reference_stops_before_dependent_rpc(tmp_path, path, result):
    calls = []
    def execute(*parameters): calls.append(parameters); return result
    steps = validate_plan({"steps": [step("read", "read", [[1]]),
        step("change", "write", [[{"$ref": "read", "path": path}], {"name": "Test"}])]}, odoo_cli._validate_call)
    receipt = tmp_path / "receipt"
    assert not run_batch(steps, receipt, lambda: SimpleNamespace(execute_kw=execute), odoo_cli._validate_call, lambda _: None)
    assert len(calls) == 1 and events(receipt)[-1]["outcome"] == "not_called"


def test_reference_path_and_custom_methods_are_not_an_allowlist(tmp_path):
    calls = []
    def execute(model, method, args, kwargs):
        calls.append((method, args))
        return [{"id": 37}] if method == "search_read" else False
    steps = validate_plan({"steps": [step("find", "search_read", [[]]),
        step("operate", "tenant_custom_operation", [[{"$ref": "find", "path": [0, "id"]}]])]}, odoo_cli._validate_call)
    receipt = tmp_path / "receipt"
    assert run_batch(steps, receipt, lambda: SimpleNamespace(execute_kw=execute), odoo_cli._validate_call, lambda _: None)
    assert calls[-1] == ("tenant_custom_operation", [[37]])
    assert events(receipt)[-2]["result"] is False  # RPC success is not accounting success.


def test_unwritable_receipt_prevents_rpc(tmp_path):
    with pytest.raises(FileNotFoundError):
        run_batch([step("create", "create", [{}])], tmp_path / "missing" / "receipt",
                  lambda: pytest.fail("must not connect"), odoo_cli._validate_call)


def test_documented_json_plan_runs_with_real_reference_semantics(tmp_path):
    reference = Path(__file__).resolve().parents[1] / "skills/odoo-accounting/references/rpc-execution.md"
    example = reference.read_text().split('```json\n', 1)[1].split('```', 1)[0]
    steps = validate_plan(json.loads(example), odoo_cli._validate_call)
    calls = []
    def execute(model, method, args, kwargs):
        calls.append((model, method, args))
        if method == "create": return 128
        assert args == [[128], ["name"]]
        return [{"id": 128, "name": "Example customer"}]
    assert run_batch(steps, tmp_path / "receipt", lambda: SimpleNamespace(execute_kw=execute),
                     odoo_cli._validate_call, lambda _: None)
    assert len(calls) == 2


def test_resolved_write_shape_is_checked_before_rpc(tmp_path):
    calls = []
    def execute(*args): calls.append(args); return 23
    steps = validate_plan({"steps": [step("create", "create", [{}]),
        step("write", "write", [{"$ref": "create"}, {"name": "Test"}])]}, odoo_cli._validate_call)
    receipt = tmp_path / "receipt"
    assert not run_batch(steps, receipt, lambda: SimpleNamespace(execute_kw=execute),
                         odoo_cli._validate_call, lambda _: None)
    assert len(calls) == 1
    assert events(receipt)[-1]["outcome"] == "not_called"


def test_client_initialization_error_does_not_echo_credentials(tmp_path):
    def factory(): raise ValueError("private-credential")
    receipt = tmp_path / "receipt"
    assert not run_batch([step("read", "read", [[1]])], receipt, factory,
                         odoo_cli._validate_call, lambda _: None)
    assert "private-credential" not in receipt.read_text()


def test_receipt_failure_after_rpc_stops_before_dependent_call(tmp_path, monkeypatch):
    from eisledger import odoo_batch
    fsync = odoo_batch.os.fsync
    calls = []; writes = []
    def fail_third_sync(fd):
        if stat.S_ISREG(os.fstat(fd).st_mode): writes.append(fd)
        if len(writes) == 3: raise OSError("simulated durable-write failure")
        fsync(fd)
    def execute(*args): calls.append(args); return 17
    monkeypatch.setattr(odoo_batch.os, "fsync", fail_third_sync)
    with pytest.raises(OSError):
        run_batch([step("create", "create", [{}]), step("later", "custom_method")], tmp_path / "receipt",
                  lambda: SimpleNamespace(execute_kw=execute), odoo_cli._validate_call, lambda _: None)
    assert len(calls) == 1


def test_receipt_directory_is_durable_before_client_initialization(tmp_path, monkeypatch):
    from eisledger import odoo_batch
    synced = []
    fsync = odoo_batch.os.fsync
    def observe(fd): synced.append(os.fstat(fd).st_mode); fsync(fd)
    def factory():
        assert any(stat.S_ISDIR(mode) for mode in synced)
        assert any(stat.S_ISREG(mode) for mode in synced)
        return SimpleNamespace(execute_kw=lambda *_: [])
    monkeypatch.setattr(odoo_batch.os, "fsync", observe)
    assert run_batch([step("read", "read", [[1]])], tmp_path / "receipt", factory,
                     odoo_cli._validate_call, lambda _: None)
