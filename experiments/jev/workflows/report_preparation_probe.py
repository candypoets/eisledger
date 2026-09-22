"""Native review/filing acceptance, exclusively in an owned disposable lab tenant."""
import argparse,base64,hashlib,importlib.util,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
spec=importlib.util.spec_from_file_location('lab',ROOT/'scripts/odoo_test_env.py');lab=importlib.util.module_from_spec(spec);spec.loader.exec_module(lab)
p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--run',required=True);a=p.parse_args()
lab.validate_run_name(a.run);env=lab.Environment(a.root);manifest=json.loads((a.root/'runs'/a.run/'tenant.json').read_text())
assert manifest['createdBy']==lab.OWNER and env.read()['tenants'][manifest['tenant']]['run']==a.run
c=env.client(manifest['tenant']);rpc=c.execute_kw
assert rpc('account.move','search_count',[[]])==0
assert rpc('ecdf.filing.version','search_count',[[]])==0, 'Use a fresh acceptance tenant'
checks=[]
def check(name,condition):
 assert condition,name
 checks.append(name)
def read(model,id,fields):return rpc(model,'read',[[id],fields])[0]
vat=rpc('lu.vat.declaration','create',[{'company_id':1,'period_start':'2025-01-01','period_end':'2025-03-31','filing_frequency':'quarterly','accounting_regime':'accrual'}])
rpc('lu.vat.declaration','action_prepare_review',[[vat]]);rpc('lu.vat.declaration','action_generate_review_pdf',[[vat]])
v=read('lu.vat.declaration',vat,['filing_version_id'])['filing_version_id'][0]
record=read('ecdf.filing.version',v,['xml_content','validation_report','pdf_file','pdf_sha256'])
pdf=base64.b64decode(record['pdf_file']);check('VAT review PDF without eCDF identifiers',pdf.startswith(b'%PDF-') and hashlib.sha256(pdf).hexdigest()==record['pdf_sha256'])
check('review has no filing XML',not record['xml_content'] and json.loads(record['validation_report'])['state']=='review_only')
try:rpc('lu.vat.declaration','action_generate_xml',[[vat]])
except Exception as e:check('XML still requires configured interface','interface' in str(e))
else:raise AssertionError('XML guard bypassed')
evidence=[{'reference':'synthetic acceptance: explicit zero staff and confirmed eligibility on empty test ledger','sha256':hashlib.sha256(b'synthetic staff=0; small eligibility=true').hexdigest()}]
annual=rpc('lu.annual.accounts','create',[{'company_id':1,'period_start':'2025-01-01','period_end':'2025-12-31','previous_period_start':'2024-01-01','previous_period_end':'2024-12-31','average_staff':0,'average_staff_confirmed':True,'small_entity_confirmed':True,'xml_source_evidence_json':json.dumps(evidence)}])
rpc('lu.annual.accounts','action_prepare_review',[[annual]]);rpc('lu.annual.accounts','action_generate_review_pdfs',[[annual]])
av=read('lu.annual.accounts',annual,['filing_version_id'])['filing_version_id'][0]
r=read('ecdf.filing.version',av,['annual_statement_pdfs','xml_content'])
check('annual review without filing XML',not r['xml_content'])
check('three annual PDFs generated',set(r['annual_statement_pdfs'])=={'pcn','balance','pnl'})
for key,artifact in r['annual_statement_pdfs'].items():
 data=base64.b64decode(artifact['data']);check(key+' PDF hash',data.startswith(b'%PDF-') and hashlib.sha256(data).hexdigest()==artifact['sha256'])
try:rpc('ecdf.filing.version','write',[[av],{'name':'overwrite'}])
except Exception as e:check('review snapshot immutable','immutable' in str(e))
else:raise AssertionError('immutable guard bypassed')
rpc('lu.annual.accounts','write',[[annual],{'average_staff_confirmed':False}])
try:rpc('lu.annual.accounts','action_prepare_review',[[annual]])
except Exception as e:check('review still requires evidenced staff','staff' in str(e))
else:raise AssertionError('staff guard bypassed')
rpc('lu.annual.accounts','write',[[annual],{'average_staff_confirmed':True}])
# Explicit synthetic transport values for the isolated acceptance fixture only.
rpc('res.company','write',[[1],{'l10n_lu_ecdf_matricule':'20210000000','l10n_lu_ecdf_file_prefix':'ABCDEF','l10n_lu_ecdf_interface':'ABCDEF'}])
rpc('lu.annual.accounts','action_prepare_xml_package',[[annual]])
filing=read('lu.annual.accounts',annual,['filing_version_id'])['filing_version_id'][0]
check('filing package gets distinct version',filing!=av and bool(read('ecdf.filing.version',filing,['xml_content'])['xml_content']))
check('prior review still retained',not read('ecdf.filing.version',av,['xml_content'])['xml_content'])
lab.save(a.root/'runs'/a.run/'report-preparation-acceptance.json',{'checks':checks,'vatId':vat,'annualId':annual,'reviewVersionId':av,'filingVersionId':filing,'mode':'native Odoo; explicit synthetic acceptance inputs; no submission'})
print(json.dumps({'passed':len(checks),'checks':checks}))
