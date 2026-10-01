"""Explicit existing-Odoo smoke; new synthetic tenant, no paid agent/mail jobs."""
import json
import os
from pathlib import Path
import secrets

from parallel_stress import provision, scoped_python
from proactive_preparation import preflight
from year_scenarios.suite import capability_snapshot, write_json
from year_scenarios.quality import capability_failures


def main():
    if os.getenv('EISLEDGER_RUN_HTTP_ACCEPTANCE') != '1':
        raise SystemExit('Explicit live acceptance flag required')
    provenance=preflight()
    run=secrets.token_hex(12)
    destination=Path('/srv/eisledger-test-library/accounting/runs')/('bank-access-'+run)
    destination.mkdir(mode=0o700)
    report={'run_id':run,'provenance':provenance,'status':'provisioning',
            'resources':'dedicated tenant retained; no client database modified'}
    write_json(destination/'report.json',report)
    try:
        tenant=provision('bank-access-'+run+'@example.invalid','Synthetic Bank Access Test')
        report['tenant']=tenant;write_json(destination/'report.json',report)
        report['capabilities']=capability_snapshot(tenant['id'])
        assert not capability_failures(report['capabilities'])
        report['operations']=scoped_python('''import json,sys
from pathlib import Path
from eisledger.odoo import OdooClient,OdooCredentials
t=sys.argv[1]
c=OdooClient(OdooCredentials.from_file(Path('/data/secrets/tenants')/t/'odoo.json',expected_tenant_id=t,expected_database='acct_'+t))
uid=c.authenticate()
user=c.execute_kw('res.users','read',[[uid]],{'fields':['company_id','company_ids']})[0]
assert user['company_ids']==[user['company_id'][0]]
journals=c.execute_kw('account.journal','search_read',[[['type','=','bank']]],{'fields':['id'],'limit':1})
assert journals, 'No bank journal in fresh tenant'
journal=journals[0]['id']
statement=c.execute_kw('account.bank.statement','create',[{'name':'SYNTHETIC ACCESS SMOKE'}])
line=c.execute_kw('account.bank.statement.line','create',[{'statement_id':statement,'journal_id':journal,'date':'2025-01-01','payment_ref':'SYNTHETIC ACCESS SMOKE','amount':1.0}])
c.execute_kw('account.bank.statement','write',[[statement],{'name':'SYNTHETIC ACCESS VERIFIED'}])
c.execute_kw('account.bank.statement.line','write',[[line],{'payment_ref':'SYNTHETIC ACCESS VERIFIED'}])
saved=c.execute_kw('account.bank.statement.line','read',[[line]],{'fields':['payment_ref','statement_id','company_id']})[0]
assert saved['payment_ref']=='SYNTHETIC ACCESS VERIFIED' and saved['statement_id'][0]==statement
assert saved['company_id'][0]==user['company_id'][0]
denied=False
try: c.execute_kw('account.bank.statement.line','read',[[line]],{'fields':['id'],'context':{'allowed_company_ids':[0]}})
except Exception as exc: denied='Access to unauthorized or invalid companies' in str(exc)
assert denied, 'Foreign company context was not rejected'
print(json.dumps({'create_and_write':'passed','single_company':'passed','foreign_company_context':'rejected','statement_id':statement,'statement_line_id':line,'synthetic_records':'retained for evidence','reconciliation':'not_tested'}))
''',tenant['id'])
        report['status']='passed'
    except Exception as exc:
        report['status']='failed_requires_inspection';report['error_type']=type(exc).__name__
    finally:
        write_json(destination/'report.json',report)
    print(json.dumps({'report':str(destination/'report.json'),**report}))
    return 0 if report['status']=='passed' else 1


if __name__=='__main__':
    raise SystemExit(main())
