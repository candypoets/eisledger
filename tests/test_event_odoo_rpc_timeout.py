import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from eisledger import odoo


@pytest.mark.parametrize('timeout,expected', [(None, 60), ('45', 45)])
def test_event_bridge_uses_explicit_bounded_timeout(monkeypatch, capsys, timeout, expected):
    path = Path(__file__).resolve().parents[1] / 'packages/tenant-workflows/accounting/branching/odoo_rpc.py'
    spec = importlib.util.spec_from_file_location('event_rpc_timeout', path)
    bridge = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bridge)
    credentials = SimpleNamespace(password='private', username='private-user', url='http://private.invalid')
    monkeypatch.setattr(odoo.OdooCredentials, 'from_file', lambda *a, **kw: credentials)
    calls = []
    class Client:
        def __init__(self, value, timeout):
            assert value is credentials
            assert timeout == expected
        def execute_kw(self, *args):
            calls.append(args)
            return 17
    monkeypatch.setattr(odoo, 'OdooClient', Client)
    monkeypatch.setattr(sys, 'argv', ['bridge', '--secret', 'unused', '--tenant', 't1', '--database', 'acct_t1'] + (['--timeout', timeout] if timeout else []))
    from io import StringIO
    monkeypatch.setattr(sys, 'stdin', StringIO('{"model":"res.partner","method":"create","args":[{"name":"Synthetic"}]}'))
    bridge.main()
    assert len(calls) == 1
    assert '"ok": true' in capsys.readouterr().out


@pytest.mark.parametrize('value', ['nan', 'inf', '0', '-1', '301'])
def test_bridge_rejects_unbounded_timeouts(monkeypatch, value):
    path = Path(__file__).resolve().parents[1] / 'packages/tenant-workflows/accounting/branching/odoo_rpc.py'
    spec = importlib.util.spec_from_file_location('event_rpc_invalid_timeout', path)
    bridge = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bridge)
    monkeypatch.setattr(sys, 'argv', ['bridge', '--secret', 'unused', '--tenant', 't1', '--database', 'acct_t1', '--timeout', value])
    with pytest.raises(SystemExit):
        bridge.main()
