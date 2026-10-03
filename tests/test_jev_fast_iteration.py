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
