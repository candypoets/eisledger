import unittest
from state_expectations import evaluate

class EvaluationTests(unittest.TestCase):
    def setUp(self):
        self.expected={'invoices':{'INV':{'id':999,'amount_untaxed':80,'amount_tax':8,'amount_total':88,'source':{'id':'INV','date':'2025-04-02','due':'2025-04-20','partner':'Acme','currency':'EUR'}}},'checks':['duplicate_document']}
        self.row=dict(id=17,ref='INV',amount_untaxed=80,amount_tax=8,amount_total=88,invoice_date='2025-04-02',invoice_date_due='2025-04-20',partner_name='Acme',currency_name='EUR',state='posted')
    def run_eval(self, rows):
        return evaluate(self.expected,{'scope':'complete_tenant_snapshot','invoices':rows})
    def test_missing_is_not_pass(self):
        self.assertEqual(self.run_eval([])['counts']['missing'],1)
    def test_matching_amounts_wrong_party_fails(self):
        self.assertEqual(self.run_eval([{**self.row,'partner_name':'Other'}])['counts']['mismatch'],1)
    def test_duplicate_is_not_hidden(self):
        self.assertEqual(self.run_eval([self.row,{**self.row,'id':18}])['counts']['duplicate'],1)
    def test_authoring_ids_ignored_and_semantics_not_certified(self):
        result=self.run_eval([self.row]);self.assertEqual(result['counts']['matched'],1)
        self.assertFalse(result['completeScenarioPass']);self.assertEqual(result['semanticChecks'][0]['status'],'not_scored')
    def test_incomplete_snapshot_rejected(self):
        with self.assertRaises(ValueError):evaluate(self.expected,{'invoices':[]})
    def test_wrong_document_direction_fails_even_when_totals_match(self):
        self.expected['invoices']['INV']['source']['kind']='sale'
        result=self.run_eval([{**self.row,'move_type':'in_invoice'}])
        self.assertEqual(result['counts']['mismatch'],1)
        self.assertIn('move_type',result['results'][0]['mismatch'])
    def test_explicit_source_date_padding_is_not_accounting_mismatch(self):
        self.expected['invoices']['INV']['source']['date']='2025-4-2'
        self.assertEqual(self.run_eval([self.row])['counts']['matched'],1)
