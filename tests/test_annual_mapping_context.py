"""Installed official labels and mapping context; no Odoo or financial arithmetic."""
import ast
import hashlib
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

from eisledger import odoo_cli
from test_ecdf_generators import services

ROOT = Path(__file__).resolve().parents[1]


def test_installed_context_keeps_exact_labels_year_hashes_and_pagination(services):
    profiles = services[2]
    result = profiles.field_context('TVA_DECA', 2026, field_ids=['002', '077'])
    labels = result['fields']
    assert [row['field'] for row in labels] == ['002', '077']
    raw = (profiles.RESOURCES / 'TVA_DECA-2026.fieldlist').read_bytes()
    assert result['fieldlist_sha256'] == hashlib.sha256(raw).hexdigest()
    for row in labels:
        assert row['official_labels']
        for label in row['official_labels']:
            assert raw.decode('utf-8-sig').splitlines()[label['line'] - 1] == label['text']
    first = profiles.field_context('TVA_DECA', 2025, limit=2)
    second = profiles.field_context('TVA_DECA', 2025, limit=2, after=first['next_after'])
    assert first['has_more'] and not {r['field'] for r in first['fields']} & {r['field'] for r in second['fields']}
    selected = profiles.field_context('TVA_DECA', 2026, search='marchandises')
    assert '002' in [row['field'] for row in selected['fields']]
    assert result['classification_owner'] == 'operator' and result['read_only']


def test_native_mapping_constraints_expose_total_dependencies_without_selecting_treatment(services):
    profiles = services[2]
    result = profiles.field_context('TVA_DECA', 2026, field_ids=['129', '771', '002', '204'])
    fields = {row['field']: row for row in result['fields']}
    assert fields['129']['computed_total'] and not fields['129']['annual_mapping_allowed']
    assert '771' in fields['129']['formula_inputs']
    assert fields['771']['annual_mapping_allowed'] and not fields['771']['computed_total']
    assert fields['002']['annual_mapping_allowed']
    profile = profiles.load_profile('TVA_DECA', 2026)
    for key, row in fields.items():
        assert row['annual_mapping_allowed'] == (profile['fields'][key] in {'N', 'I'} and key not in profile['formulas'])
        assert row['formula_inputs'] == [key for _, key in profile['formulas'].get(key, [])]


@pytest.mark.parametrize('options', [{'year': 2027}, {'field_ids': ['999999']}, {'field_ids': [['bad']]},
    {'field_ids': ['002', '002']}, {'limit': 0}, {'after': -1}, {'search': ''}])
def test_unknown_profile_fields_and_invalid_coverage_do_not_infer_mapping(services, options):
    parameters = {'form': 'TVA_DECA', 'year': 2026, **options}
    with pytest.raises(ValueError):
        services[2].field_context(**parameters)


def test_native_context_requires_company_singleton_and_retains_unresolved_gaps(services):
    tree = ast.parse((ROOT / 'odoo_addons/l10n_lu_ecdf/models/annual_vat.py').read_text())
    cls = next(row for row in tree.body if isinstance(row, ast.ClassDef))
    method = next(row for row in cls.body if isinstance(row, ast.FunctionDef) and row.name == 'mapping_context')
    namespace = {'json': json, 'UserError': ValueError}
    exec(compile(ast.fix_missing_locations(ast.Module(body=[method], type_ignores=[])), '<native-context>', 'exec'), namespace)
    company = SimpleNamespace(id=1)
    record = SimpleNamespace(id=7, company_id=company, env=SimpleNamespace(company=company),
        form_type='TVA_DECA', year=2026, legacy_annual_mapping_json='{"accounts":{},"tags":{}}',
        exceptions_json='[{"kind":"unmapped_account","account_id":17}]', ensure_one=lambda: None)
    result = namespace['mapping_context'](record, field_ids=['002'])
    assert result['unresolved'] == [{'kind': 'unmapped_account', 'account_id': 17}]
    assert result['record_id'] == 7 and result['mapping_provider'] == 'persistent_native_account_configuration'
    record.env.company = SimpleNamespace(id=2)
    with pytest.raises(ValueError, match='company'):
        namespace['mapping_context'](record)


def test_cli_native_context_dispatches_once_without_calculation(monkeypatch, capsys):
    calls = []
    class Client:
        def execute_kw(self, model, method, args, kwargs):
            calls.append((model, method, args, kwargs))
            return {'read_only': True, 'year': 2026, 'fields': []}
    monkeypatch.setattr(odoo_cli, '_recorded_client', lambda: Client())
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', 'annual-context', '7', '--search', 'label', '--limit', '5'])
    odoo_cli.main()
    assert json.loads(capsys.readouterr().out)['read_only']
    assert calls == [('lu.annual.vat.declaration', 'mapping_context', [[7]],
                     {'search': 'label', 'field_ids': None, 'limit': 5, 'after': 0})]


def test_pcn_resolution_uses_native_effective_profile_and_does_not_accept_default_income(services):
    annual = services[1]
    result = annual.pcn_resolutions(2026, ['5131', '513100', '703001', '703300', '6'])
    assert result['5131']['resolved_code'] == result['513100']['resolved_code'] == '5131'
    assert result['703300']['state'] == 'resolved'
    assert result['703001']['state'] == 'missing'
    assert result['6']['state'] == 'missing'
    assert annual.pcn_resolutions(2099, ['703300'])['703300']['state'] == 'unknown'
