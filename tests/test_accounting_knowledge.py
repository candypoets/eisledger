"""Exercise the actual discovery method against a read-only fake Odoo registry."""
import ast
import hashlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from eisledger import odoo_cli

ROOT = Path(__file__).resolve().parents[1]
ADDONS = ROOT / 'odoo_addons'


def load_knowledge(paths):
    path = ADDONS / 'l10n_lu_ecdf_base/models/accounting_knowledge.py'
    tree = ast.parse(path.read_text())
    tree.body = [node for node in tree.body if not (
        isinstance(node, ast.ImportFrom) and node.module.startswith('odoo')
    )]
    ns = {
        'api': SimpleNamespace(model=lambda fn: fn),
        'models': SimpleNamespace(AbstractModel=object),
        'UserError': ValueError,
        'get_module_path': lambda name, **kw: str(paths[name]) if name in paths else False,
    }
    exec(compile(tree, str(path), 'exec'), ns)
    return ns


class ReadOnlyModel:
    def __init__(self, fields=(), methods=()):
        self._fields = {name: object() for name in fields}
        for method in methods:
            setattr(self, method, self.forbidden_mutation)

    @staticmethod
    def forbidden_mutation(*args, **kwargs):
        raise AssertionError('Discovery must never execute a workflow operation')

    def fields_get(self, fields, attributes):
        assert fields  # Empty fields_get would dump the entire model.
        return {name: {'type': 'char', 'help': 'Live registry documentation'} for name in fields}


class Registry(dict):
    company = SimpleNamespace(id=42)


def instance(module_names, registry=None, paths=None, pending=False):
    paths = paths or {name: ADDONS / name for name in module_names}
    ns = load_knowledge(paths)
    obj = ns['AccountingKnowledge']()
    env = Registry(registry or {})

    def search_read(domain, fields, order):
        assert domain == [('state', 'in', ['installed', 'to upgrade', 'to remove'])]
        return [dict(name=name, state='installed', latest_version='17.0.1.0.0',
                     installed_version='17.0.2.0.0' if pending else '17.0.1.0.0')
                for name in module_names]
    env['ir.module.module'] = SimpleNamespace(search_read=search_read)
    obj.env = env
    return obj


def test_catalog_is_installed_only_and_progressive():
    obj = instance(['l10n_lu_ecdf_base'])
    result = obj.describe()
    assert result['company_id'] == 42
    ids = {item['id'] for item in result['topics']}
    assert 'bookkeeping' in ids and 'vat-regime' in ids
    assert 'payroll' not in ids
    assert all('documents' not in item for item in result['topics'])
    with pytest.raises(ValueError, match='Unknown or unavailable'):
        obj.describe('payroll')


def test_topic_reports_actual_capabilities_and_version_mismatch_without_mutations():
    obj = instance(['eisledger_lu_payroll'], {
        'eisledger.lu.payroll.case': ReadOnlyModel(
            ['request_key', 'date_from', 'date_to'], ['inspect', 'prepare_maximally']),
    }, pending=True)
    topic = obj.describe('payroll')['topics'][0]
    assert topic['upgrade_pending'] is True
    assert topic['database_version'] == '17.0.1.0.0'
    assert topic['code_version'] == '17.0.2.0.0'
    assert topic['models']['hr.payslip'] == {'available': False}
    case = topic['models']['eisledger.lu.payroll.case']
    assert case['methods']['inspect'] is True
    assert case['methods']['ensure_period_cases'] is False
    assert case['missing_fields'] == ['preparation_state']
    assert case['fields']['date_from']['help'] == 'Live registry documentation'
    doc = topic['documents'][0]
    assert doc['text'] == (ADDONS / doc['resource']).read_text()
    assert doc['sha256'] == hashlib.sha256(doc['text'].encode()).hexdigest()


def test_all_shipped_topics_are_retrievable_and_hashed():
    names = [path.parent.parent.name for path in ADDONS.glob('*/knowledge/index.json')]
    obj = instance(names)
    for brief in obj.describe()['topics']:
        topic = obj.describe(brief['id'])['topics'][0]
        assert topic['documents']
        for doc in topic['documents']:
            assert hashlib.sha256((ADDONS / doc['resource']).read_bytes()).hexdigest() == doc['sha256']


@pytest.mark.parametrize('resource', ['../secret.txt', 'knowledge/missing.md', 'knowledge/escape.md'])
def test_resource_resolution_rejects_missing_or_escaping_files(tmp_path, resource):
    module = tmp_path / 'test_module'
    (module / 'knowledge').mkdir(parents=True)
    (tmp_path / 'secret.txt').write_text('private')
    (module / 'knowledge/escape.md').symlink_to(tmp_path / 'secret.txt')
    ns = load_knowledge({})
    with pytest.raises(ValueError, match='inside its module'):
        ns['read_resource'](module, resource)


def test_missing_document_is_not_silently_omitted(tmp_path):
    (tmp_path / 'knowledge').mkdir()
    (tmp_path / 'knowledge/index.json').write_text(json.dumps({
        'schema_version': 1, 'topics': [dict(id='broken', title='Broken', scope='Test',
                                           documents=['knowledge/absent.md'])],
    }))
    obj = instance(['custom'], paths={'custom': tmp_path})
    with pytest.raises(ValueError, match='Unavailable knowledge document'):
        obj.describe('broken')


@pytest.mark.parametrize('topic', [None, 'vat-regime'])
def test_cli_routes_knowledge_through_tenant_client(monkeypatch, capsys, topic):
    calls = []
    def execute_kw(*args):
        calls.append(args)
        return {'schema_version': 1, 'topics': []}
    monkeypatch.setattr(odoo_cli, '_client', lambda: SimpleNamespace(execute_kw=execute_kw))
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', 'knowledge'] + ([topic] if topic else []))
    odoo_cli.main()
    assert calls == [('eisledger.accounting.knowledge', 'describe', [topic] if topic else [], {})]
    assert json.loads(capsys.readouterr().out)['schema_version'] == 1
