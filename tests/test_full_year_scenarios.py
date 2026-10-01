"""Fixture contracts only: no Docker, network, live Odoo or paid jobs."""
import base64
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import types

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'acceptance'))
from year_scenarios.catalog import NAMES, build
from year_scenarios.render import pdf, scan
from year_scenarios.suite import envelope, execute, validate_spec, verify_pack
from year_scenarios import suite


@pytest.fixture(autouse=True)
def isolate_execution_helpers(monkeypatch):
    monkeypatch.setattr(suite,'capability_snapshot',lambda tenant:{'test':True})
    import parallel_stress
    import threading
    tenant='tnt_'+'a'*20
    monkeypatch.setattr(parallel_stress,'provision',lambda *args:
                        {'id':tenant,'database':'acct_'+tenant})
    class Observer:
        def __init__(self,*args):
            self.stop=threading.Event();self.thread=threading.Thread(target=lambda:None)
            self.errors=set();self.max_running=1
            self.seen={f'job_{i}' for i in range(8)}
    monkeypatch.setattr(parallel_stress,'Observer',Observer)
    monkeypatch.setattr(parallel_stress,'rows',lambda *args:[])
    monkeypatch.setattr(parallel_stress,'scoped_python',lambda *args,**kwargs:
                        pytest.fail('Offline test attempted a live helper'))


@pytest.mark.parametrize('name',list(NAMES))
def test_business_documents_have_full_year_and_resolvable_relationships(name):
    spec=build(name);validate_spec(spec)
    assert {i['date'][5:7] for i in spec['invoices'] if i['date'].startswith('2025')} == {f'{m:02}' for m in range(1,13)}
    assert {e['date'][5:7] for e in spec['cash'] if e['date'].startswith('2025')} == {f'{m:02}' for m in range(1,13)}
    assert spec['stages'][3]['files']
    assert 'LATE-CREDIT.pdf' not in {f for stage in spec['stages'][:7] for f in stage['files']}
    assert 'LATE-CREDIT.pdf' in spec['stages'][7]['files']
    assert 'B-01.pdf' in spec['stages'][1]['files'] and 'B-01.pdf' in spec['stages'][4]['files']


def test_reject_implicit_currency_conversion_and_dangling_references():
    spec=build('international');bad=copy.deepcopy(spec)
    next(e for e in bad['cash'] if isinstance(e['amount'],dict))['currency']='USD'
    with pytest.raises(ValueError,match='FX'):validate_spec(bad)
    bad=copy.deepcopy(spec)
    next(e for e in bad['cash'] if isinstance(e['amount'],dict))['amount']['invoices']=['missing']
    with pytest.raises(ValueError,match='absent'):validate_spec(bad)


