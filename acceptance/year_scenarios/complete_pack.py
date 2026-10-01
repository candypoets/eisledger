"""Complete reviewed source packs after additive invoice fixture revisions.

Only extends our own zero-job authoring tenants. Never changes an existing invoice,
bank event, company or execution tenant. Future fresh builds need no extension.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import secrets

from .catalog import NAMES, build

INITIAL_SCENARIOS = tuple(name for name in NAMES if name != "lending")
from .render import render
from .suite import authoring_preflight, validate_spec, verify_pack, write_json


def extend(request):
    import sqlite3
    from eisledger.config import Settings
    from eisledger.odoo import OdooClient,OdooCredentials
    s=Settings.from_env()
    if not (s.simulation_mode and s.mail_mode=='mock' and str(s.host_data_root)=='/srv/eisledger-test'):
        raise RuntimeError('Not simulation')
    result=request['authored'];t=result['resource']['tenant_id'];database=result['resource']['database']
    with sqlite3.connect('file:/data/control/eisledger.sqlite3?mode=ro',uri=True) as db:
        row=db.execute('SELECT email,odoo_database,simulation_mode,status FROM tenants WHERE id=?',(t,)).fetchone()
        if row!=(f'year-author-{request["scenario"]}-{request["run"]}@example.invalid',database,1,'ready'):
            raise RuntimeError('Not this run\'s ready authoring tenant')
        if db.execute('SELECT count(*) FROM jobs WHERE tenant_id=?',(t,)).fetchone()[0]:
            raise RuntimeError('Authoring tenant has agent jobs; refuse extension')
    c=OdooClient(OdooCredentials.from_file(Path('/data/secrets/tenants')/t/'odoo.json',expected_tenant_id=t,expected_database=database),timeout=120)
    def rpc(model,method,args,kw=None):return c.execute_kw(model,method,args,kw or {})
    additions=request['additions']
    if rpc('account.move','search_count',[[('ref','in',[i['id'] for i in additions])]]):
        raise RuntimeError('An extension reference already exists; inspect, never retry automatically')
    for source in additions:
        origin=result['invoices'][source['original']]
        if any(source[k]!=origin['source'][k] for k in ('partner','currency','tax')):
            raise RuntimeError('Extension changes counterparty/currency/tax input')
        old=rpc('account.move','read',[[origin['id']]],{'fields':['journal_id','partner_id','currency_id','invoice_line_ids']})[0]
        line=rpc('account.move.line','read',[[old['invoice_line_ids'][0]]],{'fields':['account_id','tax_ids']})[0]
        if source['kind'] not in ('purchase','purchase_credit'):
            raise RuntimeError('Unsupported additive source kind')
        new=rpc('account.move','create',[{'move_type':'in_refund' if source['kind']=='purchase_credit' else 'in_invoice',
            'journal_id':old['journal_id'][0],'partner_id':old['partner_id'][0],'currency_id':old['currency_id'][0],
            'ref':source['id'],'invoice_date':source['date'],'date':source['date'],'invoice_date_due':source['due'],
            'invoice_line_ids':[(0,0,{'account_id':line['account_id'][0],'name':source['description'],
                                    'quantity':source['quantity'],'price_unit':source['price'],'tax_ids':[(6,0,line['tax_ids'])]})]}])
        rpc('account.move','action_post',[[new]])
        row=rpc('account.move','read',[[new]],{'fields':['amount_untaxed','amount_tax','amount_total','name','line_ids']})[0]
        result['invoices'][source['id']]={**row,'source':source}
    result['provenance']['additive_source_invoice_ids']=[i['id'] for i in additions]
    return result


def complete(base, international, destination):
    destination=Path(destination)
    if destination.exists():raise ValueError('Use a new final destination')
    # Validate all source deltas before any Odoo operation.
    todo=[]
    for name in INITIAL_SCENARIOS:
        root=Path(international if name=='international' else base)
        verify_pack(root/name)
        original=json.loads((root/(name+'-inputs.json')).read_text());spec=build(name);validate_spec(spec)
        old={i['id']:i for i in original['invoices']};new={i['id']:i for i in spec['invoices']}
        if any(new.get(key)!=item for key,item in old.items()) or original['cash']!=spec['cash']:
            raise ValueError('Existing monetary inputs changed; fresh authoring required')
        additions=[i for i in spec['invoices'] if i['id'] not in old]
        if any(i['kind'] not in ('purchase','purchase_credit') or i['original'] not in old for i in additions):
            raise ValueError('Unsupported additive change')
        index=json.loads((root/'suite.json').read_text())
        todo.append((name,root,spec,additions,index))
    provenance=authoring_preflight() if any(t[3] for t in todo) else {}
    destination.mkdir(parents=True,mode=0o700)
    index={'run_id':secrets.token_hex(12),'status':'preparing','scenarios':list(INITIAL_SCENARIOS),'resources':[],'extension_preflight':provenance}
    write_json(destination/'suite.json',index)
    import inspect
    worker='import json,sys\nfrom pathlib import Path\n'+inspect.getsource(extend)+'\nprint(json.dumps(extend(json.load(sys.stdin)),ensure_ascii=False))'
    for name,root,spec,additions,source_index in todo:
        authored=json.loads((root/(name+'-odoo-source.json')).read_text())
        index['resources'].append({'scenario':name,**authored['resource']});index['status']='completing_'+name
        write_json(destination/'suite.json',index)
        if additions:
            request={'authored':authored,'additions':additions,'scenario':name,'run':source_index['run_id']}
            write_json(destination/(name+'-extension-request.private.json'),request)
            p=subprocess.run(['docker','exec','-i','eisledger-orchestrator-test-1','python','-c',worker],
                input=json.dumps(request),capture_output=True,text=True,timeout=600)
            log=destination/(name+'-extension.private.log');log.touch(mode=0o600);log.write_text(p.stderr)
            if p.returncode:
                index['status']='extension_failed_requires_inspection';write_json(destination/'suite.json',index)
                raise RuntimeError('Source extension failed; retain resources and inspect log')
            authored=json.loads(p.stdout)
        write_json(destination/(name+'-inputs.json'),spec)
        write_json(destination/(name+'-odoo-source.json'),authored)
        manifest=render(spec,authored,destination/name)
        manifest['frozen_odoo_source_sha256']=hashlib.sha256((destination/(name+'-odoo-source.json')).read_bytes()).hexdigest()
        manifest['original_source_root']=str(root)
        write_json(destination/name/'manifest.json',manifest);verify_pack(destination/name)
        print(name,len(manifest['files']),'documents',flush=True)
    index['status']='ready';write_json(destination/'suite.json',index)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base',type=Path,required=True)
    parser.add_argument('--international',type=Path,required=True)
    parser.add_argument('--root',type=Path,required=True)
    args=parser.parse_args();complete(args.base,args.international,args.root)
