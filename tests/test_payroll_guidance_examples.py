"""Validate documentation inputs against source contracts, without live Odoo."""
import ast
from datetime import datetime
import json
from pathlib import Path
import re
import shlex
import sys
from types import SimpleNamespace

from eisledger import odoo_cli


ROOT = Path(__file__).resolve().parents[1]
ADDONS = ROOT / 'odoo_addons'
GUIDE = ADDONS / 'eisledger_lu_payroll/knowledge/luxembourg-payroll.md'


def constant(nodes, name):
    return ast.literal_eval(next(n.value for n in nodes if isinstance(n, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == name for t in n.targets)))


def test_ingestion_example_matches_actual_consumer_and_dispatches_unchanged(tmp_path, monkeypatch, capsys):
    args = json.loads(re.search(r'```json\s*(.*?)\s*```', GUIDE.read_text(), re.S)[1])
    payload, = args
    tree = ast.parse((ADDONS / 'eisledger_authority_evidence/models/authority_document.py').read_text())
    classes = {n.name: n for n in tree.body if isinstance(n, ast.ClassDef)}
    document = next(n for n in classes.values() if any(isinstance(a, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == '_INGEST_REQUIRED_FIELDS' for t in a.targets)
        for a in n.body))
    assert constant(document.body, '_INGEST_REQUIRED_FIELDS') <= payload.keys()
    assert payload.keys() <= constant(document.body, '_INGEST_FIELDS') | {'facts', 'employee_ids'}
    assert bool(payload.get('parser_name')) == bool(payload.get('parser_version'))
    assert datetime.fromisoformat(payload['received_at']).tzinfo is not None
    assert re.fullmatch('[a-f0-9]{64}', payload['source_sha256'])
    assert payload['archive_path'].startswith('archive/')
    company = ast.parse((ADDONS / 'eisledger_lu_payroll/models/res_company.py').read_text())
    contract, = [row for row in constant(company.body, 'PAYROLL_EVIDENCE')
                if payload['document_type'] in row[2]]
    assert payload['authority'] in contract[1]
    assert {f['fact_key'] for f in payload['facts']} == dict(contract[3]).keys()
    for fact in payload['facts']:
        assert fact.keys() <= constant(classes['AuthorityFact'].body, '_INGEST_FIELDS')
    path = tmp_path / 'authority-ingest-args.json'
    path.write_text(json.dumps(args))
    calls = []
    monkeypatch.setattr(odoo_cli, '_client', lambda: SimpleNamespace(
        execute_kw=lambda *a: calls.append(a) or 17))
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', 'call', 'eisledger.authority.document',
        'ingest_document', '--args-file', str(path)])
    odoo_cli.main()
    assert calls == [('eisledger.authority.document', 'ingest_document', args, {})]
    assert json.loads(capsys.readouterr().out) == 17


def test_documented_tax_card_transition_uses_card_id_then_checks_state(monkeypatch, capsys):
    commands = [line.strip() for line in GUIDE.read_text().splitlines()
                if line.strip().startswith('eisledger-odoo call eisledger.lu.tax.card ')]
    calls = []
    state = {'id': 17, 'state': 'draft'}
    def execute(model, method, args, kwargs):
        assert model == 'eisledger.lu.tax.card' and args[0] == [17] and kwargs == {}
        calls.append(method)
        if method == 'action_record':
            state['state'] = 'recorded'
            return True
        assert method == 'read' and 'state' in args[1]
        return [dict(state)]
    monkeypatch.setattr(odoo_cli, '_client', lambda: SimpleNamespace(execute_kw=execute))
    for command in commands:
        monkeypatch.setattr(sys, 'argv', shlex.split(command))
        odoo_cli.main()
    assert calls == ['action_record', 'read']
    assert json.loads(capsys.readouterr().out.splitlines()[-1])[0]['state'] == 'recorded'
