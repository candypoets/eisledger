"""Typed command regressions; no real Odoo, credentials or paid agent."""
import json
import sys
from types import SimpleNamespace

import pytest

from eisledger import odoo_cli
from eisledger.odoo_batch import run_batch
from eisledger.odoo_evidence import MAX_JSON_BYTES, application_step


def invoke(monkeypatch, values, receipt, *operation, evidence=(7, 8), model="res.company"):
    monkeypatch.setattr(sys, "argv", ["eisledger-odoo", "evidence-apply", "--evidence",
        *map(str, evidence), "--model", model, *operation, "--values-file", str(values),
        "--receipt", str(receipt)])
    odoo_cli.main()


def test_consumer_contract_command_is_read_only_and_does_not_guess_compatibility(monkeypatch, capsys):
    calls = []
    result = {'model': 'res.company', 'contract_available': False, 'contract': {}, 'application_validated': False}
    def execute(*args): calls.append(args); return result
    monkeypatch.setattr(odoo_cli, '_client', lambda: SimpleNamespace(execute_kw=execute))
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', 'evidence-contract', 'res.company'])
    odoo_cli.main()
    assert calls == [('eisledger.authority.document', 'describe_application', ['res.company'], {})]
    assert json.loads(capsys.readouterr().out) == result


@pytest.mark.parametrize("create", [False, True])
def test_typed_application_builds_exact_atomic_rpc_and_private_receipt(tmp_path, monkeypatch, capsys, create):
    path = tmp_path / "values.json"; receipt = tmp_path / "receipt.jsonl"
    values = {"name": "Quoted 'document' \"title\"", "authority_document_id": 7}
    path.write_text(json.dumps(values)); original = path.read_bytes()
    calls = []
    result = {"model": "res.company", "ids": [23], "evidence_ids": [7, 8],
              "operation": "create" if create else "write"}
    def execute(*args):
        assert json.loads(receipt.read_text().splitlines()[-1])["status"] == "running"
        calls.append(args)
        return result
    monkeypatch.setattr(odoo_cli, "_client", lambda: SimpleNamespace(execute_kw=execute))
    invoke(monkeypatch, path, receipt, *( ["--create"] if create else ["--write", "23"] ))
    args = [[7, 8], "res.company", values] + ([] if create else [[23]])
    assert calls == [("eisledger.authority.document", "record_and_apply", args, {})]
    events = [json.loads(line) for line in receipt.read_text().splitlines()]
    assert events[0]["atomic"] is True and events[0]["automatic_retry"] is False
    assert events[-2]["result"] == result and events[-1]["status"] == "completed"
    assert receipt.stat().st_mode & 0o777 == 0o600
    assert [json.loads(line) for line in capsys.readouterr().out.splitlines()] == events
    assert path.read_bytes() == original


@pytest.mark.parametrize("raw", ['[]', '{"PRIVATE":', '{"amount":NaN}',
    '{"amount":1e400}', '{"name":"first","name":"PRIVATE"}', '{"nested":{"x":1,"x":2}}'])
def test_bad_values_never_connect_or_echo_contents(tmp_path, monkeypatch, capsys, raw):
    path = tmp_path / "values.json"; path.write_text(raw)
    receipt = tmp_path / "receipt"
    monkeypatch.setattr(odoo_cli, "_client", lambda: pytest.fail("must not connect"))
    with pytest.raises(SystemExit) as error:
        invoke(monkeypatch, path, receipt, "--write", "1")
    assert error.value.code == 2 and not receipt.exists()
    assert "PRIVATE" not in capsys.readouterr().err


@pytest.mark.parametrize("kind", ["missing", "oversized", "non_utf8"])
def test_unreadable_or_unbounded_values_refused_before_connection(tmp_path, monkeypatch, kind):
    path = tmp_path / "values.json"; receipt = tmp_path / "receipt"
    if kind == "oversized": path.write_bytes(b" " * (MAX_JSON_BYTES + 1))
    if kind == "non_utf8": path.write_bytes(b"\xff")
    monkeypatch.setattr(odoo_cli, "_client", lambda: pytest.fail("must not connect"))
    with pytest.raises(SystemExit): invoke(monkeypatch, path, receipt, "--create")
    assert not receipt.exists()


@pytest.mark.parametrize("operation,evidence,model", [
    ([], [7], "res.company"), (["--create", "--write", "1"], [7], "res.company"),
    (["--write", "0"], [7], "res.company"), (["--write", "-1"], [7], "res.company"),
    (["--create"], [0], "res.company"), (["--create"], [7, 7], "res.company"),
    (["--write", "1", "1"], [7], "res.company"), (["--create"], [7], "../../private"),
])
def test_ids_model_and_explicit_operation_validated_before_credentials(tmp_path, monkeypatch, operation, evidence, model):
    path = tmp_path / "values.json"; path.write_text('{}'); receipt = tmp_path / "receipt"
    monkeypatch.setattr(odoo_cli, "_client", lambda: pytest.fail("must not connect"))
    with pytest.raises(SystemExit):
        invoke(monkeypatch, path, receipt, *operation, evidence=evidence, model=model)
    assert not receipt.exists()


def test_rejected_server_application_is_not_followed_by_record_or_write_fallback(tmp_path, monkeypatch, capsys):
    calls = []
    def execute(*args):
        calls.append(args)
        raise RuntimeError("Refused source binding: private-password https://private:private-password@example.invalid")
    monkeypatch.setattr(odoo_cli, "_client", lambda: SimpleNamespace(execute_kw=execute,
        credentials=SimpleNamespace(password="private-password")))
    path = tmp_path / "values.json"; path.write_text('{}'); receipt = tmp_path / "receipt"
    with pytest.raises(SystemExit) as error:
        invoke(monkeypatch, path, receipt, "--create")
    assert error.value.code == 1 and len(calls) == 1
    assert calls[0][1] == "record_and_apply"
    assert "private-password" not in receipt.read_text() + capsys.readouterr().out
    assert json.loads(receipt.read_text().splitlines()[-1])["outcome"] == "unknown_read_back_before_retry"


