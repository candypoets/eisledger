"""Reject apparent savings when native supported outcomes are missing or wrong."""
from copy import deepcopy
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'acceptance'))
from goal_benchmark_verify import SCOPES, SOURCE_ROWS, ledger_checks, reconciliation_checks


def native_fixture():
    native={'accounts':[{'id':1,'code':'703300'},{'id':2,'code':'613200'}],
            'moves':[],'lines':[],'bank':[],'vat':[],'annual':[]}
    for index,source in enumerate(SOURCE_ROWS,1):
        native['moves'].append({'id':index,'ref':source['ref'],'state':'posted',
            'date':source['date'],'invoice_date':source['date'],
            'move_type':'out_invoice' if source['kind']=='sale' else 'in_invoice',
            'amount_untaxed':source['net'],'amount_tax':source['tax'],
            'amount_total':source['total'],'amount_residual':0,'payment_state':'paid',
            'partner_id':[index,source['party']]})
        native['lines'].append({'id':index,'move_id':[index,source['ref']],
            'account_id':[1 if source['kind']=='sale' else 2,'account'],
            'quantity':1,'price_unit':source['net'],'price_subtotal':source['net'],
            'price_total':source['total'],'tax_ids':[1]})
        native['bank'].append({'id':index,'payment_ref':source['ref'],'date':source['date'],
            'amount':-234 if source['kind']=='purchase' else source['total'],
            'is_reconciled':True,'move_id':[index+10,'bank']})
        native['moves'].append({'id':index+10,'ref':source['ref'],'state':'posted','move_type':'entry'})
        native['lines'].append({'id':index+10,'move_id':[index+10,'bank']})
    for kind,scopes in SCOPES.items():
        native[kind]=[{'period_start':start,'period_end':end,'state':'generated','filing_version_id':[index,'version']}
                      for index,(start,end) in enumerate(scopes,1)]
    return native


def test_complete_supported_native_outcomes_pass_ledger_gate():
    assert not ledger_checks(native_fixture())


def test_missing_reports_wrong_source_or_unmatched_bank_prevent_savings_claim():
    native=native_fixture()
    native['vat'].pop()
    native['moves'][0]['amount_total']=118
    native['bank'][0]['is_reconciled']=False
    errors=ledger_checks(native)
    assert any('report scopes' in e for e in errors)
    assert any('amount_total' in e for e in errors)
    assert any('unmatched bank' in e for e in errors)


def test_paid_flags_alone_do_not_prove_source_bank_matching():
    native=native_fixture()
    partials=[{'debit_move_id':[i,'invoice'],'credit_move_id':[i+10,'bank']} for i in range(1,5)]
    assert not reconciliation_checks(native,partials)
    swapped=deepcopy(partials)
    swapped[0]['credit_move_id']=[12,'other bank']
    assert reconciliation_checks(native,swapped)==[
        'GOAL-S-0001: source invoice is not linked to its source bank movement']
