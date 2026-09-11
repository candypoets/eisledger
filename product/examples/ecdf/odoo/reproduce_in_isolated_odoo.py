import base64, hashlib, json
from pathlib import Path
assert env.cr.dbname == 'eisledger_filing_20260908_cffzbtmm_upgrade4'
env.company.write({'name':'SYNTHETIC PDF AUDIT — NOT FOR FILING','l10n_lu_ecdf_matricule':'20210000000','l10n_lu_ecdf_file_prefix':'ABCDEF','l10n_lu_ecdf_interface':'ABCDEF'})
env['ir.config_parameter'].sudo().set_param('report.url','http://127.0.0.1:8069')
env['ir.config_parameter'].sudo().set_param('web.base.url','http://127.0.0.1:8069')
evidence=json.dumps([{'reference':'synthetic-test-fixture-not-real-company','sha256':hashlib.sha256(b'synthetic').hexdigest()}])
quarter=env['lu.vat.declaration'].create({'period_start':'2026-01-01','period_end':'2026-03-31'})
quarter.action_generate_xml()
annualvat=env['lu.annual.vat.declaration'].create({'name':'SYNTHETIC annual TVA','year':2024,'filing_regime':'annual_only','field_values_json':'{"004":"100","701":"100","077":"3"}','source_evidence_json':evidence})
annualvat.action_prepare()
header='account_code,account_name,debit_balance_eur,credit_balance_eur\n'
annual=env['lu.annual.accounts'].create({'name':'SYNTHETIC annual accounts','period_start':'2024-01-01','period_end':'2024-12-31','source_mode':'audited_snapshot','small_entity_confirmed':True,'average_staff':0,'average_staff_confirmed':True,'xml_source_evidence_json':evidence,'current_snapshot_csv':base64.b64encode((header+'101,Capital,0,100\n5131,Bank,100,0\n').encode()),'previous_snapshot_csv':base64.b64encode((header+'101,Capital,0,50\n5131,Bank,50,0\n').encode())})
annual.action_prepare_xml_package()
env.cr.commit()
output=Path('/tmp/filing-pdf-audit')
output.mkdir(exist_ok=True)
for label,version in [('quarterly-tva',quarter.filing_version_id),('annual-tva',annualvat.version_id),('annual-accounts',annual.filing_version_id)]:
    version.action_generate_pdf()
    pdf=base64.b64decode(version.pdf_file)
    assert pdf.startswith(b'%PDF-') and hashlib.sha256(pdf).hexdigest()==version.pdf_sha256
    (output/(label+'.pdf')).write_bytes(pdf)
    print('PDF_AUDIT',json.dumps({'sample':label,'bytes':len(pdf),'sha256':version.pdf_sha256}),flush=True)
env.cr.commit()
