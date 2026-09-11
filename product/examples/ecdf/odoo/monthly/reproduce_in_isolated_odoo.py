"""Run inside isolated Odoo shell only after the frozen snapshot passes ORM tests."""
import base64
import hashlib
import json
from decimal import Decimal
from pathlib import Path

assert env.cr.dbname == 'eisledger_monthly_km8vujws_upgrade'
env.company.write({'name': 'SYNTHETIC MONTHLY TVA — NOT FOR FILING',
                   'l10n_lu_ecdf_matricule': '20210000000',
                   'l10n_lu_ecdf_file_prefix': 'ABCDEF',
                   'l10n_lu_ecdf_interface': 'ABCDEF'})
env['ir.config_parameter'].sudo().set_param('report.url', 'http://127.0.0.1:8069')
env['ir.config_parameter'].sudo().set_param('web.base.url', 'http://127.0.0.1:8069')
baseline=env['lu.vat.declaration'].search([('name','=','BASELINE-QUARTER-PRESERVATION')])
assert len(baseline)==1 and baseline.filing_frequency=='quarterly' and baseline.period_number==1
assert str(baseline.period_start)=='2024-01-01' and str(baseline.period_end)=='2024-03-31'
assert 'TVA_DECT' in baseline.xml_content
print('BASELINE_PRESERVED',baseline.id,baseline.filing_frequency,baseline.xml_sha256,flush=True)
account=env['account.account'].create({'name':'Synthetic revenue','code':'MONTHTEST1','account_type':'income','company_id':env.company.id})
other=env['account.account'].create({'name':'Synthetic clearing','code':'MONTHTEST2','account_type':'asset_current','company_id':env.company.id})
journal=env['account.journal'].create({'name':'Synthetic monthly test','code':'MTEST','type':'general','company_id':env.company.id})
tag=env['account.account.tag'].search([('name','=','+751'),('applicability','=','taxes'),('country_id','=',env.ref('base.lu').id)],limit=1)
assert tag
for year in range(2023,2027):
    move_ids=[]
    for amount,month,posted in [(100,2,True),(-20,2,True),(1000,3,True),(1000,2,False)]:
        move=env['account.move'].create({'journal_id':journal.id,'date':f'{year}-{month:02d}-15','line_ids':[(0,0,{'name':'synthetic sale/refund','account_id':account.id,'credit':max(amount,0),'debit':max(-amount,0),'tax_tag_ids':[(6,0,tag.ids)]}),(0,0,{'name':'synthetic clearing','account_id':other.id,'debit':max(amount,0),'credit':max(-amount,0)})]})
        if posted: move.action_post()
        move.line_ids.filtered(lambda line:line.account_id==account).tax_tag_invert=True
        move_ids.append(move.id)
    end=f'{year}-02-{29 if year==2024 else 28}'
    record=env['lu.vat.declaration'].create({'filing_frequency':'monthly','period_start':f'{year}-02-01','period_end':end})
    record.action_generate_xml()
    version=record.filing_version_id
    snapshot=json.loads(version.snapshot_json)
    assert 'TVA_DECM' in version.xml_content and record.period_number==2
    assert Decimal(snapshot['fields']['751'])==Decimal('80'), snapshot['fields']
    # Posted 100 minus refund 20; outside-period and draft 1000 must not leak in.
    env.cr.commit()
    record.action_generate_pdf()  # public declaration action, real renderer
    assert record.filing_version_id==version
    pdf=base64.b64decode(version.pdf_file)
    assert base64.b64decode(record.pdf_file)==pdf and pdf.startswith(b'%PDF-')
    assert hashlib.sha256(pdf).hexdigest()==version.pdf_sha256==record.pdf_sha256
    assert hashlib.sha256(version.xml_content.encode()).hexdigest()==version.xml_sha256
    assert hashlib.sha256(version.snapshot_json.encode()).hexdigest()==version.snapshot_sha256
    output=Path('/tmp/monthly-pdf-package')/str(year)
    output.mkdir(parents=True,exist_ok=False)
    files={'review.pdf':pdf,'xml_content.xml':version.xml_content.encode(),'snapshot_json.json':version.snapshot_json.encode(),'validation_report.json':version.validation_report.encode()}
    manifest={'synthetic_only':True,'database':env.cr.dbname,'ecdf_filing_version_id':version.id,'source_model':version.source_model,'source_id':version.source_id,'fixture_move_ids':move_ids,'expected_field_751':'80','files':{}}
    for name,data in files.items():
        (output/name).write_bytes(data)
        manifest['files'][name]={'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()}
    (output/'manifest.json').write_text(json.dumps(manifest,indent=2,sort_keys=True)+'\n')
    env.cr.commit()
    print('MONTHLY_PACKAGE',json.dumps(manifest),flush=True)
