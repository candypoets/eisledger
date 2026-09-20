import unittest
from batch_report import final_statement_checks


class FinalStatementChecks(unittest.TestCase):
    def test_final_snapshot_detects_a_change_after_the_document_check(self):
        sources=[{'id':7,'values':{'balance_start':10,'balance_end_real':30},'facts':{'opening':{'sourceSha256':'source'}}}]
        snapshot={'bankStatements':[{'id':7,'balance_start':10,'balance_end_real':30,'balance_end':99,'is_valid':True}]}
        check=final_statement_checks(sources,snapshot)[0]
        self.assertEqual(check['status'],'mismatch')
        self.assertEqual(check['mismatch'],{'balance_end':{'source':30,'actual':99}})
        self.assertEqual(final_statement_checks(sources,{'bankStatements':[]})[0]['status'],'missing')


if __name__=='__main__':unittest.main()
