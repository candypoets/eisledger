import hashlib
import json
import pytest
from eisledger.workbench_artifacts import (settlement_brief, compare_fields, xml_fields, pdf_fields,
    page_layout, private_path, result_scaffold, result_check, save_private, xml_comparison)
from eisledger.accounting_workbench import validate_operations


def test_preflight_rejects_failed_envelope_before_native_dispatch():
    operation = {'key': 'source:classified', 'sources': [{'reference': 'inbox/source.pdf', 'sha256': 'a'*64}],
        'steps': [{'id': 'new', 'model': 'account.move', 'method': 'create', 'args': [{}]}],
        'verify': [{'model': 'account.move', 'ids': [{'$ref': 'new'}], 'fields': ['ref'], 'expected': {'ref': 'source'}}]}
    with pytest.raises(ValueError, match='kwargs'):
        validate_operations([operation])
    operation['steps'][0]['kwargs'] = {}
    assert validate_operations([operation]) == [operation]


def test_compact_settlement_keeps_exact_native_validation_state_and_limits():
    native={'reports':[{'kind':'vat','state':'locally_schema_validated','readiness':'draft_generated_requires_review'},
        {'kind':'year_end','state':'locally_validated','blockers':[{'owner':'capability','reason':'developer XSD absent'}]}]}
    brief=settlement_brief(native)
    assert brief['reports'][0]['state']=='locally_schema_validated'
    assert brief['reports'][1]['state']=='locally_validated' and brief['reports'][1]['blockers']==native['reports'][1]['blockers']
    assert brief['external_authority'] is False


def test_export_comparison_checks_zero_fields_and_does_not_round():
    expected = {'TVA_DECT': {'01': '0.00', '02': '12.50'}}
    assert not compare_fields({'TVA_DECT': {'01': '0', '02': '12,50'}}, expected)
    assert compare_fields({'TVA_DECT': {'02': '12.50'}}, expected)[0]['field'] == '01'
    assert compare_fields({'TVA_DECT': {'01': '0', '02': '12.501'}}, expected)
    assert compare_fields({'OTHER': {'01': '0', '02': '12.50'}}, expected)


def test_xml_duplicate_and_dtd_are_explicit_errors():
    xml = b'<Root><Declaration type="FORM"><FormData><NumericField id="1">0.00</NumericField></FormData></Declaration></Root>'
    assert xml_fields(xml) == {'FORM': {'1': '0.00'}}
    with pytest.raises(ValueError, match='Duplicate'):
        xml_fields(xml.replace(b'</FormData>', b'<Choice id="1">0</Choice></FormData>'))
    with pytest.raises(ValueError, match='DTD'):
        xml_fields(b'<!DOCTYPE Root []>' + xml)


def test_xml_native_optional_zero_omission_does_not_hide_missing_nonzero():
    xml = b'<Root><Declaration type="FORM"><FormData><NumericField id="1">12,00</NumericField><Choice id="PRESENTATION">1</Choice></FormData></Declaration></Root>'
    snapshot = {'forms': {'FORM': {'1':'12.00','2':'0.00'}}}
    errors, omitted = xml_comparison(xml, snapshot)
    assert not errors and omitted == 1
    snapshot['forms']['FORM']['2'] = '0.01'
    assert xml_comparison(xml, snapshot)[0][0]['field'] == '2'


def test_native_statement_current_previous_field_ids_without_calculations():
    snapshot = {'forms': {'CA_BILANABR': {'101':'12.00','102':'0.00'}}}
    found = pdf_fields('101   A. Subscribed capital   12.00   0.00\n', 'balance', snapshot)
    assert found == {'CA_BILANABR': {'101':'12.00','102':'0.00'}}
    assert not compare_fields(found, snapshot['forms'])
    assert pdf_fields('FORM 001 0.00\nFORM 002 12.00\n', 'pdf', {}) == {'FORM': {'001':'0.00','002':'12.00'}}


def test_every_page_layout_is_accounted_for_and_clipping_flagged():
    bbox=b'<html><page width="100" height="100"><word xMin="1" xMax="99" yMin="1" yMax="20">safe</word></page><page width="100" height="100"><word xMin="1" xMax="101" yMin="1" yMax="20">clipped</word></page><page width="100" height="100"/></html>'
    pages, flagged = page_layout(bbox)
    assert len(pages) == 3
    assert flagged == [2,3]


