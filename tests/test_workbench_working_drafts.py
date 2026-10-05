"""Provisional artifact checks on temporary evidence; no Odoo or calculations."""
from copy import deepcopy
import hashlib
import json
import shutil
import sys

import pytest

from eisledger import odoo_cli
from eisledger.workbench_working_drafts import working_draft_check


def pdf():
    # Minimal real PDF: byte offsets are document serialization, not accounting.
    objects = [b'<< /Type /Catalog /Pages 2 0 R >>', b'<< /Type /Pages /Count 1 /Kids [3 0 R] >>',
               b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 100 100] >>']
    raw = bytearray(b'%PDF-1.4\n'); offsets = []
    for index, obj in enumerate(objects, 1):
        offsets.append(len(raw)); raw.extend(f'{index} 0 obj\n'.encode() + obj + b'\nendobj\n')
    start = len(raw); raw.extend(b'xref\n0 4\n0000000000 65535 f \n')
    for offset in offsets: raw.extend(f'{offset:010d} 00000 n \n'.encode())
    raw.extend(f'trailer << /Size 4 /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n'.encode())
    return bytes(raw)


def fixture(root):
    (root / 'internal').mkdir(); (root / 'reports').mkdir()
    scope = {'period_start':'2026-01-01','period_end':'2026-03-31','filing_frequency':'quarterly'}
    snapshot = {'kind':'vat','scope':scope,'filing_ready':False,'company':'Test Company','currency':'EUR',
                'basis':'Native partial draft','coverage':'posted_ledger_only','completeness':'unassessed','as_of':'2026-10-05',
                'rows':[{'code':'001','current':'0.00','previous':'0.00','label':'Native field'}]}
    paths = [root / 'reports/snapshot.json', root / 'reports/draft.pdf']
    paths[0].write_text(json.dumps(snapshot)); paths[1].write_bytes(pdf())
    artifacts = [{'path':str(p),'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'provisional':True,
                  'odoo_model':'lu.vat.declaration','odoo_id':7} for p in paths]
    report = {'kind':'vat','model':'lu.vat.declaration','record_id':7,'scope':scope,
              'working_artifacts':artifacts,'working_draft':{'snapshot_sha256':artifacts[0]['sha256'],
              'pdf_sha256':artifacts[1]['sha256'],'row_count':1},'blockers':[{'reason':'Missing filing inputs'}]}
    settlement = {'reports':[report], 'export_errors':[]}
    save(root, settlement)
    return settlement


def save(root, settlement):
    (root / 'internal/settlement.json').write_text(json.dumps(settlement))


def test_real_working_pdf_and_snapshot_are_verified_without_marking_ready(tmp_path, monkeypatch, capsys):
    if not shutil.which('pdfinfo'): pytest.skip('Poppler unavailable')
    settlement = fixture(tmp_path)
    monkeypatch.setenv('EISLEDGER_WORKSPACE',str(tmp_path))
    monkeypatch.setattr(odoo_cli,'_recorded_client',lambda:pytest.fail('Draft check must not dispatch'))
    monkeypatch.setattr(sys,'argv',['eisledger-odoo','artifact-check','internal/settlement.json','--working',
                                  '--company','Test Company','--currency','EUR','--output','internal/inspection'])
    odoo_cli.main(); result=json.loads(capsys.readouterr().out)
    assert result['mechanical_checks_passed'] and not result['filing_ready']
    assert result['visual_review']=='unassessed' and result['reports'][0]['pdf_pages']==1
    evidence=json.loads((tmp_path/result['inspection']['path']).read_text())
    row=evidence['reports'][0]
    assert row['native_blockers']==settlement['reports'][0]['blockers']
    assert row['identity_checks']=={'company':'passed','currency':'passed'}
    assert row['snapshot']['row_count']==1 and len(row['files'])==2
    assert row['snapshot']['completeness']=='unassessed'
    assert hashlib.sha256((tmp_path/result['inspection']['path']).read_bytes()).hexdigest()==result['inspection']['sha256']


