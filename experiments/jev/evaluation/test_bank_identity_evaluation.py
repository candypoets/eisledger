import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from state_expectations import evaluate,account_key,source_account_map


class BankIdentityEvaluation(unittest.TestCase):
    def test_same_reference_on_distinct_accounts_is_not_a_duplicate(self):
        expected={'bank':[{'id':alias,'reference':'Transfer Q','date':'2025-04-03','currency':'EUR','amount':amount,'account':alias}
                          for alias,amount in [('operating',-90),('reserve',90)]]}
        snapshot={'scope':'complete_tenant_snapshot','bank':[{'id':i,'payment_ref':'Transfer Q','date':'2025-04-03','currency_name':'EUR','amount':amount,'bank_account_number':number}
                  for i,amount,number in [(8,-90,'ACCOUNT-RED'),(9,90,'ACCOUNT-BLUE')]]}
        mapping={account_key(alias,'EUR','2025-04'):{'accountNumber':number} for alias,number in [('operating','ACCOUNT-RED'),('reserve','ACCOUNT-BLUE')]}
        result=evaluate(expected,snapshot,mapping)
        self.assertEqual(result['counts']['matched'],2)
        self.assertEqual(result['counts']['duplicate'],0)
        self.assertEqual([c['status'] for c in result['bankAccountIdentityChecks']],['verified','verified'])

    def test_mapping_reads_source_identity_without_assuming_an_account_prefix(self):
        with tempfile.TemporaryDirectory() as tmp:
            text='Account: ALTERNATE-IDENTITY | Currency: CHF\n'
            doc={'path':'documents/bank-reserve-2025-04.pdf','text':text,'textSha256':hashlib.sha256(text.encode()).hexdigest(),'sha256':'source-hash'}
            Path(tmp,'stage-1-inputs.json').write_text(json.dumps({'documents':[doc]}))
            result=source_account_map(Path(tmp))
            self.assertEqual(result[account_key('reserve','CHF','2025-04')]['accountNumber'],'ALTERNATE-IDENTITY')
            self.assertEqual(result[account_key('reserve','CHF','2025-04')]['sourceHashes'],['source-hash'])


if __name__=='__main__':unittest.main()


def test_cash_identity_checks_journal_type_and_keeps_duplicate_movements_visible():
    expected={'bank':[{'id':'cash','reference':'Deposit X','date':'2025-04-03','currency':'EUR','amount':-90,'account':'CASH'}]}
    row={'id':8,'payment_ref':'Deposit X','date':'2025-04-03','currency_name':'EUR','amount':-90,'journal_name':'TILL-X','journal_type':'cash','bank_account_number':None}
    mapping={account_key('CASH','EUR','2025-04'):{'accountNumber':'TILL-X','journalType':'cash'}}
    snapshot={'scope':'complete_tenant_snapshot','bank':[row]}
    assert evaluate(expected,snapshot,mapping)['counts']['matched']==1
    assert evaluate(expected,{**snapshot,'bank':[row,{**row,'id':9}]},mapping)['counts']['duplicate']==1
    wrong={**row,'journal_type':'bank','bank_account_number':'TILL-X'}
    result=evaluate(expected,{**snapshot,'bank':[wrong]},mapping)
    assert result['counts']['mismatch']==1
    assert result['bankAccountIdentityChecks'][0]['status']=='mismatch'


def test_source_pos_flag_allows_native_receipt_without_hiding_extra_sales_or_wrong_types():
    source={'id':'POS-A','date':'2025-01-01','due':'2025-01-31','partner':'Walk-in','currency':'EUR','kind':'sale','pos':True}
    expected={'invoices':{'POS-A':{'source':source,'amount_untaxed':100,'amount_tax':17,'amount_total':117}}}
    row={'id':1,'ref':'POS-A','invoice_date':source['date'],'invoice_date_due':source['due'],'partner_name':'Walk-in','currency_name':'EUR','state':'posted','amount_untaxed':100,'amount_tax':17,'amount_total':117,'move_type':'out_receipt'}
    snapshot={'scope':'complete_tenant_snapshot','invoices':[row]}
    assert evaluate(expected,snapshot)['counts']['matched']==1
    assert evaluate(expected,{**snapshot,'invoices':[row,{**row,'id':2}]})['counts']['duplicate']==1
    assert evaluate(expected,{**snapshot,'invoices':[{**row,'move_type':'in_receipt'}]})['counts']['mismatch']==1
    source.pop('pos')
    assert evaluate(expected,snapshot)['counts']['mismatch']==1
