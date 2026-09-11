import base64, hashlib, json
from decimal import Decimal
from pathlib import Path
from odoo.addons.l10n_lu_ecdf_base.services.ecdf import validate_official_v2
assert env.cr.dbname == 'eisledger_annual_f077ef0y_upgrade'
annual = env['lu.annual.vat.declaration'].search([('name','=','SYNTHETIC mapped annual 2024')])
assert len(annual) == 1
annual = annual.with_company(annual.company_id)
mapping = json.loads(annual.annual_mapping_json)
bill = env['account.move'].search([('company_id','=',annual.company_id.id),('move_type','=','in_invoice'),('state','=','posted')])
assert len(bill)==1
vat_lines = bill.line_ids.filtered(lambda line: line.tax_line_id)
assert len(vat_lines)==1 and Decimal(str(vat_lines.balance))==Decimal('8.50')
same_account = env['account.move.line'].search([('company_id','=',annual.company_id.id),('parent_state','=','posted'),('date','>=','2024-01-01'),('date','<=','2024-12-31'),('account_id','=',vat_lines.account_id.id)])
assert same_account==vat_lines, 'VAT account includes unrelated entries; requires finer mapping'
mapping['accounts'][str(vat_lines.account_id.id)]={'fields':['333'],'sign':1,'reason':'Synthetic office consumables VAT column; dedicated input-tax account contains only the evidenced EUR8.50 bill VAT, independently deductible through tag458 to085.'}
for rule in mapping['accounts'].values():
    if rule['fields'] == []:
        rule.update(fields=['332'], sign=1, reason='Synthetic supplier bill is office consumables used wholly for business; office goods expense, fully deductible.')
mapping['tags']['458']['reason']='Synthetic office consumables general expense, wholly business use and fully deductible; not goods for resale.'
evidence = json.loads(annual.source_evidence_json)
evidence.append({'reference':'Synthetic bill classification: EUR50 net office consumables, EUR8.50 fully deductible domestic TVA; fixture fact, no client evidence claim', 'sha256':hashlib.sha256(b'synthetic office consumables classification 50 EUR net 8.50 EUR deductible TVA').hexdigest()})
annual.write({'annual_mapping_json':json.dumps(mapping),'source_evidence_json':json.dumps(evidence),'periodic_version_ids':[(5,0,0)],'choice_fields_json':'{"999":1}'})
assert annual.action_prepare(), annual.exceptions_json
version=annual.version_id
snapshot=json.loads(version.snapshot_json)
for key,value in {'332':'50','333':'8.50','192':'50','193':'8.50','085':'8.50','103':'183.60','104':'8.50','105':'175.10'}.items():
    assert Decimal(snapshot['fields'][key])==Decimal(value),(key,snapshot['fields'][key])
assert len(snapshot['periodic_snapshots'])==12
assert all(Decimal(c['difference'])==0 for c in snapshot['reconciliation'].values())
env.cr.commit()
assert annual.action_generate_pdf()
assert not validate_official_v2(version.xml_content)
files={'review.pdf':base64.b64decode(version.pdf_file),'xml_content.xml':version.xml_content.encode(),'snapshot_json.json':version.snapshot_json.encode(),'validation_report.json':version.validation_report.encode()}
for name,expected in [('review.pdf',version.pdf_sha256),('xml_content.xml',version.xml_sha256),('snapshot_json.json',version.snapshot_sha256)]:
    assert hashlib.sha256(files[name]).hexdigest()==expected
root=Path('/tmp/annual-v2-packages/annual-ledger-office-complete')
root.mkdir()
manifest={'synthetic_only':True,'version_id':version.id,'source_model':version.source_model,'source_id':version.source_id,'database':env.cr.dbname,'files':{},'checks':{'office_consumables_net':'50.00','annex_192':'50.00','deduction_085':'8.50','payable_105':'175.10','monthly_count':12}}
for name,data in files.items():
    (root/name).write_bytes(data)
    manifest['files'][name]={'sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data)}
(root/'manifest.json').write_text(json.dumps(manifest,sort_keys=True,indent=2)+'\n')
assert annual.calculate_cash_workpaper(2024,[])['exceptions']==[]
env.cr.commit()
print('OFFICE_CORRECTION_PASSED',version.id,flush=True)