@pytest.mark.parametrize('change', ['hash','native_hash','scope','company','currency','rows','ready','identity','pdf','missing_pdf','symlink'])
def test_changed_or_mismatched_artifacts_remain_precise_inspection_gaps(tmp_path, change):
    settlement=fixture(tmp_path);report=settlement['reports'][0];path=tmp_path/'reports/snapshot.json'
    snapshot=json.loads(path.read_text())
    if change=='hash': path.write_text('{}')
    elif change=='native_hash': report['working_draft']['snapshot_sha256']='0'*64
    elif change=='identity': report['working_artifacts'][0]['odoo_id']=8
    elif change=='missing_pdf': report['working_artifacts'].pop()
    elif change=='rows': report['working_draft']['row_count']=2
    elif change=='symlink':
        target=tmp_path/'internal/copy.json';target.write_bytes(path.read_bytes());path.unlink();path.symlink_to(target)
    elif change=='pdf':
        target=tmp_path/'reports/draft.pdf';target.write_bytes(b'%PDF-invalid')
        sha=hashlib.sha256(target.read_bytes()).hexdigest();report['working_artifacts'][1]['sha256']=sha;report['working_draft']['pdf_sha256']=sha
    else:
        if change=='scope': snapshot['scope']={**snapshot['scope'],'period_end':'2026-06-30'}
        if change=='company': snapshot['company']='Other Company'
        if change=='currency': snapshot['currency']='USD'
        if change=='ready': snapshot['filing_ready']=True
        path.write_text(json.dumps(snapshot));sha=hashlib.sha256(path.read_bytes()).hexdigest()
        report['working_artifacts'][0]['sha256']=sha;report['working_draft']['snapshot_sha256']=sha
    save(tmp_path,settlement)
    result=working_draft_check('internal/settlement.json',tmp_path,'internal/inspection',company='Test Company',currency='EUR')
    assert not result['mechanical_checks_passed'] and result['reports'][0]['issue_count']==1
    assert not result['filing_ready'] and result['visual_review']=='unassessed'


def test_export_failure_and_absent_pdf_parser_preserve_healthy_scope_evidence(tmp_path,monkeypatch):
    from eisledger import workbench_working_drafts
    settlement=fixture(tmp_path)
    settlement['reports'].append(deepcopy(settlement['reports'][0]))
    settlement['reports'][1]['working_artifacts']=[]
    # Retain a two-scope settlement with a gap on just the second scope.
    save(tmp_path,settlement)
    result=working_draft_check('internal/settlement.json',tmp_path,'internal/second')
    assert not result['mechanical_checks_passed'] and result['reports'][1]['issue_count']==1
    if shutil.which('pdfinfo'): assert result['reports'][0]['mechanical_checks_passed']
    def unavailable(*args,**kwargs): raise FileNotFoundError('pdfinfo unavailable')
    monkeypatch.setattr(workbench_working_drafts.subprocess,'run',unavailable)
    result=working_draft_check('internal/settlement.json',tmp_path,'internal/unavailable')
    assert not result['reports'][0]['mechanical_checks_passed']
    assert 'pdfinfo unavailable' in result['reports'][0]['issues'][0]['detail']


def test_unknown_identity_stays_unassessed_and_exports_are_not_dismissed(tmp_path):
    settlement=fixture(tmp_path)
    settlement['export_errors']=[{'model':'lu.vat.declaration','record_id':7,'reason':'pdf_delivery_failed'}]
    save(tmp_path,settlement)
    result=working_draft_check('internal/settlement.json',tmp_path,'internal/inspection')
    assert not result['mechanical_checks_passed'] and result['export_error_count']==1
    full=json.loads((tmp_path/result['inspection']['path']).read_text())
    assert full['reports'][0]['identity_checks']=={'company':'unassessed','currency':'unassessed'}
    assert full['reports'][0]['export_errors']==settlement['export_errors']
