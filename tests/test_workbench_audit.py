"""Provenance/coverage boundaries, no ledger/math/model/network invocation."""
import hashlib
import json
import sys
import pytest
from eisledger.workbench_audit import source_audit,facts_projection


def prepared(tmp_path):
    workspace=tmp_path/'workspace';(workspace/'inbox').mkdir(parents=True);(workspace/'internal').mkdir()
    job=tmp_path/'job';job.mkdir()
    raw=b'%PDF-exact-untrusted-source';(workspace/'inbox/source.pdf').write_bytes(raw)
    sha=hashlib.sha256(raw).hexdigest()
    (job/'document-extraction.json').write_text(json.dumps({'attachments':[{'source_path':'inbox/source.pdf','sha256':sha,
        'page_count':3,'status':'partial','warnings':['One source page requires review']}]}))
    (job/'job.json').write_text(json.dumps({'message':{'message_id':'<retained-id>'},'preparation_context':{'current_date':'2026-10-01'}}))
    receipt={'receipts':[{'key':'source:post','state':'verified','request_sha256':'b'*64,
        'sources':[{'reference':'inbox/source.pdf','sha256':sha}],
        'readbacks':[{'model':'account.move','records':[{'id':17,'ref':'00-ÉT.001/25','state':'posted'}]}]}]}
    (workspace/'internal/receipt.json').write_text(json.dumps(receipt))
    plan={'documents':[{'source_id':1,'archive_path':'archive/needs_review/unknown/source.pdf','disposition':'unresolved page; unaffected supported source work retained',
        'facts':{'document_number':'00-ÉT.001/25','alternatives':['EUR 50','EUR 80']},'reviewed_pages':[1],'unreadable_pages':[3],
        'native_receipts':[{'path':'internal/receipt.json','key':'source:post'}]}],
        'checks':{'source_scope':'One precise unresolved page; no automatic complete-review claim'},
        'exceptions':[{'owner':'client','reference':'00-ÉT.001/25','reason':'Which mutually exclusive fee applies?','alternatives':['EUR 50','EUR 80']}],
        'scope_assessment':{'supported':'Selected native posting verified'},'review_limits':{'expert_review':'not performed'}}
    return job,workspace,plan,receipt


def test_audit_preserves_source_native_hashes_exact_originals_and_actual_coverage(tmp_path):
    job,workspace,plan,receipt=prepared(tmp_path)
    first=source_audit(plan,job,workspace,'internal/audit-v1.json')
    data=json.loads((workspace/first['audit']['path']).read_text());doc=data['documents'][0]
    assert data['source_message_id']=='<retained-id>' and data['clock']['current_date']=='2026-10-01'
    assert doc['reviewed_pages']==[1] and doc['unreviewed_pages']==[2] and doc['unreadable_pages']==[3]
    assert doc['facts']['document_number']=='00-ÉT.001/25' and doc['warnings']
    assert doc['native_receipts'][0]['readback_records']==[{'model':'account.move','ids':[17]}]
    ref=doc['native_receipts'][0]['evidence']
    assert hashlib.sha256((workspace/ref['path']).read_bytes()).hexdigest()==ref['sha256']
    assert json.loads((workspace/ref['path']).read_text())['receipts'][0]['readbacks']==receipt['receipts'][0]['readbacks']
    assert (workspace/doc['archive_path']).read_bytes()==(workspace/doc['source_path']).read_bytes()
    assert data['exceptions'][0]['owner']=='client' and data['external_authority'] is False
    # A new checkpoint retains prior evidence and reuses exact archived originals.
    source_audit(plan,job,workspace,'internal/audit-v2.json')
    assert (workspace/'internal/audit-v1.json').read_text()==json.dumps(data,indent=2,ensure_ascii=False)+'\n'