@pytest.mark.parametrize("symlink", [False, True])
def test_used_receipt_is_not_a_retry_even_if_previous_outcome_is_unknown(tmp_path, monkeypatch, symlink):
    values = tmp_path / "values.json"; values.write_text('{}')
    retained = tmp_path / "retained"; retained.write_text('unknown previous outcome')
    receipt = tmp_path / "receipt"
    if symlink: receipt.symlink_to(retained)
    else: receipt.write_text(retained.read_text())
    monkeypatch.setattr(odoo_cli, "_client", lambda: pytest.fail("must not retry"))
    with pytest.raises(SystemExit): invoke(monkeypatch, values, receipt, "--create")
    assert receipt.read_text() == retained.read_text()


def test_lost_response_is_called_once_and_requires_read_back(tmp_path, monkeypatch):
    calls = []
    def execute(*args): calls.append(args); raise TimeoutError("response lost")
    monkeypatch.setattr(odoo_cli, "_client", lambda: SimpleNamespace(execute_kw=execute))
    values = tmp_path / "values.json"; values.write_text('{}'); receipt = tmp_path / "receipt"
    with pytest.raises(SystemExit): invoke(monkeypatch, values, receipt, "--create")
    with pytest.raises(SystemExit): invoke(monkeypatch, values, receipt, "--create")
    assert len(calls) == 1


def test_typed_values_support_exact_source_copy_without_inventing_bindings(tmp_path, monkeypatch):
    snapshot = {'texts': {'s1-embedded': {'lines': ['Identifier TST001']}}}
    monkeypatch.setattr(odoo_cli, '_source_catalog', lambda: snapshot)
    values = tmp_path / 'values.json'
    values.write_text(json.dumps({'lu_seculine_id': {'$source':'s1-embedded:L1:T2'},
                                 'lu_ccss_registration_document_id': 7}))
    calls = []
    monkeypatch.setattr(odoo_cli, '_client', lambda: SimpleNamespace(execute_kw=lambda *a:calls.append(a)))
    invoke(monkeypatch, values, tmp_path/'receipt', '--write', '1')
    assert calls[0][2][2] == {'lu_seculine_id':'TST001','lu_ccss_registration_document_id':7}


def test_unresolved_batch_references_refused_without_rpc(tmp_path, monkeypatch):
    values = tmp_path/'values.json'; values.write_text('{"source":{"$ref":"earlier"}}')
    monkeypatch.setattr(odoo_cli, '_client', lambda: pytest.fail('must not connect'))
    with pytest.raises(SystemExit): invoke(monkeypatch, values, tmp_path/'receipt', '--create')


def test_invalid_source_reference_fails_before_receipt_or_rpc(tmp_path, monkeypatch):
    values = tmp_path/'values.json'; values.write_text('{"identifier":{"$source":"unknown:L1:T1"}}')
    receipt = tmp_path/'receipt'
    monkeypatch.setattr(odoo_cli, '_source_catalog', lambda: {'texts':{}})
    monkeypatch.setattr(odoo_cli, '_client', lambda: pytest.fail('must not connect'))
    with pytest.raises(SystemExit): invoke(monkeypatch, values, receipt, '--create')
    assert not receipt.exists()


@pytest.mark.parametrize('command', ['call','search-read','search_read'])
def test_ordinary_calls_accept_json_files_without_shell_quoting(tmp_path, monkeypatch, command):
    args = tmp_path/'args.json'; args.write_text('[[["name","=","A \\\"quoted\\\" name"]]]')
    kwargs = tmp_path/'kwargs.json'; kwargs.write_text('{"fields":["name"],"limit":2}')
    calls = []
    monkeypatch.setattr(odoo_cli, '_client', lambda: SimpleNamespace(execute_kw=lambda *a:calls.append(a)))
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo',command,'res.partner',
        *(['search_read'] if command=='call' else []),'--args-file',str(args),'--kwargs-file',str(kwargs)])
    odoo_cli.main()
    assert calls == [('res.partner','search_read',json.loads(args.read_text()),json.loads(kwargs.read_text()))]


@pytest.mark.parametrize('option,raw', [('--args-file','{}'),('--kwargs-file','[]'),
                                      ('--args-file','[{"PRIVATE":NaN}]')])
def test_call_file_shape_validated_before_credentials(tmp_path, monkeypatch, capsys, option, raw):
    values = tmp_path/'input.json'; values.write_text(raw)
    monkeypatch.setattr(odoo_cli, '_client', lambda: pytest.fail('must not connect'))
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo','call','res.company','read',option,str(values)])
    with pytest.raises(SystemExit): odoo_cli.main()
    assert 'PRIVATE' not in capsys.readouterr().err


def test_call_file_and_inline_input_cannot_silently_override_each_other(tmp_path, monkeypatch):
    values = tmp_path/'input.json'; values.write_text('[]')
    monkeypatch.setattr(odoo_cli, '_client', lambda: pytest.fail('must not connect'))
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo','call','res.company','read',
        '--args-file',str(values),'--args-json','[[1]]'])
    with pytest.raises(SystemExit): odoo_cli.main()


def test_atomic_metadata_cannot_describe_multiple_rpc_transactions(tmp_path):
    step = application_step([1], 'res.company', {}, [1])
    with pytest.raises(ValueError):
        run_batch([step, step], tmp_path/'receipt', lambda: pytest.fail('must not connect'),
                  odoo_cli._validate_call, atomic_operation=True)