def test_private_outputs_reject_escape_symlinks_and_overwrites(tmp_path):
    with pytest.raises(ValueError):
        private_path(tmp_path, '../external')
    (tmp_path/'internal').symlink_to(tmp_path, target_is_directory=True)
    with pytest.raises(ValueError, match='symlinks'):
        private_path(tmp_path, 'internal/result.json')
    (tmp_path/'internal').unlink()
    save_private(tmp_path, 'internal/result.json', {'one': 1})
    with pytest.raises(FileExistsError):
        save_private(tmp_path, 'internal/result.json', {'one': 2})


def test_scaffold_retains_exact_artifact_metadata_without_readiness_claim(tmp_path):
    path=tmp_path/'reports'/'review.pdf';path.parent.mkdir();path.write_bytes(b'%PDF-native-fixture')
    sha=hashlib.sha256(path.read_bytes()).hexdigest()
    report={'kind':'year_end','model':'lu.annual.accounts','record_id':27,'version_id':91,
        'scope':{'period_start':'2023-08-01','period_end':'2024-07-31'},'blockers':[],
        'artifacts':{'snapshot_sha256':'a'*64},'delivered_artifacts':[{'path':str(path),'sha256':sha}]}
    receipt=result_scaffold({'reports':[report]},tmp_path,'internal/result.json')
    value=json.loads((tmp_path/'internal/result.json').read_text())
    case=value['filing_preparations'][0]
    assert case['state']=='preparing' and all(c['status']=='unknown' for c in case['checks'])
    assert case['artifacts'][0]['path']=='reports/review.pdf'
    assert receipt['artifacts']==1
    assert not result_check(tmp_path/'internal/result.json',tmp_path)['valid']
    value['reply']={'subject':'Supported work and remaining input','body':'Supported source work is complete; the stated input remains unresolved.'}
    value['summary']['risks']=[]
    case['assessment']='Native draft output retained; the independently sourced input remains unresolved.'
    (tmp_path/'internal/result.json').write_text(json.dumps(value))
    assert result_check(tmp_path/'internal/result.json',tmp_path)['valid']
    path.write_bytes(b'changed')
    assert not result_check(tmp_path/'internal/result.json',tmp_path)['valid']


def test_compose_preserves_artifacts_and_rejects_omitted_or_overridden_native_scopes(tmp_path):
    from eisledger.workbench_artifacts import result_compose
    result_scaffold({'reports':[]},tmp_path,'internal/scaffold.json')
    scaffold=json.loads((tmp_path/'internal/scaffold.json').read_text())
    decisions={'status':'needs_client_input','reply':{'subject':'Remaining input','body':'Please clarify the contradictory source fact.'},
        'summary':{**scaffold['summary'],'risks':[],'missing_information':['Exact source fact missing.']},'cases':[]}
    assert result_compose(scaffold,decisions,tmp_path,'internal/composed.json')['valid']
    scaffold['filing_preparations']=[{'kind':'year_end','date_from':'2024-07-01','date_to':'2025-06-30'}]
    with pytest.raises(ValueError,match='missing'):
        result_compose(scaffold,decisions,tmp_path,'internal/missing.json')
    decisions['cases']=[{'kind':'year_end','date_from':'2024-07-01','date_to':'2025-06-30',
                        'state':'preparing','assessment':'Draft','checks':[],'blockers':[],'artifacts':[]}]
    with pytest.raises(ValueError,match='overrides forbidden'):
        result_compose(scaffold,decisions,tmp_path,'internal/override.json')


def test_compose_explicit_shared_checks_hash_selected_evidence_without_readiness_inference(tmp_path):
    from eisledger.workbench_artifacts import result_compose
    (tmp_path/'internal').mkdir();audit=tmp_path/'internal/audit.json';audit.write_text('{"native_scope_verified":true}')
    report={'kind':'year_end','model':'lu.annual.accounts','record_id':42,
            'scope':{'period_start':'2023-08-01','period_end':'2024-07-31'},'blockers':[]}
    result_scaffold({'reports':[report]},tmp_path,'internal/scaffold.json')
    scaffold=json.loads((tmp_path/'internal/scaffold.json').read_text())
    decisions={'status':'bookkeeping_in_progress','reply':{'subject':'Supported draft','body':'The sourced draft is retained for further work.'},
        'summary':{**scaffold['summary'],'risks':[]},
        'case_defaults':{'checks':[{'code':'scope_confirmed','status':'passed','evidence':[{'$evidence':'internal/audit.json'}]}],'blockers':[]},
        'cases':[{'kind':'year_end','date_from':'2023-08-01','date_to':'2024-07-31','state':'preparing','assessment':'Exact native scope retained.'}]}
    assert result_compose(scaffold,decisions,tmp_path,'internal/composed.json')['valid']
    case=json.loads((tmp_path/'internal/composed.json').read_text())['filing_preparations'][0]
    assert case['state']=='preparing' and case['purpose']=='draft'
    assert case['checks'][0]['evidence'][0]['sha256']==hashlib.sha256(audit.read_bytes()).hexdigest()
    audit.unlink();audit.symlink_to(tmp_path/'internal/scaffold.json')
    with pytest.raises(ValueError,match='Symlink'):
        result_compose(scaffold,decisions,tmp_path,'internal/escape.json')


