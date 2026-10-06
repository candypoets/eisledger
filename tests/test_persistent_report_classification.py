"""Native report inputs and provisional controls; no tenant database connection."""
import importlib

import pytest

from test_ecdf_generators import services, transport, account_args


def test_mixed_grandroute_purchase_purpose_uses_posted_amounts_once(services):
    mapper = importlib.import_module('odoo.addons.l10n_lu_ecdf.services.annual_ledger')
    entries = [
        {'id': 1, 'account_id': 1, 'account_type': 'expense', 'balance': '18500',
         'annual_fields': ['155'], 'stock_purchase_field': '771'},
        {'id': 2, 'account_id': 2, 'account_type': 'asset_current', 'balance': '3145',
         'purchase_category': 'stocks', 'tags': [{'field': '458', 'sign': 1}]},
        {'id': 3, 'account_id': 2, 'account_type': 'asset_current', 'balance': '714',
         'purchase_category': 'fixed_assets', 'tags': [{'field': '458', 'sign': 1}]},
        {'id': 4, 'account_id': 3, 'account_type': 'income', 'balance': '-21000',
         'annual_fields': ['002'], 'tags': [{'field': '701', 'sign': -1}]},
    ]
    result, issues, trace = mapper.derive_annual_fields(2026, entries)
    assert result == {'002': '21000.00', '077': '3145.00', '081': '714.00',
                      '155': '18500.00', '701': '21000.00', '771': '18500.00'}
    assert issues == [] and len(trace) == 6


@pytest.mark.parametrize('periodic,category,annual', [
    ('458', 'operating', '085'), ('459', 'stocks', '078'),
    ('460', 'fixed_assets', '083'), ('461', 'operating', '406'),
])
def test_posted_credit_notes_and_reverse_charge_categories_preserve_native_sign(services, periodic, category, annual):
    mapper = importlib.import_module('odoo.addons.l10n_lu_ecdf.services.annual_ledger')
    result, issues, _ = mapper.derive_annual_fields(2026, [{'id': 1, 'account_id': 2,
        'account_type': 'asset_current', 'balance': '-3.51', 'purchase_category': category,
        'tags': [{'field': periodic, 'sign': 1}]}])
    assert result == {annual: '-3.51'} and issues == []


def test_unknown_purchase_purpose_never_allocates_or_recalculates_posted_vat(services):
    mapper = importlib.import_module('odoo.addons.l10n_lu_ecdf.services.annual_ledger')
    result, issues, trace = mapper.derive_annual_fields(2026, [{'id': 9, 'account_id': 2,
        'account_type': 'asset_current', 'balance': '3859', 'tags': [{'field': '458', 'sign': 1}]}])
    assert result == {} and trace == []
    assert issues[0]['kind'] == 'purchase_category_missing' and issues[0]['line_id'] == 9


def test_open_year_native_statements_do_not_require_filing_or_invent_staff(services, transport):
    args = {**account_args(), 'as_of': '2024-03-01', 'average_staff': None,
            'small_entity_confirmed': False}
    snapshot = services[1].annual_snapshot(**args, provisional=True)
    assert snapshot['forms']['CA_BILANABR']['201'] == '100.00'
    assert snapshot['forms']['CA_BILANABR']['202'] == '50.00'
    assert '2939' not in snapshot['forms']['CA_PLANCOMPTA']
    assert {row['kind'] for row in snapshot['issues']} == {
        'financial_period_open', 'presentation_eligibility_unconfirmed', 'average_staff_unconfirmed'}
    with pytest.raises(ValueError, match='provisional'):
        services[1].build_annual_accounts_xml(snapshot=snapshot, **transport)


def test_unclassified_account_preserves_original_balance_and_control_failures(services):
    args = account_args()
    args['accounts'] = [{'code': 'unknown', 'name': 'Evidence needs classification',
                         'current': '100.00', 'previous': '50.00'}, args['accounts'][0]]
    snapshot = services[1].annual_snapshot(**args, provisional=True)
    assert snapshot['accounts'][0] == args['accounts'][0]
    assert snapshot['issues'][0]['kind'] == 'pcn_classification_missing'
    assert any(row['kind'] == 'classified_pcn_unbalanced' for row in snapshot['issues'])
    with pytest.raises(ValueError):
        services[1].annual_snapshot(**args)


def test_native_draft_keeps_comparative_when_current_year_amount_is_zero():
    import ast
    import json
    from pathlib import Path
    from types import SimpleNamespace
    tree = ast.parse((Path(__file__).resolve().parents[1] /
        'odoo_addons/l10n_lu_ecdf_annual_accounts/models/annual_xml.py').read_text())
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef))
    method = next(node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == 'working_draft_values')
    namespace = {'json': json, 'UserError': ValueError}
    exec(compile(ast.fix_missing_locations(ast.Module(body=[method], type_ignores=[])), '<native-draft>', 'exec'), namespace)
    snapshot = {'forms': {'CA_BILANABR': {'205': '0.00', '206': '50.00'},
        'CA_COMPPABR': {}, 'CA_PLANCOMPTA': {}}, 'field_labels': {'CA_BILANABR': {'205': 'Comparative assets'}},
        'accounts': [], 'issues': []}
    report = SimpleNamespace(ensure_one=lambda: None, working_snapshot_json=json.dumps(snapshot))
    row, = namespace['working_draft_values'](report)['rows']
    assert row['current'] == '0.00' and row['previous'] == '50.00'
