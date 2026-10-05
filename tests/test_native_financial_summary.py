"""Execute the native Odoo entry point against isolated ORM fixtures."""
import ast
from copy import deepcopy
from datetime import date, datetime, timezone
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

from native_financial_summary import build_financial_summary
from test_vault_summary import ledger_fixture, slip, STAMP, KEY
from eisledger.vault_summary import project_financial_summary

ROOT = Path(__file__).resolve().parents[1]
PROVIDER = 'eisledger.accounting.financial.summary'


class NativeError(Exception):
    pass


def native_generate():
    tree = ast.parse((ROOT / 'odoo_addons/l10n_lu_ecdf_base/models/financial_summary.py').read_text())
    wire = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == '_wire_dates')
    klass = next(n for n in tree.body if isinstance(n, ast.ClassDef))
    method = next(n for n in klass.body if isinstance(n, ast.FunctionDef) and n.name == 'generate')
    method.decorator_list = []
    namespace = {'date': date, 'datetime': datetime, 'timezone': timezone, 'UserError': NativeError,
                 'PROVIDER': PROVIDER, 'build_financial_summary': build_financial_summary}
    exec(compile(ast.Module(body=[wire, method], type_ignores=[]), '<native-financial-summary>', 'exec'), namespace)
    return namespace['generate']


class Model:
    def __init__(self, rows, calls, name):
        self.rows, self.calls, self.name = rows, calls, name
        self._fields = {key: None for row in rows for key in (row if isinstance(row, dict) else row._fields)}

    def with_context(self, **kwargs):
        self.calls.append((self.name, 'context', kwargs))
        return self

    def search(self, domain, limit):
        self.calls.append((self.name, 'search', domain))
        return self.rows[:limit]

    def search_read(self, domain, fields, limit, order):
        self.calls.append((self.name, 'search_read', domain, fields, limit))
        def matches(row):
            for key, op, expected in domain:
                assert op == '='
                actual = row[key]
                if isinstance(actual, (list, tuple)):
                    actual = actual[0]
                if actual != expected:
                    return False
            return True
        return [{key: value for key, value in row.items() if key in fields or key == 'id'}
                for row in self.rows if matches(row)][:limit]


class Record:
    def __init__(self, values):
        self.values = values
        self._fields = {key: None for key in values}
        self.id = values['id']

    def read(self, fields):
        return [{key: value for key, value in self.values.items() if key in fields or key == 'id'}]


def environment(payroll=None):
    data = ledger_fixture()
    calls = []
    company = Record(data['companies'][0])
    company.currency_id = Record(data['currencies'][0])
    # Native search_read returns dates before the XML-RPC boundary.
    for row in data['entries']:
        row['date'] = date.fromisoformat(row['date'])
        row['parent_state'] = 'posted'
    draft = deepcopy(data['entries'][0])
    draft.update(id=999, parent_state='draft', balance=888888)
    data['entries'].append(draft)
    for row in data['bank_journals']:
        row['type'] = 'bank'
    rows = {'account.account': data['accounts'], 'account.move.line': data['entries'],
            'account.journal': data['bank_journals'], 'lu.annual.accounts': data['financial_periods']}
    if payroll is not None:
        rows['hr.payslip'] = payroll
    env = {name: Model(records, calls, name) for name, records in rows.items()}
    env['res.company'] = Model([company], calls, 'res.company')
    return SimpleNamespace(env=env), calls


def test_native_rpc_owns_signed_posted_totals_and_payroll_without_raw_output():
    instance, calls = environment([slip(amount='100'), slip(amount='25', credit_note=True)])
    response = native_generate()(instance, document_years=[2024])
    assert response['provider'] == PROVIDER
    assert response['company_id'] == 1
    metrics = next(p['metrics'] for p in response['periods'] if p['key'] == KEY)
    assert metrics['revenue']['value'] == '900.00'
    assert metrics['expenses']['value'] == '230.00'
    assert metrics['payroll_cost']['value'] == '75.00'
    assert metrics['result_before_tax']['value'] is None
    assert 'odoo_income_tax_classification_unavailable' in metrics['result_before_tax']['reasons']
    for model, method, domain, *rest in calls:
        if method == 'search_read':
            assert ('company_id', '=', 1) in domain
            if model == 'account.move.line':
                assert ('parent_state', '=', 'posted') in domain
    assert not {'entries', 'payslips', 'lu_snapshot', 'lu_statutory_result', 'accounts'} & set(response)
    assert 'lu_statutory_result' not in json.dumps(response)


@pytest.mark.parametrize('years', [[True], [1899], [2201], [2024] * 101, '2024'])
def test_native_year_scope_is_validated_before_any_read(years):
    instance, calls = environment()
    with pytest.raises(NativeError, match='Document years'):
        native_generate()(instance, document_years=years)
    assert not calls