def test_compact_decisions_preserve_unknown_checks_and_explicit_per_scope_exceptions(tmp_path):
    from eisledger.workbench_artifacts import result_compose, decisions_template
    report={'kind':'year_end','model':'lu.annual.accounts','record_id':42,
            'scope':{'period_start':'2023-08-01','period_end':'2024-07-31'},
            'blockers':[{'reason':'native_configuration_gap'}]}
    result_scaffold({'reports':[report]},tmp_path,'internal/scaffold.json')
    scaffold=json.loads((tmp_path/'internal/scaffold.json').read_text())
    decisions=decisions_template(scaffold)
    assert decisions['cases'][0]['blockers'][0]['code']=='native_configuration_gap'
    assert not result_compose(scaffold,decisions,tmp_path,'internal/unfinished.json')['valid']
    scaffold=json.loads((tmp_path/'internal/scaffold.json').read_text())
    decisions['reply']={'subject':'Native draft and precise exception','body':'Supported draft retained. Internal configuration remains unresolved.'}
    decisions['summary']['risks']=['Internal configuration gap is retained, not a client question.']
    decisions['case_defaults']['assessment']='Native source scope verified; exact internal configuration gap retained.'
    decisions['case_defaults']['checks']['scope_confirmed']={'status':'passed','evidence':[]}
    decisions['cases'][0]['check_overrides']={'generation_checked':{'status':'blocked'}}
    assert result_compose(scaffold,decisions,tmp_path,'internal/compact.json')['valid']
    final=json.loads((tmp_path/'internal/compact.json').read_text())
    checks={c['code']:c['status'] for c in final['filing_preparations'][0]['checks']}
    assert checks['scope_confirmed']=='passed' and checks['generation_checked']=='blocked'
    assert checks['records_complete']=='unknown' and len(checks)==7
    assert final['filing_preparations'][0]['blockers'][0]['code']=='native_configuration_gap'


def test_explicit_blocker_catalog_preserves_complete_inline_result_without_scope_inference(tmp_path):
    from copy import deepcopy
    from eisledger.workbench_artifacts import result_compose,decisions_template
    reports=[{'kind':'year_end','model':'lu.annual.accounts','record_id':n,
              'scope':{'period_start':start,'period_end':end},'blockers':[]}
             for n,start,end in [(42,'2023-08-01','2024-07-31'),(43,'2024-08-01','2025-07-31')]]
    result_scaffold({'reports':reports},tmp_path,'internal/scaffold.json')
    scaffold=json.loads((tmp_path/'internal/scaffold.json').read_text())
    d=decisions_template(scaffold)
    d['reply']={'subject':'Supported drafts','body':'Supported drafts retained; review and comparative source ambiguity remain.'}
    d['summary']['risks']=['Explicit source ambiguity and human review; no external acts.']
    d['case_defaults']['assessment']='Native period/source work retained with exact separate exceptions.'
    review={'code':'professional_review','message':'Professional review required before external filing.'}
    gap={'code':'client_source_ambiguity','message':'Confirm source alternatives; comparative effect only in selected scope.'}
    d['cases'][0]['blockers']=[review]
    d['cases'][1]['blockers']=[review,gap]
    assert result_compose(deepcopy(scaffold),d,tmp_path,'internal/inline.json')['valid']
    compact=deepcopy(d)
    compact['blocker_catalog']={'review':review,'source':gap}
    compact['cases'][0]['blockers']=['review']
    compact['cases'][1]['blockers']=['review','source']
    assert result_compose(deepcopy(scaffold),compact,tmp_path,'internal/catalog.json')['valid']
    assert (tmp_path/'internal/inline.json').read_bytes()==(tmp_path/'internal/catalog.json').read_bytes()
    compact['cases'][1]['blockers']=['review',gap]
    assert result_compose(deepcopy(scaffold),compact,tmp_path,'internal/mixed.json')['valid']
    assert (tmp_path/'internal/mixed.json').read_bytes()==(tmp_path/'internal/inline.json').read_bytes()
    compact['cases'][0]['blockers']=[]
    assert result_compose(deepcopy(scaffold),compact,tmp_path,'internal/unselected.json')['valid']
    assert json.loads((tmp_path/'internal/unselected.json').read_text())['filing_preparations'][0]['blockers']==[]
    compact['cases'][0]['blockers']=['absent']
    with pytest.raises(ValueError,match='Unknown explicitly'):result_compose(deepcopy(scaffold),compact,tmp_path,'internal/unknown.json')
    compact['cases'][0]['blockers']=['review',review]
    with pytest.raises(ValueError,match='Duplicate scope'):result_compose(deepcopy(scaffold),compact,tmp_path,'internal/duplicate.json')
    compact['blocker_catalog']['source']['owner']='invented field'
    with pytest.raises(ValueError):result_compose(deepcopy(scaffold),compact,tmp_path,'internal/invalid.json')
    assert not any((tmp_path/'internal'/n).exists() for n in ['unknown.json','duplicate.json','invalid.json'])


