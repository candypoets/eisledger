import base64,calendar,hashlib,json
from decimal import Decimal
from pathlib import Path
from odoo.addons.l10n_lu_ecdf.tests.invoice_rate_fixture import ordinary_invoice_case
from odoo.addons.l10n_lu_ecdf_base.services.ecdf import validate_official_v2

assert env.cr.dbname=='eisledger_annual_f077ef0y_upgrade'
root=Path('/tmp/annual-v2-packages')
assert not root.exists()
env['ir.config_parameter'].sudo().set_param('report.url','http://127.0.0.1:8069')
env['ir.config_parameter'].sudo().set_param('web.base.url','http://127.0.0.1:8069')

def export(label,record,version,extra=None):
    env.cr.commit()
    if record._name=='lu.vat.declaration': record.action_generate_pdf()
    else: assert record.action_generate_pdf(),record.exceptions_json
    assert not validate_official_v2(version.xml_content)
    pdf=base64.b64decode(version.pdf_file)
    assert pdf.startswith(b'%PDF-')
    assert hashlib.sha256(pdf).hexdigest()==version.pdf_sha256
    assert hashlib.sha256(version.xml_content.encode()).hexdigest()==version.xml_sha256
    assert hashlib.sha256(version.snapshot_json.encode()).hexdigest()==version.snapshot_sha256
    output=root/label; output.mkdir(parents=True)
    files={'review.pdf':pdf,'xml_content.xml':version.xml_content.encode(),'snapshot_json.json':version.snapshot_json.encode(),'validation_report.json':version.validation_report.encode()}
    manifest={'synthetic_only':True,'version_id':version.id,'source_model':version.source_model,'source_id':version.source_id,'database':env.cr.dbname,'files':{},'checks':extra or {}}
    for name,data in files.items():
        (output/name).write_bytes(data)
        manifest['files'][name]={'sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data)}
    (output/'manifest.json').write_text(json.dumps(manifest,sort_keys=True,indent=2)+'\n')
    env.cr.commit()
    print('ANNUAL_PACKAGE',label,version.id,json.dumps(extra or {}),flush=True)

prior=env['lu.annual.vat.declaration'].search([('name','=','BASELINE-ANNUAL-PRESERVATION')])
assert len(prior)==1 and prior.version_id
old=prior.version_id; old_hash=old.xml_sha256; old_snapshot=old.snapshot_sha256
assert prior.form_type=='TVA_DECA' and prior.source_mode=='manual'
assert not prior.action_prepare() and prior.preparation_state=='needs_review'
assert 'choice' in prior.exceptions_json
assert old.xml_sha256==old_hash and old.snapshot_sha256==old_snapshot
prior.choice_fields_json='{"999":1}'
assert prior.action_prepare(),prior.exceptions_json
assert prior.version_id!=old and old.exists()
export('upgraded-prior-annual',prior,prior.version_id,{'old_version_id':old.id,'old_xml_sha256':old_hash,'old_snapshot_sha256':old_snapshot,'explicit_choice_required':True})

case=ordinary_invoice_case(env,2024)
local=case['env']; company=case['company']
months=[]
for month in range(1,13):
    if month==2: record=case['declarations'][0]
    else:
        record=local['lu.vat.declaration'].create({'filing_frequency':'monthly','period_start':f'2024-{month:02d}-01','period_end':f'2024-{month:02d}-{calendar.monthrange(2024,month)[1]}'})
        record.action_generate_xml()
    months.append(record)
    export(f'monthly/{month:02d}',record,record.filing_version_id)
evidence=json.dumps([{'reference':'synthetic domestic goods activity, full deduction, annual accounts not deposited','sha256':hashlib.sha256(b'synthetic annual facts').hexdigest()}])
annual=local['lu.annual.vat.declaration'].create({'name':'SYNTHETIC mapped annual 2024','year':2024,'source_mode':'ledger','filing_regime':'monthly','choice_fields_json':'{"999":1}','source_evidence_json':evidence})
assert not annual.action_prepare()
assert 'unmapped_account' in annual.exceptions_json and 'unmapped_tax_tag' in annual.exceptions_json
income=case['sale'].invoice_line_ids.filtered(lambda l:l.display_type=='product').account_id
cost=case['bill'].invoice_line_ids.filtered(lambda l:l.display_type=='product').account_id
mapping={'accounts':{str(income.id):{'fields':['002'],'sign':-1,'reason':'Synthetic ordinary goods resold unchanged, posted invoice and partial return'},str(cost.id):{'fields':[],'reason':'Purchase net cost is not sales turnover; deductible tax categorized separately in 085'}},'tags':{'458':{'field':'085','reason':'Wholly business-use domestic goods; full deduction explicitly evidenced'}}}
annual.annual_mapping_json=json.dumps(mapping)
assert annual.action_prepare(),annual.exceptions_json
assert annual.preparation_state=='prepared'
snapshot=json.loads(annual.version_id.snapshot_json)
assert len(snapshot['periodic_snapshots'])==12
assert {p['version_id'] for p in snapshot['periodic_snapshots']}=={m.filing_version_id.id for m in months}
for field,expected in {'002':'1080','701':'1080','085':'8.50','103':'183.60','104':'8.50','105':'175.10'}.items():
    assert Decimal(snapshot['fields'][field])==Decimal(expected),(field,snapshot['fields'][field])
assert all(Decimal(c['difference'])==0 for c in snapshot['reconciliation'].values())
version=annual.version_id
assert annual.action_prepare()==version.id
export('annual-ledger-12-months',annual,version,{'monthly_count':12,'expected_output':'183.60','expected_deduction':'8.50','expected_payable':'175.10','unmapped_exceptions_persisted_before_mapping':True,'repeat_idempotent':True})
# Missing month and cash recognition remain blocked; old accepted preparation survives.
annual.periodic_version_ids=[(6,0,[m.filing_version_id.id for m in months[:-1]])]
assert not annual.action_prepare() and 'Missing periodic' in annual.exceptions_json
assert version.exists()
annual.choice_fields_json='{"205":1,"999":1}'
assert not annual.action_prepare() and 'cash_basis' in annual.exceptions_json

annex=local['lu.annual.vat.declaration'].create({'name':'SYNTHETIC standard annual annex','year':2024,'filing_regime':'annual_only','choice_fields_json':'{"999":1}','source_evidence_json':evidence,'field_values_json':'{"285":"10","286":"1.70"}','expense_rows_json':'[{"411":"Synthetic supplementary costs","412":"30","413":"5.10"}]'})
assert annex.action_prepare(),annex.exceptions_json
snapshot=json.loads(annex.version_id.snapshot_json)
assert snapshot['expense_rows'][0]['411']=='Synthetic supplementary costs'
for k,v in {'285':'10','286':'1.70','414':'30','415':'5.10'}.items(): assert Decimal(snapshot['fields'][k])==Decimal(v),(k,snapshot['fields'][k])
export('standard-annex',annex,annex.version_id,{'scalar_fields':['285','286'],'expense_rows':1})
simple=local['lu.annual.vat.declaration'].create({'name':'SYNTHETIC simplified annual','year':2024,'form_type':'TVA_DECAS','filing_regime':'annual_only','choice_fields_json':'{}','source_evidence_json':evidence,'field_values_json':'{"751":"100"}'})
assert simple.action_prepare(),simple.exceptions_json
assert 'type="TVA_DECAS"' in simple.version_id.xml_content
export('simplified-decas',simple,simple.version_id)
print('BOUNDARY_CHECKS_PASSED',flush=True)
