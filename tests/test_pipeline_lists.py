import ast
from pathlib import Path

from eisledger.pipeline.lists import TIME_CODES

ENGINE = Path(__file__).resolve().parents[1] / 'odoo_addons/eisledger_lu_payroll/models/lu_engine.py'


def test_time_codes_match_payroll_engine():
    tree = ast.parse(ENGINE.read_text())
    for node in tree.body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], 'id', '') == 'LU_TIME_COMPONENT_CODES':
            engine = {element.value for element in node.value.args[0].elts}
            break
    else:
        raise AssertionError('LU_TIME_COMPONENT_CODES not found')
    assert TIME_CODES == engine


class _Client:
    def __init__(self, regime):
        self.regime, self.calls = regime, []

    def execute_kw(self, model, method, args, kwargs=None):
        self.calls.append((model, method, args))
        if method == 'search_read':
            return [{'id': 1, 'l10n_lu_vat_filing_regime': self.regime}]
        return True


def _company(tmp_path, value):
    import json
    (tmp_path / 'results').mkdir()
    (tmp_path / 'results' / 'company.json').write_text(json.dumps(
        {'facts': {'vat_regime': {'value': value, 'evidence': {'file': 'a.pdf', 'page': 1}}}}))


def test_company_regime_written_only_when_unknown(tmp_path):
    from eisledger.pipeline.company_facts import apply
    _company(tmp_path, 'quarterly')
    client = _Client('unknown')
    [obs] = apply(client, tmp_path)
    assert obs.audience == 'info'
    assert client.calls[-1] == ('res.company', 'write', [[1], {'l10n_lu_vat_filing_regime': 'quarterly'}])


def test_company_regime_conflict_kept_for_review(tmp_path):
    from eisledger.pipeline.company_facts import apply
    _company(tmp_path, 'annual')
    client = _Client('monthly')
    [obs] = apply(client, tmp_path)
    assert obs.audience == 'review'
    assert all(call[1] != 'write' for call in client.calls)
    assert apply(None, tmp_path) == []


def test_contracts_list_carries_the_reference_and_drafts():
    from eisledger.pipeline.lists import _contracts

    class Client:
        def execute_kw(self, model, method, args, kwargs=None):
            if method == 'fields_get':
                return ({'wage': {}, 'lu_employment_scheme': {}, 'lu_minimum_wage_status': {},
                         'lu_standard_monthly_hours': {}, 'lu_standard_weekly_hours': {}}
                        if model == 'hr.contract' else {'lu_employee_reference': {}})
            if model == 'hr.contract':
                assert args == [[('state', 'in', ['draft', 'open'])]]
                return [{'id': 1, 'name': 'Alice Weber · from 2025-01-01', 'employee_id': [2, 'Alice Weber'],
                         'date_start': '2025-01-01', 'date_end': False, 'state': 'open', 'wage': 4800.0,
                         'lu_employment_scheme': 'standard', 'lu_minimum_wage_status': 'adult_unqualified',
                         'lu_standard_monthly_hours': 173.0, 'lu_standard_weekly_hours': 40.0},
                        {'id': 3, 'name': 'Lea Schmit · from 2025-05-01', 'employee_id': [4, 'Lea Schmit'],
                         'date_start': '2025-05-01', 'date_end': False, 'state': 'draft', 'wage': 4200.0,
                         'lu_employment_scheme': False, 'lu_minimum_wage_status': 'unknown',
                         'lu_standard_monthly_hours': 0.0, 'lu_standard_weekly_hours': 40.0}]
            return [{'id': 2, 'lu_employee_reference': 'EMP-A'}, {'id': 4, 'lu_employee_reference': False}]

    alice, lea = _contracts(Client())
    assert (alice['reference'], alice['status'], 'missing' in alice) == ('EMP-A', 'open', False)
    assert (lea['reference'], lea['status'], lea['missing']) == (None, 'draft', ['scheme', 'minimum_wage_status'])


def test_contracts_list_without_the_reference_field():
    from eisledger.pipeline.lists import _contracts

    class Client:
        def execute_kw(self, model, method, args, kwargs=None):
            if method == 'fields_get':
                return {}
            assert model == 'hr.contract'
            return [{'id': 1, 'name': 'c', 'employee_id': [2, 'Alice Weber'], 'date_start': '2025-01-01',
                     'date_end': False, 'state': 'open'}]

    assert _contracts(Client()) == [{'employee_id': 2, 'name': 'Alice Weber', 'reference': None, 'contract_id': 1,
                                     'contract': 'c', 'date_start': '2025-01-01', 'date_end': None, 'status': 'open'}]
