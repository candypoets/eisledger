"""Public-action synthetic ledger -> XML and exact-version review PDFs."""
import base64,hashlib,json
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from odoo.exceptions import UserError
from odoo.addons.l10n_lu_ecdf.tests.invoice_rate_fixture import ordinary_invoice_case
from odoo.addons.l10n_lu_ecdf_annual_accounts.tests.test_base_alignment import TestBaseAlignment
from odoo.addons.l10n_lu_ecdf_base.services.ecdf import validate_official_v2
assert env.cr.dbname=='eisledger_annual_f077ef0y_upgrade'
root=Path('/tmp/alignment-packages');assert not root.exists()
env['ir.config_parameter'].sudo().set_param('report.url','http://127.0.0.1:8069')
env['ir.config_parameter'].sudo().set_param('web.base.url','http://127.0.0.1:8069')
def export(label,version,pdfs,checks):
    assert not validate_official_v2(version.xml_content)
    assert hashlib.sha256(version.xml_content.encode()).hexdigest()==version.xml_sha256
    assert hashlib.sha256(version.snapshot_json.encode()).hexdigest()==version.snapshot_sha256
    files={'xml_content.xml':version.xml_content.encode(),'snapshot_json.json':version.snapshot_json.encode(),'validation_report.json':version.validation_report.encode(),**pdfs}
    folder=root/label;folder.mkdir(parents=True)
    manifest={'synthetic_only':True,'version_id':version.id,'source_model':version.source_model,'source_id':version.source_id,'company_id':version.company_id.id,'checks':checks,'files':{}}
    for name,data in files.items():
        if name.endswith('.pdf'):assert data.startswith(b'%PDF-')
        (folder/name).write_bytes(data)
        manifest['files'][name]={'sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data)}
    (folder/'manifest.json').write_text(json.dumps(manifest,sort_keys=True,indent=2)+'\n')
    env.cr.commit()
    print('ALIGNMENT_PACKAGE',label,version.id,json.dumps(checks),flush=True)

# Native invoice line rounding creates a supplied VAT amount the adapter must
# preserve, even when applying a rate to the aggregate base would differ.
case=ordinary_invoice_case(env,2024);local=case['env'];sale=case['sale'];credit=case['credit']
revenue=sale.invoice_line_ids.filtered(lambda line:line.display_type=='product').account_id
rounded=local['account.move'].create({'move_type':'out_invoice','partner_id':sale.partner_id.id,'date':'2024-02-22','invoice_date':'2024-02-22','invoice_line_ids':[(0,0,{'name':'SYNTHETIC native per-line rounding','quantity':1,'price_unit':amount,'account_id':revenue.id,'tax_ids':[(6,0,case['taxes']['sale']['record'].ids)]}) for amount in (33.33,33.33,33.34)]})
rounded.action_post()
expected_base=Decimal(str(sale.amount_untaxed))-Decimal(str(credit.amount_untaxed))+Decimal(str(rounded.amount_untaxed))
expected_tax=Decimal(str(sale.amount_tax))-Decimal(str(credit.amount_tax))+Decimal(str(rounded.amount_tax))
for declaration in case['declarations']:
    old=declaration.filing_version_id;old_bytes=(old.xml_content,old.snapshot_json)
    declaration.action_generate_xml();declaration.action_validate_xml()
    version=declaration.filing_version_id; snapshot=json.loads(version.snapshot_json)
    assert Decimal(snapshot['fields']['701'])==expected_base
    assert Decimal(snapshot['fields']['702'])==expected_tax
    assert snapshot['tax_recalculated'] is False
    assert old!=version and (old.xml_content,old.snapshot_json)==old_bytes
    env.cr.commit();declaration.action_generate_pdf()
    pdf=base64.b64decode(version.pdf_file);assert hashlib.sha256(pdf).hexdigest()==version.pdf_sha256
    export('periodic-'+declaration.filing_frequency,version,{'review.pdf':pdf}, {'native_invoice_amount_tax':str(rounded.amount_tax),'native_invoice_amount_untaxed':str(rounded.amount_untaxed),'expected_701':str(expected_base),'expected_702':str(expected_tax),'prior_version_preserved':old.id})

# Reuse the posted multi-year fixture; all accounting source records are Odoo
# entries, with explicit presentation facts rather than invented closing moves.
local,record,entry,bank,revenue,unaffected,retained,prior,current=TestBaseAlignment._case(SimpleNamespace(env=env))
receivable=local['account.account'].create({'name':'SYNTHETIC receivable after one year','code':'4021','account_type':'asset_non_current','company_id':local.company.id})
entry('2024-07-01',receivable,bank,50)
original_count=local['account.move'].search_count([])
def yearend(label):
    record.action_prepare_xml_package();version=record.filing_version_id
    snapshot=json.loads(version.snapshot_json)
    assert Decimal(snapshot['forms']['CA_COMPPABR']['669'])==-sum(Decimal(str(line.balance)) for line in current.line_ids if line.account_id==revenue)
    assert Decimal(snapshot['forms']['CA_BILANABR']['205'])==50
    assert Decimal(snapshot['forms']['CA_BILANABR']['203'])==0
    env.cr.commit();record.action_generate_pdfs()
    assert record.filing_version_id==version
    pdfs={}
    for section,artifact in version.annual_statement_pdfs.items():
        payload=base64.b64decode(artifact['data'])
        assert hashlib.sha256(payload).hexdigest()==artifact['sha256']
        assert base64.b64decode(record[section+'_pdf'])==payload
        pdfs[section+'.pdf']=payload
    assert set(pdfs)=={'pcn.pdf','balance.pdf','pnl.pdf'}
    cached=dict(version.annual_statement_pdfs)
    version.action_generate_annual_statement_pdfs();assert version.annual_statement_pdfs==cached
    export(label,version,pdfs,{'current_pnl_from_odoo':snapshot['forms']['CA_COMPPABR']['669'],'noncurrent_receivable_205':'50.00','current_receivable_203':'0.00','cache_reused':True,'no_exporter_ledger_writes':True})
    return version
first=yearend('yearend-unallocated')
assert local['account.move'].search_count([])==original_count
allocation=entry('2024-01-15',unaffected,retained,100)
evidence={str(allocation.id):{'kind':'allocation','purpose':'Synthetic prior-year allocation','period_start':'2023-01-01','period_end':'2023-12-31','reference':'synthetic company facts'}}
record.earnings_evidence_json=json.dumps(evidence)
second=yearend('yearend-prior-allocated')
assert first.exists() and second!=first
close=entry('2024-12-31',revenue,unaffected,100)
try:record.action_prepare_xml_package()
except UserError as exc:assert 'closing entries' in str(exc)
else:raise AssertionError('unevidenced closing accepted')
evidence[str(close.id)]={'kind':'closing','purpose':'Synthetic full-year closing','period_start':'2024-01-01','period_end':'2024-12-31','reference':'synthetic company facts'}
record.write({'closing_move_ids':[(6,0,close.ids)],'earnings_evidence_json':json.dumps(evidence)})
third=yearend('yearend-evidenced-closing')
assert json.loads(third.snapshot_json)['forms']==json.loads(second.snapshot_json)['forms']
assert close.state=='posted' and local['account.move'].search_count([])==original_count+2
print('ALIGNMENT_PACKAGES_PASSED',flush=True)
