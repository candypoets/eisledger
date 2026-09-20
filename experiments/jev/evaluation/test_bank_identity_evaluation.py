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