def test_short_check_judgments_keep_full_shared_evidence_and_unknown_omissions(tmp_path):
    from eisledger.workbench_artifacts import result_compose,decisions_template
    report={'kind':'year_end','model':'lu.annual.accounts','record_id':42,
            'scope':{'period_start':'2023-08-01','period_end':'2024-07-31'},'blockers':[]}
    result_scaffold({'reports':[report]},tmp_path,'internal/scaffold.json')
    scaffold=json.loads((tmp_path/'internal/scaffold.json').read_text());decisions=decisions_template(scaffold)
    (tmp_path/'internal/audit.json').write_text('{"explicit_source_review":"All comparisons retained; internal gap stays blocked"}')
    decisions['reply']={'subject':'Supported native draft','body':'Supported work retained. Exact internal capability gap remains.'}
    decisions['summary']['risks']=[]
    decisions['case_defaults'].update(assessment='Source and native scope evidence retained.',
        checks={'scope_confirmed':'passed','generation_checked':'passed'},check_evidence=[{'$evidence':'internal/audit.json'}])
    decisions['cases'][0]['check_overrides']={'generation_checked':'blocked'}
    assert result_compose(scaffold,decisions,tmp_path,'internal/short.json')['valid']
    case=json.loads((tmp_path/'internal/short.json').read_text())['filing_preparations'][0]
    checks={c['code']:c for c in case['checks']}
    assert checks['records_complete']['status']=='unknown' and checks['generation_checked']['status']=='blocked'
    assert checks['scope_confirmed']['evidence']==checks['generation_checked']['evidence']
    assert checks['scope_confirmed']['evidence'][0]['sha256']==hashlib.sha256((tmp_path/'internal/audit.json').read_bytes()).hexdigest()
    assert 'check_evidence' not in case
    del decisions['case_defaults']['check_evidence']
    fresh=json.loads((tmp_path/'internal/scaffold.json').read_text())
    with pytest.raises(ValueError,match='evidence'):result_compose(fresh,decisions,tmp_path,'internal/no-evidence.json')


def test_private_reply_text_preserves_exact_authored_correspondence_and_blocks_bad_inputs(tmp_path):
    from copy import deepcopy
    from eisledger.workbench_artifacts import result_compose,decisions_template
    result_scaffold({'reports':[]},tmp_path,'internal/scaffold.json')
    scaffold=json.loads((tmp_path/'internal/scaffold.json').read_text())
    d=decisions_template(scaffold)
    text='Supported work complete.\n\nConfirm "50 or 80" — source ambiguity.\r\nNo filing/payment.\n'
    d['reply']={'subject':'Draft and precise remaining question','body':text}
    d['summary']['risks']=['Client fact remains absent; no external approval inferred.']
    assert result_compose(deepcopy(scaffold),d,tmp_path,'internal/inline-reply.json')['valid']
    f=tmp_path/'internal/reply.txt';f.write_bytes(text.encode())
    d['reply']['body']={'$text':'internal/reply.txt'}
    assert result_compose(deepcopy(scaffold),d,tmp_path,'internal/text-reply.json')['valid']
    assert (tmp_path/'internal/text-reply.json').read_bytes()==(tmp_path/'internal/inline-reply.json').read_bytes()
    assert json.loads((tmp_path/'internal/text-reply.json').read_text())['reply']['body']==text
    for name,payload in [('empty',b''),('oversize',b'x'*(64*1024+1)),('invalid-utf8',b'\xff')]:
        f.write_bytes(payload)
        with pytest.raises(ValueError):result_compose(deepcopy(scaffold),d,tmp_path,'internal/'+name+'.json')
        assert not (tmp_path/'internal'/f'{name}.json').exists()
    f.unlink();f.symlink_to(tmp_path/'internal/scaffold.json')
    with pytest.raises(ValueError,match='symlink|Symlink'):result_compose(deepcopy(scaffold),d,tmp_path,'internal/symlink-reply.json')
    for path in ['../external.txt','inbox/source.txt','/outside.txt','internal/missing.txt']:
        d['reply']['body']={'$text':path}
        with pytest.raises(ValueError):result_compose(deepcopy(scaffold),d,tmp_path,'internal/bad-path.json')
    d['reply']['body']={'$text':'internal/reply.txt','normalize':True}
    with pytest.raises(ValueError,match='only'):result_compose(deepcopy(scaffold),d,tmp_path,'internal/bad-shape.json')


