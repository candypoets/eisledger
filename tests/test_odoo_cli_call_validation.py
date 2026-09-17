"""Offline CLI boundary checks: no credentials or live Odoo needed."""
import json
import sys
from types import SimpleNamespace

import pytest

from eisledger import odoo_cli


@pytest.mark.parametrize("args,kwargs", [
    ([[17, {"name": "private-value"}]], {}),
    ([17, {"name": "private-value"}], {}),
    ([[True], {}], {}),
    ([[17], ["private-value"]], {}),
    ([[17]], {}),
    ([[17]], {"context": {}}),
])
def test_bad_write_is_rejected_before_credentials_or_network(monkeypatch, capsys, args, kwargs):
    monkeypatch.setattr(odoo_cli, "_client", lambda: pytest.fail("must not connect"))
    monkeypatch.setattr(sys, "argv", ["eisledger-odoo", "call", "account.move.line", "write",
        "--args-json", json.dumps(args), "--kwargs-json", json.dumps(kwargs)])
    with pytest.raises(SystemExit) as exc:
        odoo_cli.main()
    assert exc.value.code == 2
    error = capsys.readouterr().err
    assert "separate IDs and values" in error
    assert "private-value" not in error


@pytest.mark.parametrize("method,args,kwargs", [
    ("write", [[17], {"name": "Example"}], {}),
    ("write", [[], {}], {"context": {}}),
    ("write", [[17, 18], {}], {}),
    ("write", [[17]], {"vals": {"name": "Example"}}),
    ("write", [[17]], {"values": {"name": "Example"}, "context": {}}),
    ("write", [], {"ids": [17], "values": {}}),
    ("read", [[17], ["name"]], {}),
    ("create", [[{"name": "A"}, {"name": "B"}]], {}),
    ("custom_operation", [[17, {"custom": True}]], {"option": True}),
])
def test_valid_and_custom_calls_are_forwarded_unchanged(monkeypatch, capsys, method, args, kwargs):
    calls = []
    def execute(*parameters):
        calls.append(parameters)
        return True
    monkeypatch.setattr(odoo_cli, "_client", lambda: SimpleNamespace(execute_kw=execute))
    monkeypatch.setattr(sys, "argv", ["eisledger-odoo", "call", "example.model", method,
        "--args-json", json.dumps(args), "--kwargs-json", json.dumps(kwargs)])
    odoo_cli.main()
    assert calls == [("example.model", method, args, kwargs)]
    assert json.loads(capsys.readouterr().out) is True


@pytest.mark.parametrize("option", ["--args-json", "--kwargs-json"])
def test_invalid_json_does_not_echo_payload(monkeypatch, capsys, option):
    monkeypatch.setattr(odoo_cli, "_client", lambda: pytest.fail("must not connect"))
    monkeypatch.setattr(sys, "argv", ["eisledger-odoo", "call", "example.model", "write",
        option, 'private-value{'])
    with pytest.raises(SystemExit) as exc:
        odoo_cli.main()
    assert exc.value.code == 2
    assert "private-value" not in capsys.readouterr().err
