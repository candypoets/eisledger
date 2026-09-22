from copy import deepcopy
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'evaluation'))
from pos_treatment_assertions import verify_pos_treatments


def fixture():
    oracle = [{'reference': 'POS-A', 'accountCode': '706100', 'taxTemplateSuffix': 'lu_2015_tax_VB-PA-17'}]
    snapshot = {'scope': 'complete_tenant_snapshot', 'companyId': 3,
                'invoices': [{'id': 90, 'ref': 'POS-A', 'move_type': 'out_receipt', 'state': 'posted',
                              'amount_untaxed': 250, 'amount_tax': 42.5, 'amount_total': 292.5}],
                'accounts': [{'id': 701, 'code': '706100', 'account_type': 'income', 'company_id': [3, 'Shop']},
                             {'id': 702, 'code': '702100', 'account_type': 'income', 'company_id': [3, 'Shop']}],
                'taxBindings': [{'module': 'account', 'name': '3_lu_2015_tax_VB-PA-17', 'res_id': 811}],
                'journalItems': [{'id': 91, 'move_id': [90, 'POS-A'], 'account_id': [701, 'Merchandise'], 'tax_ids': [811]}]}
    return oracle, snapshot


def test_same_totals_do_not_hide_wrong_tax_or_finished_goods_account():
    oracle, snapshot = fixture()
    assert verify_pos_treatments(oracle, snapshot)[0]['status'] == 'verified'
    wrong_tax = deepcopy(snapshot)
    wrong_tax['journalItems'][0]['tax_ids'] = [899]
    assert verify_pos_treatments(oracle, wrong_tax)[0]['issues'] == ['native_tax_template_mismatch']
    wrong_account = deepcopy(snapshot)
    wrong_account['journalItems'][0]['account_id'] = [702, 'Finished goods']
    assert verify_pos_treatments(oracle, wrong_account)[0]['issues'] == ['revenue_account_mismatch']
    assert snapshot['invoices'] == wrong_tax['invoices'] == wrong_account['invoices']


def test_missing_native_metadata_or_ambiguous_template_never_passes():
    oracle, snapshot = fixture()
    del snapshot['accounts']
    assert verify_pos_treatments(oracle, snapshot)[0]['status'] == 'not_scored'
    oracle, snapshot = fixture()
    snapshot['taxBindings'].append({**snapshot['taxBindings'][0], 'res_id': 899})
    assert verify_pos_treatments(oracle, snapshot)[0]['status'] == 'not_scored'


def test_extra_revenue_or_foreign_company_account_is_rejected():
    oracle, snapshot = fixture()
    snapshot['journalItems'].append({**snapshot['journalItems'][0], 'id': 92})
    assert 'one_source_sale_line_required' in verify_pos_treatments(oracle, snapshot)[0]['issues']
    oracle, snapshot = fixture()
    snapshot['accounts'][0]['company_id'] = [4, 'Other']
    assert 'revenue_account_mismatch' in verify_pos_treatments(oracle, snapshot)[0]['issues']