def test_native_ambiguous_company_is_unavailable_without_accounting_reads():
    instance, calls = environment()
    instance.env['res.company'].rows *= 2
    result = native_generate()(instance)
    assert result['reasons'] == ['company_scope_missing_or_ambiguous']
    assert not any(call[1] == 'search_read' for call in calls)


def test_native_bound_refuses_truncated_account_totals():
    instance, _ = environment()
    instance.env['account.account'].rows = instance.env['account.account'].rows[:1] * 10001
    with pytest.raises(NativeError, match='account.account bound'):
        native_generate()(instance)


def test_application_keeps_native_values_exact_and_has_no_local_calculator():
    instance, _ = environment()
    native = native_generate()(instance)
    native['periods'][0]['metrics']['revenue']['value'] = '123.456789'
    published = project_financial_summary(native, STAMP)
    assert published == native
    assert published is not native
    published['periods'].clear()
    assert native['periods']
    import eisledger.vault_summary as application
    assert not hasattr(application, 'build_financial_summary')
    assert not hasattr(application, '_ledger_metrics')
    assert not hasattr(application, '_payroll_metrics')


def test_missing_native_capability_never_becomes_zero():
    result = project_financial_summary(None, STAMP)
    assert result['status'] == 'unavailable'
    assert result['periods'] == []
    assert result['reasons'] == ['odoo_financial_summary_unavailable']
    with pytest.raises(ValueError, match='native Odoo'):
        project_financial_summary({'schema_version': 1}, STAMP)


def test_cli_summary_one_native_call_filter_save_and_exact_field(tmp_path, monkeypatch, capsys):
    from eisledger import odoo_cli
    instance, _ = environment()
    response = native_generate()(instance)
    calls = []
    def execute(*args):
        calls.append(args)
        return deepcopy(response)
    monkeypatch.setattr(odoo_cli, '_recorded_client', lambda **kwargs: SimpleNamespace(execute_kw=execute))
    monkeypatch.setenv('EISLEDGER_WORKSPACE', str(tmp_path))
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', 'summary', '--year', '2024',
                                    '--save', 'internal/overview.json', '--field', '/periods/0/metrics/revenue'])
    odoo_cli.main()
    printed = json.loads(capsys.readouterr().out)
    assert printed['/periods/0/metrics/revenue']['value'] == '900.00'
    assert len(calls) == 1
    assert calls[0] == (PROVIDER, 'generate', [], {})
    retained = json.loads((tmp_path / 'internal/overview.json').read_text())
    assert retained == response
    assert printed['saved']['sha256']
    assert (tmp_path / 'internal/overview.json').stat().st_mode & 0o777 == 0o600


@pytest.mark.parametrize('available', [True, False])
def test_live_projection_calls_only_native_overview_with_bound_tenant(available):
    from eisledger.vault import OdooLedgerProjectionSource
    calls = []
    sentinel = {'native': 'opaque response'}
    def execute(*args):
        calls.append(args)
        return int(available) if args[1] == 'search_count' else sentinel
    tenant = {'id': 'opaque-tenant', 'odoo_database': 'isolated-db'}
    source = OdooLedgerProjectionSource(None)
    def bound_client(actual_tenant):
        assert actual_tenant == tenant
        return SimpleNamespace(execute_kw=execute)
    source._client = bound_client
    result = source.read_summary(tenant, [2024, 2023, 2024])
    assert result is sentinel if available else result is None
    assert calls[0] == ('ir.model', 'search_count', [[['model', '=', PROVIDER]]])
    if available:
        assert calls[1] == (PROVIDER, 'generate', [], {'document_years': [2023, 2024]})
    assert len(calls) == (2 if available else 1)


def test_native_calculation_failure_preserves_last_client_publication(tmp_path):
    from test_vault import configured_service, verified_tenant
    service = configured_service(tmp_path)
    tenant = verified_tenant(service, 'native-summary@example.com')
    instance, _ = environment()
    class Source:
        fail = False
        def read(self, tenant):
            return ledger_fixture()
        def read_summary(self, tenant, document_years):
            if self.fail:
                raise RuntimeError('Native calculation failed')
            return native_generate()(instance, document_years=document_years)
    source = Source()
    service.vault.projections.source = source
    subject = service.vault._subject(tenant['id'])
    service.vault.projections.publish(tenant, subject)
    root = service.settings.resolved_vault_public_root / 'subjects' / subject['id'] / 'current'
    before = (root / 'manifest.json').read_bytes()
    manifest = json.loads(before)
    summary_path = root / manifest['views']['summary']['path']
    summary_before = summary_path.read_bytes()
    source.fail = True
    with pytest.raises(RuntimeError, match='Native calculation failed'):
        service.vault.projections.publish(tenant, subject)
    assert (root / 'manifest.json').read_bytes() == before
    assert summary_path.read_bytes() == summary_before
