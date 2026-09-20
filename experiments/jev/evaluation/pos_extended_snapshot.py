"""Owned test-tenant snapshot with native aggregate cash balances, no local sums."""
import json,sys
from pathlib import Path
from snapshot import capture
from eisledger.odoo import OdooClient,OdooCredentials
m=json.loads(Path(sys.argv[1]).read_text());data=capture(m)
c=OdooClient(OdooCredentials.from_file(Path(m['secret']),expected_tenant_id=m['tenant'],expected_database=m['database']))
journals=c.execute_kw('account.journal','search_read',[[['company_id','=',m['companyId']],['type','=','cash']]],{'fields':['name','default_account_id','loss_account_id','profit_account_id']})
balances=[]
for j in journals:
 rows=c.execute_kw('account.move.line','read_group',[[['company_id','=',m['companyId']],['account_id','=',j['default_account_id'][0]],['parent_state','=','posted']],['balance:sum'],[]])
 balances.append({'journal':j,'balance':rows[0]['balance'] if rows else 0})
data['cashBalances']=balances
data['accounts']=c.execute_kw('account.account','search_read',[[['company_id','=',m['companyId']]]],{'fields':['code','name','account_type','reconcile'],'limit':2000})
with Path(sys.argv[2]).open('x') as f:json.dump(data,f,indent=2)
print(json.dumps({'invoices':len(data['invoices']),'movements':len(data['bank']),'journalItems':len(data['journalItems'])}))