@pytest.fixture
def pack(tmp_path):
    (tmp_path/'documents').mkdir()
    data=pdf('Source invoice',['Invoice reference ORIGINAL; gross EUR 117.00'])
    (tmp_path/'documents'/'invoice.pdf').write_bytes(data)
    stages=[{'key':str(i),'text':'Client facts','files':['invoice.pdf']} for i in range(8)]
    manifest={'status':'ready','scenario':'consulting','company':'Synthetic company','stages':stages,
              'files':{'invoice.pdf':{'sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data)}}}
    (tmp_path/'manifest.json').write_text(json.dumps(manifest))
    return tmp_path,manifest


def test_frozen_pack_rejects_tampering_before_execution(pack):
    root,_=pack;verify_pack(root)
    with (root/'documents'/'invoice.pdf').open('ab') as f:f.write(b'changed')
    with pytest.raises(ValueError,match='changed'):verify_pack(root)


def test_private_files_and_paths_cannot_be_attached(pack):
    root,manifest=pack
    manifest['files']['../private-oracle.json']=manifest['files'].pop('invoice.pdf')
    (root/'manifest.json').write_text(json.dumps(manifest))
    with pytest.raises(ValueError,match='Unsafe'):verify_pack(root)


def test_stages_keep_identical_duplicate_bytes_and_threading(pack):
    root,manifest=pack
    first=envelope(manifest,root,'abc',1)
    duplicate=envelope(manifest,root,'abc',4,'<reply@example.invalid>')
    assert first['from']==duplicate['from']
    assert first['message_id']!=duplicate['message_id']
    assert first['attachments']==duplicate['attachments']
    assert base64.b64decode(first['attachments'][0]['content_base64'])==(root/'documents'/'invoice.pdf').read_bytes()
    assert duplicate['in_reply_to']=='<reply@example.invalid>'
    assert duplicate['references']==['<reply@example.invalid>']


def test_execution_gate_and_exact_budget_precede_integrations(tmp_path,monkeypatch):
    monkeypatch.delenv('EISLEDGER_RUN_HTTP_ACCEPTANCE',raising=False)
    with pytest.raises(ValueError,match='Execution requires'):execute(tmp_path,['consulting'],8)
    monkeypatch.setenv('EISLEDGER_RUN_HTTP_ACCEPTANCE','1')
    with pytest.raises(ValueError,match='budget'):execute(tmp_path,['consulting'],7)


def test_multilingual_pdf_paginates_without_losing_last_record(tmp_path):
    source=tmp_path/'source.pdf'
    source.write_bytes(pdf('FACTURE — S.à r.l.', ['Échéance: 28 décembre 2025']+[f'Bank record {i}' for i in range(95)]+['LAST-RECORD']))
    text=subprocess.run(['pdftotext',str(source),'-'],check=True,capture_output=True,text=True).stdout
    assert 'Échéance' in text and 'LAST-RECORD' in text and '3/3' in text.replace(' ', '')
    assert text.count('TEST / SIMULATION')==3


def test_scan_is_image_only_pdf(tmp_path):
    data=scan(pdf('INVOICE',['Reference SCAN-1','Gross EUR 117.00']))
    source=tmp_path/'scan.pdf';source.write_bytes(data)
    text=subprocess.run(['pdftotext',str(source),'-'],check=True,capture_output=True,text=True).stdout
    assert not text.strip()
    assert b'/Subtype /Image' in data


def test_ambiguous_submission_stops_without_retry(pack,monkeypatch):
    root,_=pack
    campaign=root/'campaign';campaign.mkdir();(campaign/'consulting').mkdir()
    import shutil
    shutil.copytree(root/'documents',campaign/'consulting'/'documents')
    shutil.copy(root/'manifest.json',campaign/'consulting'/'manifest.json')
    calls=[]
    def http(path,payload=None):
        calls.append(path);raise TimeoutError('Unknown intake outcome')
    monkeypatch.setenv('EISLEDGER_RUN_HTTP_ACCEPTANCE','1')
    monkeypatch.setattr(suite,'integrations',lambda:(lambda:{'agent_image':'test'},http))
    execute(campaign,['consulting'],8)
    assert calls==['/v1/mock-mail/inbound']
    report=json.loads(next(campaign.glob('execution-*/report.json')).read_text())
    assert report['status']=='failed_requires_inspection'
    assert report['scenarios']['consulting']['steps'][0]['status']=='sending'


def test_successful_jobs_without_artifacts_cannot_pass(pack,monkeypatch):
    root,_=pack
    import shutil
    campaign=root/'campaign';campaign.mkdir();(campaign/'consulting').mkdir()
    shutil.copytree(root/'documents',campaign/'consulting'/'documents')
    shutil.copy(root/'manifest.json',campaign/'consulting'/'manifest.json')
    jobs={};replies=[];tenant='tnt_'+'a'*20
    def http(path,payload=None):
        if path.endswith('/outbox'):return replies
        message=payload['message_id'];created=message not in jobs
        if created:
            job={'id':f'job_{len(jobs)}','tenant_id':tenant,'status':'succeeded'}
            jobs[message]=job;replies.append({'job_id':job['id'],'external_message_id':f'<reply-{job["id"]}@example.invalid>'})
        return {'created':created,'job':jobs[message]}
    monkeypatch.setenv('EISLEDGER_RUN_HTTP_ACCEPTANCE','1')
    monkeypatch.setattr(suite,'integrations',lambda:(lambda:{'agent_image':'test'},http))
    monkeypatch.setattr(suite,'ledger_snapshot',lambda tenant:{'moves':[]})
    monkeypatch.setattr(suite,'source_observations',lambda expected,ledger:{})
    (campaign/'consulting'/'private-expectations.json').write_text('{}')
    monkeypatch.setitem(sys.modules,'proactive_vault',types.SimpleNamespace(inspect_vault=lambda tenant:{'downloads':[],'cases':[]}))
    execute(campaign,['consulting'],8)
    assert len(jobs)==8
    report=json.loads(next(campaign.glob('execution-*/report.json')).read_text())
    assert report['status']=='generation_gate_failed'
    assert all(step['message_idempotency'] for step in report['scenarios']['consulting']['steps'])


def test_source_observation_does_not_accept_duplicate_or_mismatched_invoice():
    expected={'invoices':{'S1':{'amount_untaxed':100.0,'amount_tax':17.0,'amount_total':117.0,
        'source':{'date':'2025-01-01','currency':'EUR'}}},'bank':[]}
    move={'id':1,'ref':'S1','move_type':'out_invoice','amount_untaxed':100.0,'amount_tax':17.0,
          'amount_total':117.0,'invoice_date':'2025-01-01','currency_id':[1,'EUR']}
    ledger={'moves':[move],'bank':[]}
    assert suite.source_observations(expected,ledger)['invoices']['S1']['status']=='source_fields_match'
    move['amount_total']=118.0
    assert suite.source_observations(expected,ledger)['invoices']['S1']['status']=='source_field_mismatch'
    ledger['moves'].append(dict(move,id=2))
    assert suite.source_observations(expected,ledger)['invoices']['S1']['status']=='needs_semantic_review'


def test_payroll_requires_computed_payslips_not_only_employee_records():
    expected={'payroll_periods':[{'employee':'Alice Weber','date_from':'2025-01-01','date_to':'2025-01-31'}]}
    payslip={'employee_id':[1,'Alice Weber'],'date_from':'2025-01-01','date_to':'2025-01-31','state':'draft','line_ids':[]}
    assert not suite.payroll_observations(expected,{'payslips':[payslip]})[0]['computed_payslip']
    payslip['line_ids']=[12,13]
    assert suite.payroll_observations(expected,{'payslips':[payslip]})[0]['computed_payslip']
    payslip['state']='cancel'
    assert not suite.payroll_observations(expected,{'payslips':[payslip]})[0]['computed_payslip']


def test_lending_has_separate_principal_interest_and_lender_confirmation():
    spec=build('lending')
    assert {'PRIVATE-DRAWDOWN','PRIVATE-PRINCIPAL-1','PRIVATE-INTEREST-3','PRIVATE-Q4-PAID'}<={e['id'] for e in spec['cash']}
    assert 'lender-confirmation.pdf' in spec['stages'][6]['files']
    assert 'loan-amendment.pdf' in spec['stages'][7]['files']
    assert 'loan_drawdown_not_revenue_or_equity' in spec['checks']
