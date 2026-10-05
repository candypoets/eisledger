"""Mock correctness matters: fake empty contexts must not look like tool gaps."""
import importlib.util
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location('jev_fast_iteration', Path(__file__).resolve().parents[1] / 'acceptance/jev_fast_iteration.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def test_read_only_mock_preserves_company_and_prefix_domain_and_projects_fields():
    mock = module.ReadOnlyMock({'models': {'account.account': {'fields': {}, 'rows': [
        {'id': 1, 'name': 'Eligible', 'company_id': [3, 'Company'], 'deprecated': False},
        {'id': 2, 'name': 'Deprecated', 'company_id': [3, 'Company'], 'deprecated': True},
        {'id': 3, 'name': 'Other tenant', 'company_id': [4, 'Other'], 'deprecated': False},
    ]}}})
    rows = mock.execute('account.account', 'search_read', [[['deprecated', '=', False], '|',
        ['company_id', '=', False], ['company_id', '=', 3]]], {'fields': ['name'], 'limit': 20})
    assert rows == [{'id': 1, 'name': 'Eligible'}]
    with pytest.raises(ValueError, match='no accounting execution'):
        mock.execute('account.account', 'write', [[1], {'name': 'Changed'}], {})
    assert mock.models['account.account']['rows'][0]['name'] == 'Eligible'


def test_read_failure_is_once_and_does_not_change_mock_state():
    mock = module.ReadOnlyMock({'models': {'res.company': {'fields': {'name': {'type': 'char'}},
        'rows': [{'id': 1, 'name': 'Company'}]}}}, fail_once=True)
    with pytest.raises(TimeoutError, match='no mutation'):
        mock.execute('res.company', 'fields_get', [], {})
    assert mock.execute('res.company', 'fields_get', [], {}) == {'name': {'type': 'char'}}
    assert mock.models['res.company']['rows'] == [{'id': 1, 'name': 'Company'}]


def test_mock_matches_odoo_active_test_default_and_explicit_inactive_inspection():
    mock = module.ReadOnlyMock({'models': {'account.tax': {'fields': {'active': {'type': 'boolean'}},
        'rows': [{'id': 1, 'active': True}, {'id': 2, 'active': False}]}}})
    assert mock.execute('account.tax', 'search_read', [[]], {}) == [{'id': 1, 'active': True}]
    assert len(mock.execute('account.tax', 'search_read', [[]], {'context': {'active_test': False}})) == 2
    assert mock.execute('account.tax', 'read', [[2]], {}) == [{'id': 2, 'active': False}]


@pytest.mark.parametrize('domain', [
    [['code', '>=', '613000'], ['code', '<', '614000']],
    [['code', '>', '613100'], ['code', '<=', '613200']],
    [['code', '=like', '613%']],
    [['name', 'ilike', 'IT services']],
    [['name', '=ilike', 'IT serv_ce%']],
])
def test_mock_supports_ordinary_native_range_and_sql_text_selectors(domain):
    mock = module.ReadOnlyMock({'models': {'account.account': {'fields': {}, 'rows': [
        {'id': 1, 'code': '613200', 'name': 'IT services'},
        {'id': 2, 'code': '614800', 'name': 'Other insurance'}]}}})
    assert [r['id'] for r in mock.execute('account.account', 'search_read', [domain], {})] == [1]
