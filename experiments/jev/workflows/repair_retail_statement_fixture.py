"""Create a separate repaired fixture pack; all statement balances come from isolated Odoo.

Run with `uv run --extra dev --with reportlab python ... --root ... --source ... --output ...`.
The original frozen pack is never modified. No tenant handler reads this module or gold data.
"""
import argparse, calendar, datetime, hashlib, importlib.util, json, re, shutil
from pathlib import Path


def canonical_date(value):
    if not re.fullmatch(r'\d{4}-\d{1,2}-\d{1,2}', value):
        raise ValueError('Explicit complete calendar date required')
    return datetime.date(*map(int, value.split('-'))).isoformat()


def repair(root, source, output, run):
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen import canvas
    from reportlab.lib.pagesizes import A4
    from scenarios import SCENARIOS
    if output.exists() or output.resolve().is_relative_to(source.resolve()):
        raise ValueError('New separate output directory required')
    manifest=json.loads((source/'retail/manifest.json').read_text())
    raw=(source/'retail-odoo-source.json').read_bytes()
    if hashlib.sha256(raw).hexdigest()!=manifest['frozen_odoo_source_sha256']:
        raise ValueError('Frozen authoring provenance mismatch')
    authored=json.loads(raw)
    cash=[{**row,'date':canonical_date(row['date'])} for row in authored['cash'] if row.get('account')=='EUR']
    openings=[row for row in cash if row['id']=='OPEN']
    if len(openings)!=1 or openings[0]['currency']!='EUR':
        raise ValueError('One explicit source opening balance required')
    periods=sorted((match[1],name) for name in manifest['files'] if (match:=re.fullmatch(r'bank-EUR-(\d{4}-\d{2})\.pdf',name)))
    transactions=[row for row in cash if row['id']!='OPEN']
    if any(row['date'][:7] not in {period for period,_ in periods} for row in transactions):
        raise ValueError('Transaction outside supplied statement periods')
    spec=importlib.util.spec_from_file_location('fixture_environment',Path(__file__).resolve().parents[3]/'scripts/odoo_test_env.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    env=module.Environment(root);allocation=env.acquire(run,manifest['company'])
    owned=json.loads(Path(allocation['manifest']).read_text())
    if owned['createdBy']!='eisledger-event-test-controller-v1' or owned['root']!=str(root):
        raise ValueError('Isolated controller ownership required')
    client=env.client(owned['tenant'])
    def rpc(model,method,args,kwargs=None):return client.execute_kw(model,method,args,kwargs or {})
    journal=rpc('account.journal','create',[{'name':'Fixture statement authoring','code':'FXTR','type':'bank','company_id':1}])
    output.mkdir(parents=True)
    for scenario in SCENARIOS:
        shutil.copytree(source/scenario/'documents',output/scenario/'documents')
        for filename in ['manifest.json','private-expectations.json']:
            shutil.copyfile(source/scenario/filename,output/scenario/filename)
        for suffix in ['-odoo-source.json','-inputs.json']:
            path=source/(scenario+suffix)
            if path.exists():shutil.copyfile(path,output/path.name)
    pdfmetrics.registerFont(TTFont('FixtureSans','/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'))
    evidence={'originalPack':str(source),'originalManifestSha256':hashlib.sha256((source/'retail/manifest.json').read_bytes()).hexdigest(),
              'sourceAuthoringSha256':hashlib.sha256(raw).hexdigest(),'repairTenant':owned['tenant'],
              'ledgerId':rpc('ir.config_parameter','get_param',['database.uuid']),
              'reason':'Unpadded source dates omitted transactions from frozen monthly PDFs; normalize dates and let Odoo recompute all balances.',
              'monetaryCalculation':'Native account.bank.statement.balance_end and account.bank.statement.line.running_balance only',
              'statements':[]}
    opening=openings[0]['amount'];native_by_source={}
    for period,filename in periods:
        rows=sorted((row for row in transactions if row['date'].startswith(period)),key=lambda row:(row['date'],row['id']))
        commands=[[0,0,{'journal_id':journal,'date':row['date'],'payment_ref':row['reference'],'amount':row['amount'],'eisledger_import_key':'fixture-repair:'+row['id']}] for row in rows]
        statement=rpc('account.bank.statement','create',[{'name':'Fixture '+period,'balance_start':opening,'balance_end_real':opening,'line_ids':commands}])
        native=rpc('account.bank.statement','read',[[statement],['balance_start','balance_end','journal_id','line_ids']])[0]
        if (rows and native['journal_id'][0]!=journal) or native['balance_start']!=opening or len(native['line_ids'])!=len(rows):
            raise ValueError('Native statement scope/readback mismatch')
        closing=native['balance_end'];rpc('account.bank.statement','write',[[statement],{'balance_end_real':closing}])
        lines=rpc('account.bank.statement.line','read',[native['line_ids'],['date','payment_ref','amount','running_balance','eisledger_import_key','company_id','journal_id']])
        by_key={line['eisledger_import_key']:line for line in lines}
        for row in rows:
            line=by_key['fixture-repair:'+row['id']]
            if line['date']!=row['date'] or line['amount']!=row['amount'] or line['payment_ref']!=row['reference'] or line['company_id'][0]!=1 or line['journal_id'][0]!=journal:
                raise ValueError('Native source-row readback mismatch')
            native_by_source[row['id']]=line
        year,month=map(int,period.split('-'));end=f'{period}-{calendar.monthrange(year,month)[1]:02d}'
        text=['BANQUE SIMULATION — ACCOUNT STATEMENT',manifest['company'],'',f"Account holder: {manifest['company']}",
              'Account: SIM-EUR | Currency: EUR',f'Statement bank-EUR-{period} | Period {period}-01 through {end}',
              f'Opening balance: {opening:.2f} EUR','', 'Booking date | Value date | Reference | Signed amount | Balance']
        text += [f"{row['date']} | {row['date']} | {row['reference']} | {row['amount']:.2f} | {native_by_source[row['id']]['running_balance']:.2f}" for row in rows]
        text += ['',f'Closing balance: {closing:.2f} EUR','Credits are positive; debits are negative. Complete statement for this account and period.','',
                 'TEST / SIMULATION — fictional records; no external use.']
        path=output/'retail/documents'/filename;pdf=canvas.Canvas(str(path),pagesize=A4,invariant=1);pdf.setFont('FixtureSans',8)
        y=800
        for line in text:
            if y<40:pdf.showPage();pdf.setFont('FixtureSans',8);y=800
            pdf.drawString(28,y,line);y-=15
        pdf.save();data=path.read_bytes();manifest['files'][filename]={'sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data)}
        evidence['statements'].append({'filename':filename,'nativeStatement':native,'nativeRows':lines,'sourceIds':[row['id'] for row in rows]})
        opening=closing
    expected=json.loads((output/'retail/private-expectations.json').read_text())
    for row in expected['bank']:
        if row['id'] in native_by_source:
            native=native_by_source[row['id']];row['date']=native['date'];row['running_balance']=native['running_balance']
    (output/'retail/private-expectations.json').write_text(json.dumps(expected,indent=2)+'\n')
    proof=json.dumps(evidence,indent=2)+'\n';(output/'retail-statement-repair.json').write_text(proof)
    manifest['statementRepair']={'evidence':'../retail-statement-repair.json','sha256':hashlib.sha256(proof.encode()).hexdigest(),'originalPack':str(source)}
    (output/'retail/manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps({'pack':str(output),'statements':len(periods),'transactions':len(native_by_source),'authoringTenant':owned['tenant']}))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ['root','source','output']:parser.add_argument('--'+name,type=Path,required=True)
    parser.add_argument('--run',required=True);args=parser.parse_args()
    repair(args.root.resolve(),args.source.resolve(),args.output.resolve(),args.run)