def test_selected_native_reference_handles_reject_blocked_receipts_and_raw_history(tmp_path):
    from eisledger.workbench_artifacts import result_compose, decisions_template
    result_scaffold({'reports':[]},tmp_path,'internal/scaffold.json')
    scaffold=json.loads((tmp_path/'internal/scaffold.json').read_text())
    decisions=decisions_template(scaffold)
    decisions['reply']={'subject':'Supported selected native work','body':'Native records retained in the explicit receipt.'}
    decisions['summary']['risks']=[]
    decisions['summary']['odoo_records']={'$readback_refs':['internal/selected.json']}
    selected={'receipts':[{'key':'source:post','state':'verified','request_sha256':'a'*64,'sources':[{'reference':'source.pdf','sha256':'b'*64}],
        'readbacks':[{'model':'account.move','records':[{'id':7,'state':'posted'}]}]}]}
    (tmp_path/'internal/selected.json').write_text(json.dumps(selected))
    assert result_compose(scaffold,decisions,tmp_path,'internal/selected-result.json')['valid']
    final=json.loads((tmp_path/'internal/selected-result.json').read_text())
    assert final['summary']['odoo_records']==[{'model':'account.move','reference':'7',
        'action':'Native readback retained in internal/selected.json (ID 7)'}]
    selected['receipts'][0]['state']='blocked'
    (tmp_path/'internal/selected.json').write_text(json.dumps(selected))
    with pytest.raises(ValueError,match='Blocked'):
        result_compose(scaffold,decisions,tmp_path,'internal/blocked.json')
    (tmp_path/'internal/selected.json').write_text('{"events":[]}')
    with pytest.raises(ValueError,match='raw event history'):
        result_compose(scaffold,decisions,tmp_path,'internal/history.json')


def test_scope_bound_evidence_handle_keeps_every_selected_native_hash_and_no_other_scope(tmp_path):
    from eisledger.workbench_artifacts import result_compose, decisions_template
    (tmp_path/'reports').mkdir();path=tmp_path/'reports/xml.xml';path.write_text('<NativeImmutable/>')
    report={'kind':'year_end','model':'lu.annual.accounts','record_id':42,'version_id':9,
        'scope':{'period_start':'2023-08-01','period_end':'2024-07-31'},'blockers':[],
        'artifacts':{'snapshot_sha256':'a'*64},'delivered_artifacts':[{'path':str(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}]}
    result_scaffold({'reports':[report]},tmp_path,'internal/scaffold.json')
    scaffold=json.loads((tmp_path/'internal/scaffold.json').read_text());d=decisions_template(scaffold)
    d['reply']={'subject':'Native draft retained','body':'Exact scoped native output checked.'};d['summary']['risks']=[]
    d['case_defaults']['assessment']='Exact native output retained; expert review remains separate.'
    d['case_defaults']['checks']['generation_checked']={'status':'passed','evidence':[{'$case_artifacts':['xml']}]}
    assert result_compose(scaffold,d,tmp_path,'internal/selected-case.json')['valid']
    final=json.loads((tmp_path/'internal/selected-case.json').read_text());case=final['filing_preparations'][0]
    evidence=[c for c in case['checks'] if c['code']=='generation_checked'][0]['evidence']
    assert evidence==[{'path':'reports/xml.xml','sha256':hashlib.sha256(path.read_bytes()).hexdigest()}]
    assert final['summary']['odoo_records'][0]['model']=='lu.annual.accounts'
    d['case_defaults']['checks']['generation_checked']['evidence']=[{'$case_artifacts':['missing']}]
    with pytest.raises(ValueError,match='absent or ambiguous'):
        result_compose(scaffold,d,tmp_path,'internal/missing-case.json')
