"""Synthetic same-snapshot public-action exports; run only after final ORM pass."""
import base64,calendar,hashlib,json
from decimal import Decimal
from pathlib import Path
from odoo.addons.l10n_lu_ecdf.tests.invoice_rate_fixture import ordinary_invoice_case
from odoo.addons.l10n_lu_ecdf_base.services.ecdf import validate_official_v2
assert env.cr.dbname=='eisledger_annual_f077ef0y_upgrade'
root=Path('/tmp/restored-annual-packages-final')
assert not root.exists()
env['ir.config_parameter'].sudo().set_param('report.url','http://127.0.0.1:8069')
env['ir.config_parameter'].sudo().set_param('web.base.url','http://127.0.0.1:8069')
def export(label,record,version,checks=None):
    env.cr.commit()
    record.action_generate_pdf()
    assert not validate_official_v2(version.xml_content)
    files={'review.pdf':base64.b64decode(version.pdf_file),'xml_content.xml':version.xml_content.encode(),'snapshot_json.json':version.snapshot_json.encode(),'validation_report.json':version.validation_report.encode()}
    assert files['review.pdf'].startswith(b'%PDF-')
    for name,digest in [('review.pdf',version.pdf_sha256),('xml_content.xml',version.xml_sha256),('snapshot_json.json',version.snapshot_sha256)]:
        assert hashlib.sha256(files[name]).hexdigest()==digest
    path=root/label;path.mkdir(parents=True)
    manifest={'synthetic_only':True,'version_id':version.id,'source_model':version.source_model,'source_id':version.source_id,'database':env.cr.dbname,'checks':checks or {},'files':{}}
    for name,data in files.items():
        (path/name).write_bytes(data)
        manifest['files'][name]={'sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data)}
    (path/'manifest.json').write_text(json.dumps(manifest,sort_keys=True,indent=2)+'\n')
    env.cr.commit()
    print('RESTORED_PACKAGE',label,version.id,flush=True)

case=ordinary_invoice_case(env,2024)
local=case['env'];company=case['company']
months=[]
for month in range(1,13):
    if month==2: record=case['declarations'][0]
    else:
        record=local['lu.vat.declaration'].create({'filing_frequency':'monthly','period_start':f'2024-{month:02d}-01','period_end':f'2024-{month:02d}-{calendar.monthrange(2024,month)[1]}'})
        record.action_generate_xml()
    months.append(record)
    export(f'monthly/{month:02d}',record,record.filing_version_id)
sale,credit,outside,bill=(case[k] for k in ('sale','credit','outside','bill'))
income=sale.invoice_line_ids.filtered(lambda line:line.display_type=='product').account_id
cost=bill.invoice_line_ids.filtered(lambda line:line.display_type=='product').account_id
vat=bill.line_ids.filtered(lambda line:line.tax_line_id)
assert len(vat)==1
same_account=local['account.move.line'].search([('company_id','=',company.id),('account_id','=',vat.account_id.id),('parent_state','=','posted')])
assert same_account==vat
evidence=json.dumps([{'reference':'Synthetic office consumables, wholly business-use and fully deductible; sales goods resold unchanged; annual accounts not deposited','sha256':hashlib.sha256(b'synthetic restored annual fixture facts').hexdigest()}])
mapping={'accounts':{str(income.id):{'fields':['002'],'sign':-1,'reason':'Synthetic resold goods activity'},str(cost.id):{'fields':['332'],'sign':1,'reason':'Synthetic office consumables net cost'},str(vat.account_id.id):{'fields':['333'],'sign':1,'reason':'Dedicated bill input-TVA account, office cost TVA column'}},'tags':{'458':{'field':'085','reason':'Wholly deductible synthetic office general expense'},'472':{'field':None,'reason':'Turnover classified from income account, no duplicate carry'}}}
annual=local['lu.annual.vat.declaration'].create({'name':'SYNTHETIC restored annual ledger','year':2024,'source_mode':'ledger','filing_regime':'monthly','annual_mapping_json':json.dumps(mapping),'source_evidence_json':evidence,'choice_fields_json':'{"999":1}'})
assert annual.action_prepare(),annual.exceptions_json
snapshot=json.loads(annual.version_id.snapshot_json)
base=sum((Decimal(str(m.amount_untaxed)) for m in (sale,outside)),Decimal(0))-Decimal(str(credit.amount_untaxed))
tax=sum((Decimal(str(m.amount_tax)) for m in (sale,outside)),Decimal(0))-Decimal(str(credit.amount_tax))
deduction=Decimal(str(bill.amount_tax))
expected={'701':base,'702':tax,'085':deduction,'103':tax,'104':deduction,'105':tax-deduction,'332':Decimal(str(bill.amount_untaxed)),'333':deduction}
for key,value in expected.items():assert Decimal(snapshot['fields'][key])==value,(key,snapshot['fields'][key],value)
assert len(snapshot['periodic_snapshots'])==12
assert {p['version_id'] for p in snapshot['periodic_snapshots']}=={m.filing_version_id.id for m in months}
assert all(Decimal(v['difference'])==0 for v in snapshot['reconciliation'].values())
assert json.loads(annual.version_id.validation_report)['tax_recalculated'] is False
version=annual.version_id
assert annual.action_prepare()==version.id
export('annual-ledger-office',annual,version,{'expected_from_odoo':{k:str(v) for k,v in expected.items()},'monthly_count':12,'idempotent':True})
annex=local['lu.annual.vat.declaration'].create({'name':'SYNTHETIC restored annex','year':2024,'filing_regime':'annual_only','choice_fields_json':'{"999":1}','source_evidence_json':evidence,'field_values_json':'{"285":"10","286":"1.70"}','expense_rows_json':'[{"411":"Synthetic evidenced supplementary office costs","412":"30","413":"5.10"}]'})
assert annex.action_prepare(),annex.exceptions_json
export('standard-annex',annex,annex.version_id)
simple=local['lu.annual.vat.declaration'].create({'name':'SYNTHETIC restored DECAS','year':2024,'form_type':'TVA_DECAS','filing_regime':'annual_only','choice_fields_json':'{}','source_evidence_json':evidence,'field_values_json':'{"751":"100","752":"17"}'})
assert simple.action_prepare(),simple.exceptions_json
export('simplified-decas',simple,simple.version_id)
print('RESTORED_PACKAGES_PASSED',flush=True)