def test_delegated_page_review_is_hash_bound_and_distinct_from_sol_views(tmp_path, monkeypatch):
    job, workspace, plan, _ = prepared(tmp_path)
    manifest = json.loads((job/'document-extraction.json').read_text())
    row = manifest['attachments'][0]
    image = job/'page.jpg'; image.write_bytes(b'original page image')
    row.update(page_count=1, page_images=[str(image)], status='processed')
    (job/'document-extraction.json').write_text(json.dumps(manifest))
    folder=workspace/'internal/jev-specialists/test';folder.mkdir(parents=True)
    image_sha=hashlib.sha256(image.read_bytes()).hexdigest()
    result={'items':[{'source':'inbox/source.pdf','extraction':{'complete':True,'issues':[],
        'pages':[1],'structureModel':'test-visual-model'}}]}
    path=folder/'result.json';path.write_text(json.dumps(result))
    (folder/'request.json').write_text(json.dumps({'tool':'invoice','documents':[{'sourceSha256':row['sha256'],
        'sourcePath':'inbox/source.pdf','extraction':{'images':[{'sha256':image_sha}]}}]}))
    invocation=folder/'extraction/attempt-test';invocation.mkdir(parents=True)
    (invocation/'input.json').write_text(json.dumps({'model':'test-visual-model','pages':[{'sha256':image_sha}]}))
    selection={'path':str(path.relative_to(workspace)), 'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
    plan['documents'][0].update(reviewed_pages=[],unreadable_pages=[],specialist_review=selection,
                               facts={'delegated':{'$specialist_facts':selection}})
    with pytest.raises(ValueError,match='trusted tool profile'):
        source_audit(plan,job,workspace,'internal/no-profile.json')
    monkeypatch.setenv('EISLEDGER_SPECIALIST_TOOLS','1')
    saved=source_audit(plan,job,workspace,'internal/delegated.json')
    document=json.loads((workspace/saved['audit']['path']).read_text())['documents'][0]
    assert document['reviewed_pages']==[] and document['unreviewed_pages']==[]
    assert document['specialist_review']['reviewed_pages']==[1]
    assert document['specialist_review']['personal_operator_review'] is False
    assert document['specialist_review']['expert_review'] is False
    assert document['facts']['delegated']['items'][0]['extraction']==result['items'][0]['extraction']
    assert document['facts']['delegated']['source_evidence']['sha256']==row['sha256']
    assert document['facts']['delegated']['specialist_review']['personal_operator_review'] is False
    image.write_bytes(b'changed page')
    with pytest.raises(ValueError,match='page hashes differ'):
        source_audit(plan,job,workspace,'internal/changed-image.json')


@pytest.mark.parametrize('failure',['blocked_receipt','wrong_source','missing_doc','invalid_page','overlap'])
def test_failed_source_or_receipt_preflight_archives_nothing_and_does_no_rpc(tmp_path,failure):
    job,workspace,plan,receipt=prepared(tmp_path)
    if failure=='blocked_receipt':receipt['receipts'][0]['state']='blocked'
    if failure=='wrong_source':receipt['receipts'][0]['sources'][0]['sha256']='c'*64
    if failure=='missing_doc':plan['documents']=[]
    if failure=='invalid_page':plan['documents'][0]['reviewed_pages']=[4]
    if failure=='overlap':plan['documents'][0]['reviewed_pages']=[3]
    (workspace/'internal/receipt.json').write_text(json.dumps(receipt))
    with pytest.raises(ValueError):source_audit(plan,job,workspace,'internal/audit.json')
    assert not (workspace/'archive').exists() and not (workspace/'internal/audit.json').exists()


def test_archive_conflicting_bytes_and_symlinks_never_overwrite_existing_evidence(tmp_path):
    job,workspace,plan,_=prepared(tmp_path)
    source_audit(plan,job,workspace,'internal/audit-v1.json')
    path=workspace/plan['documents'][0]['archive_path'];path.write_bytes(b'pre-existing conflicting artifact')
    with pytest.raises(ValueError):source_audit(plan,job,workspace,'internal/audit-v2.json')
    assert path.read_bytes()==b'pre-existing conflicting artifact'
    path.unlink();path.symlink_to(workspace/'inbox/source.pdf')
    with pytest.raises(ValueError,match='Symlink'):source_audit(plan,job,workspace,'internal/audit-v3.json')


def test_bounded_facts_keep_owner_reason_and_exact_selection_of_large_inputs(tmp_path):
    job,workspace,plan,_=prepared(tmp_path)
    plan['documents'][0]['facts']['lines']=[{'identifier':'000123','printed_value':'54,30'} for _ in range(300)]
    source_audit(plan,job,workspace,'internal/audit.json')
    projected=facts_projection(workspace,'internal/audit.json',1,0)
    assert projected['documents'][0]['facts']['lines']['count']==300
    assert projected['exceptions'][0]['owner']=='client' and projected['exceptions'][0]['reason']
    selected=facts_projection(workspace,'internal/audit.json',fields=['/documents/0/facts/lines/299/identifier'])
    assert selected['selected']=={'/documents/0/facts/lines/299/identifier':'000123'}
    with pytest.raises(ValueError,match='absent'):
        facts_projection(workspace,'internal/audit.json',fields=['/documents/1'])


def test_explicit_preview_acknowledgment_retains_unseen_pages_and_native_errors(tmp_path):
    job,workspace,plan,_=prepared(tmp_path)
    (workspace/'internal/preview-1.png').write_bytes(b'Actual rendered preview fixture')
    report={'version_id':9,'scope':{'period_start':'2025-01-01','period_end':'2025-03-31'},
        'pdfs':[{'path':'reports/native-review.pdf','pages':[{'page':1},{'page':2},{'page':3}],
            'visual_previews':[{'path':'internal/preview-1.png','page':1}],
            'field_errors':[{'field':'001','message':'native mismatch retained'}],'metadata_errors':[],'flagged_pages':[2]}]}
    inspection={'reports':[report],'mechanical_checks_passed':False}
    (workspace/'internal/inspection.json').write_text(json.dumps(inspection))
    plan['review_limits']={'preview_review':{'inspection':'internal/inspection.json','all_supplied_previews':True,
        'findings':'Only page 1 visually reviewed; financial mismatch needs investigation.','exceptions':['Internal native mismatch, not client missing input.']}}
    result=source_audit(plan,job,workspace,'internal/review-audit.json')
    value=json.loads((workspace/result['audit']['path']).read_text())['review_limits']['preview_review']
    assert value['reviews'][0]['reviewed_pages']==[1] and value['reviews'][0]['unreviewed_pages']==[2,3]
    assert not value['mechanical_checks_passed'] and value['reviews'][0]['field_errors']==report['pdfs'][0]['field_errors']
    source_audit({},job,workspace,'internal/review-audit-v2.json',previous='internal/review-audit.json')
    (workspace/'internal/inspection.json').write_text(json.dumps({**inspection,'mechanical_checks_passed':True}))
    with pytest.raises(ValueError,match='checksum'):
        source_audit({},job,workspace,'internal/stale-review.json',previous='internal/review-audit-v2.json')
    plan['review_limits']['preview_review'].pop('all_supplied_previews')
    plan['review_limits']['preview_review']['reviewed_preview_paths']=['internal/never-rendered.png']
    with pytest.raises(ValueError,match='absent'):
        source_audit(plan,job,workspace,'internal/fake-review.json')


def test_incremental_checkpoint_preserves_facts_exceptions_and_verified_lineage(tmp_path):
    job,workspace,plan,_=prepared(tmp_path)
    source_audit(plan,job,workspace,'internal/audit-v1.json')
    update={'documents':[{'source_id':1,'facts':{'additional_source_fact':'Explicit source detail'},'reviewed_pages':[1,2]}],
            'checks':{'new_native_readback':'Verified exact source operation key'}}
    source_audit(update,job,workspace,'internal/audit-v2.json',previous='internal/audit-v1.json')
    data=json.loads((workspace/'internal/audit-v2.json').read_text())
    assert data['documents'][0]['facts']=={**plan['documents'][0]['facts'],'additional_source_fact':'Explicit source detail'}
    assert data['exceptions']==plan['exceptions'] and data['documents'][0]['unreadable_pages']==[3]
    prior=data['checks']['previous_checkpoint']
    assert hashlib.sha256((workspace/prior['path']).read_bytes()).hexdigest()==prior['sha256']
    (job/'job.json').write_text('{"message":{"message_id":"<different-intake>"}}')
    with pytest.raises(ValueError,match='different intake'):
        source_audit(update,job,workspace,'internal/new-intake.json',previous='internal/audit-v2.json')


def test_checkpoint_refuses_changed_native_receipt_evidence(tmp_path):
    job,workspace,plan,receipt=prepared(tmp_path)
    source_audit(plan,job,workspace,'internal/audit-v1.json')
    receipt['receipts'][0]['readbacks'][0]['records'][0]['ref']='Changed after checkpoint'
    (workspace/'internal/receipt.json').write_text(json.dumps(receipt))
    with pytest.raises(ValueError,match='checksum'):
        source_audit({},job,workspace,'internal/audit-v2.json',previous='internal/audit-v1.json')


def test_exact_status_file_keeps_native_provenance_without_conversion(tmp_path):
    job,workspace,plan,value=prepared(tmp_path);native=value['receipts'][0]
    status={'operations':[{'id':3,**{k:native[k] for k in ['key','state','request_sha256']},'receipt':native}]}
    path=workspace/'internal/receipt.json';path.write_text(json.dumps(status))
    source_audit(plan,job,workspace,'internal/status-audit.json')
    audit=json.loads((workspace/'internal/status-audit.json').read_text())
    selected=audit['documents'][0]['native_receipts'][0]
    assert selected['evidence']['sha256']==hashlib.sha256(path.read_bytes()).hexdigest()
    assert selected['readback_records']==[{'model':'account.move','ids':[17]}]


def test_cli_source_audit_delta_and_exact_facts_require_no_ledger_connection(tmp_path,monkeypatch,capsys):
    from eisledger import odoo_cli
    job,workspace,plan,_=prepared(tmp_path)
    monkeypatch.setenv('EISLEDGER_JOB_DIR',str(job))
    monkeypatch.setenv('EISLEDGER_WORKSPACE',str(workspace))
    def forbidden():
        pytest.fail('Local audit/facts must not instantiate the ledger client')
    monkeypatch.setattr(odoo_cli,'_recorded_client',forbidden)
    plan_path=workspace/'internal/decisions.json'
    plan_path.write_text(json.dumps(plan))
    monkeypatch.setattr(sys,'argv',['eisledger-odoo','source-audit',str(plan_path),'--output','internal/audit-v1.json'])
    odoo_cli.main();assert json.loads(capsys.readouterr().out)['documents']==1
    data=json.loads((workspace/'internal/audit-v1.json').read_text())
    assert data['operator_selection']=={'path':'internal/decisions.json','sha256':hashlib.sha256(plan_path.read_bytes()).hexdigest()}
    delta=workspace/'internal/delta.json';delta.write_text(json.dumps({'checks':{'new':'Explicit Sol review'}}))
    monkeypatch.setattr(sys,'argv',['eisledger-odoo','source-audit',str(delta),'--previous','internal/audit-v1.json','--output','internal/audit-v2.json'])
    odoo_cli.main();capsys.readouterr()
    monkeypatch.setattr(sys,'argv',['eisledger-odoo','inspect','--facts','internal/audit-v2.json','--field','/documents/0/facts/alternatives'])
    odoo_cli.main();value=json.loads(capsys.readouterr().out)
    assert value['selected']=={'/documents/0/facts/alternatives':['EUR 50','EUR 80']}
    monkeypatch.setattr(sys,'argv',['eisledger-odoo','inspect','--facts','internal/audit-v2.json','--source','1'])
    with pytest.raises(SystemExit):odoo_cli.main()


def test_exact_fact_selections_retain_source_and_native_values_without_transcription(tmp_path):
    from eisledger.source_identifiers import snapshot_sources,save_catalog
    job,workspace,plan,_=prepared(tmp_path)
    extraction=job/'document-extraction';extraction.mkdir()
    (extraction/'exact.txt').write_text('Source number: 00-ÉT.001/25\nTwo mutually exclusive source fees: EUR 50 or EUR 80\n')
    manifest_path=job/'document-extraction.json';manifest=json.loads(manifest_path.read_text())
    manifest['attachments'][0]['embedded_text_path']='exact.txt';manifest_path.write_text(json.dumps(manifest))
    save_catalog(snapshot_sources(manifest_path,workspace),job)
    plan['documents'][0]['facts']={'selected_source':{'$source_excerpt':{'text':'s1-embedded','first':1,'count':2}},
        'selected_native':{'$native_fields':{'key':'source:post','model':'account.move','fields':['ref','state']}},
        'treatment':'Explicit Sol treatment; both alternatives stay unresolved'}
    source_audit(plan,job,workspace,'internal/selected-facts.json')
    value=json.loads((workspace/'internal/selected-facts.json').read_text())['documents'][0]['facts']
    assert value['selected_source']['lines'][1]['text']=='Two mutually exclusive source fees: EUR 50 or EUR 80'
    assert value['selected_native']['records']==[{'id':17,'ref':'00-ÉT.001/25','state':'posted'}]
    assert value['treatment']==plan['documents'][0]['facts']['treatment']
    plan['documents'][0]['facts']['selected_native']['$native_fields']['key']='unlinked:wrong-key'
    with pytest.raises(ValueError,match='source-linked'):
        source_audit(plan,job,workspace,'internal/wrong-native-facts.json')
    plan['documents'][0]['facts'].pop('selected_native')
    plan['documents'][0]['facts']['selected_source']['$source_excerpt']['count']=3
    with pytest.raises(ValueError,match='outside'):
        source_audit(plan,job,workspace,'internal/nonexistent-source-lines.json')


def template_fixture(tmp_path):
    from eisledger.source_identifiers import snapshot_sources,save_catalog
    from eisledger.workbench_audit import audit_template
    job,workspace,plan,receipt=prepared(tmp_path)
    extraction=job/'document-extraction';extraction.mkdir()
    (extraction/'exact.txt').write_text('Source number: 00-ÉT.001/25\nAmbiguous alternatives: EUR 50 or EUR 80\n')
    manifest_path=job/'document-extraction.json';manifest=json.loads(manifest_path.read_text())
    manifest['attachments'][0]['embedded_text_path']='exact.txt';manifest_path.write_text(json.dumps(manifest))
    save_catalog(snapshot_sources(manifest_path,workspace),job)
    template=audit_template(job,workspace,['internal/receipt.json'])
    (workspace/'internal/template.json').write_text(json.dumps(template))
    doc=plan['documents'][0];doc['facts']={'assessment':'Both printed alternatives retained; native source links inspected; unread page remains explicit.'}
    doc.pop('native_receipts');doc.pop('unreadable_pages')
    return job,workspace,plan,receipt,template


def test_template_retains_unassessed_inventory_then_explicit_all_source_judgments(tmp_path):
    from eisledger.workbench_audit import template_plan
    job,workspace,decisions,receipt,template=template_fixture(tmp_path)
    doc=template['plan']['documents'][0]
    assert doc['disposition']=='needs_review' and doc['archive_path'] is None and doc['reviewed_pages']==[]
    assert doc['native_receipts']==[{'path':'internal/receipt.json','key':'source:post'}]
    assert not (workspace/'archive').exists()
    plan=template_plan(decisions,'internal/template.json',job,workspace)
    result=source_audit(plan,job,workspace,'internal/complete.json')
    value=json.loads((workspace/result['audit']['path']).read_text());facts=value['documents'][0]['facts']
    assert facts['retained_source_text']['lines'][1]['text']=='Ambiguous alternatives: EUR 50 or EUR 80'
    assert facts['assessment']==decisions['documents'][0]['facts']['assessment']
    assert value['documents'][0]['reviewed_pages']==[1] and value['documents'][0]['unreviewed_pages']==[2,3]
    assert value['exceptions']==decisions['exceptions'] and value['external_authority'] is False


@pytest.mark.parametrize('failure',['missing_source','missing_assessment','stale_intake','changed_receipt','changed_source'])
def test_template_missing_judgments_or_stale_proof_cannot_archive(tmp_path,failure):
    from eisledger.workbench_audit import template_plan
    job,workspace,decisions,receipt,template=template_fixture(tmp_path)
    if failure=='missing_source':decisions['documents']=[]
    if failure=='missing_assessment':decisions['documents'][0]['facts']={}
    if failure=='stale_intake':
        value=json.loads((job/'job.json').read_text());value['message']['message_id']='<other>'; (job/'job.json').write_text(json.dumps(value))
    if failure=='changed_receipt':(workspace/'internal/receipt.json').write_text('{}')
    if failure=='changed_source':(workspace/'inbox/source.pdf').write_bytes(b'changed')
    with pytest.raises(ValueError):
        plan=template_plan(decisions,'internal/template.json',job,workspace)
        source_audit(plan,job,workspace,'internal/complete.json')
    assert not (workspace/'archive').exists()


def test_template_cli_generation_and_compact_composition_use_no_rpc(tmp_path,monkeypatch,capsys):
    from eisledger import odoo_cli
    job,workspace,decisions,_,_=template_fixture(tmp_path)
    monkeypatch.chdir(workspace)
    monkeypatch.setenv('EISLEDGER_JOB_DIR',str(job));monkeypatch.setenv('EISLEDGER_WORKSPACE',str(workspace))
    monkeypatch.setattr(odoo_cli,'_client',lambda:pytest.fail('Audit templates never authenticate or call Odoo'))
    monkeypatch.setattr(sys,'argv',['eisledger-odoo','source-audit','--template','--receipts','internal/receipt.json','--output','internal/cli-template.json'])
    odoo_cli.main();assert json.loads(capsys.readouterr().out)['documents']==1
    (workspace/'internal/decisions.json').write_text(json.dumps(decisions))
    monkeypatch.setattr(sys,'argv',['eisledger-odoo','source-audit','internal/decisions.json','--template-file','internal/cli-template.json','--output','internal/cli-audit.json'])
    odoo_cli.main();assert json.loads(capsys.readouterr().out)['source_native_receipts']==1
