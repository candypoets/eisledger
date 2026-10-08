import json
import sys
from pathlib import Path

import pytest
from eisledger import odoo_cli
from eisledger.workbench_inspect import account_field_contract, prepare_sources


def test_native_candidate_query_never_reads_or_attaches_prepared_sources(tmp_path,monkeypatch,capsys):
    from types import SimpleNamespace
    from eisledger import accounting_workbench
    job=tmp_path/'job';job.mkdir()
    (job/'source-text.json').write_text('Existing source catalog need not be reread')
    query={'candidate_context':{'direction':'purchase','tax_ids':[23]},'limit':3}
    (tmp_path/'query.json').write_text(json.dumps(query))
    monkeypatch.setenv('EISLEDGER_WORKSPACE',str(tmp_path))
    monkeypatch.setenv('EISLEDGER_JOB_DIR',str(job))
    def forbidden(*args,**kwargs):pytest.fail('Exact native selection must not load source payloads')
    monkeypatch.setattr(odoo_cli,'_source_catalog',forbidden)
    monkeypatch.setattr(accounting_workbench,'document_manifest',forbidden)
    calls=[]
    native={'candidate_context':{'taxes':[{'id':23,'native_ancestry':['intra-community']}],
        'ambiguous':True,'has_more':False}}
    def execute(model,method,args,kwargs):
        calls.append((model,method,args,kwargs));return dict(native)
    monkeypatch.setattr(odoo_cli,'_recorded_client',lambda:SimpleNamespace(execute_kw=execute))
    monkeypatch.setattr(sys,'argv',['eisledger-odoo','inspect','--query-file',str(tmp_path/'query.json'),
        '--save','internal/candidates.json'])
    odoo_cli.main()
    result=json.loads(capsys.readouterr().out)
    assert calls==[(accounting_workbench.MODEL,'inspect',[{**query,'after':0}],{})]
    assert set(result)=={'candidate_context','saved','result_handle'} and result['candidate_context']==native['candidate_context']
    assert json.loads((tmp_path/'internal/candidates.json').read_text())==native


def test_ordinary_default_inspection_keeps_current_document_projection(tmp_path,monkeypatch,capsys):
    from types import SimpleNamespace
    job=tmp_path/'job';job.mkdir()
    (job/'document-extraction.json').write_text(json.dumps({'attachments':[
        {'source_path':'inbox/original.pdf','sha256':'a'*64,'status':'partial','page_count':1}]}))
    monkeypatch.setenv('EISLEDGER_JOB_DIR',str(job))
    monkeypatch.setattr(odoo_cli,'_recorded_client',lambda:SimpleNamespace(execute_kw=lambda *a:{'company':{'id':1}}))
    monkeypatch.setattr(sys,'argv',['eisledger-odoo','inspect'])
    odoo_cli.main()
    result=json.loads(capsys.readouterr().out)
    assert result['company']=={'id':1}
    assert result['sources']['documents'][0]['source_path']=='inbox/original.pdf'


def test_actual_field_contract_keeps_absence_and_bounds_custom_fields_without_aliases():
    from types import SimpleNamespace
    calls=[]
    metadata={'code':{'type':'char'},'unrelated':{'type':'float'},'company_ids':{'type':'many2many'}}
    def execute(*args):calls.append(args);return metadata
    client=SimpleNamespace(execute_kw=execute)
    result=account_field_contract(client)
    assert result['pcn_fields_present']==[] and set(result['fields'])=={'code','company_ids'}
    assert calls[0]==('account.account','fields_get',[],{'attributes':['type','string','readonly']})
    metadata.update({f'native_pcn_{i:02d}':{'type':'char','readonly':False} for i in range(30)})
    result=account_field_contract(client)
    assert len(result['pcn_fields_present'])==20 and result['pcn_fields_has_more']
    assert result['fields']['native_pcn_00']==metadata['native_pcn_00']
    assert 'l10n_lu_pcn_code' not in result['fields']


def test_unified_source_projection_preserves_ambiguities_and_bounds_large_documents(tmp_path):
    attachment={'source_path':'inbox/source.pdf','sha256':'a'*64,'status':'partial','warnings':['Conflicting source values'],'page_count':20}
    (tmp_path/'document-extraction.json').write_text(json.dumps({'attachments':[attachment]*25}))
    (tmp_path/'job.json').write_text(json.dumps({'message':{'message_id':'<source-id>','body':'Exact current request'},'preparation_context':{'current_date':'2026-10-01'}}))
    snapshot={'texts':{'s1-embedded':{'source_path':'inbox/source.pdf','source_sha256':'a'*64,'channel':'embedded','page':None,
        'lines':['Mutually exclusive EUR 50 or EUR 80']+['x'*1000]*200}}}
    result=prepare_sources(tmp_path,snapshot)
    assert result['source_texts_has_more'] and len(result['source_texts'])==20
    assert result['source_texts'][0]['text_channels'][0]['lines'][0]['text']=='Mutually exclusive EUR 50 or EUR 80'
    assert result['source_texts'][0]['text_channels'][0]['has_more']
    assert result['trusted_preparation_context']['current_date']=='2026-10-01'
    assert result['runtime_capabilities']['company_research']['service_state'] in {'available','unavailable','unknown'}
    assert sum(len(l['text'].encode()) for d in result['source_texts'] for c in d['text_channels'] for l in c['lines'])<=16000


def prepared_manifest(tmp_path, pages=2):
    root = tmp_path / 'document-extraction'
    root.mkdir()
    images = []
    for page in range(pages):
        image = root / ('page-' + str(page + 1) + '.png')
        image.write_bytes(b'Actual prepared view ' + str(page).encode())
        images.append('/run/job/document-extraction/' + image.name)
    source = {'source_path': 'inbox/original.pdf', 'sha256': 'a' * 64,
              'filename': 'Original.pdf', 'detected_content_type': 'application/pdf',
              'declared_content_type': 'application/pdf', 'status': 'processed',
              'warnings': [], 'page_count': pages, 'page_images': images,
              'initial_image_paths': images[:1], 'deferred_image_paths': images[1:],
              'visual_batches': [images[:1], images[1:]]}
    value = {'version': 2, 'limits': {'max_pdf_pages': 200}, 'attachments': [source]}
    (tmp_path / 'document-extraction.json').write_text(json.dumps(value))
    (tmp_path / 'job.json').write_text(json.dumps({'message': {'message_id': '<fresh>', 'body': 'New instructions'}}))
    return value


def test_prepared_manifest_views_bind_actual_bytes_without_inferring_review(tmp_path):
    import hashlib
    from eisledger.workbench_inspect import verify_prepared_views
    manifest = prepared_manifest(tmp_path)
    prepared = prepare_sources(tmp_path, {'texts': {}})
    meta = prepared['document_manifest']
    views = prepared['source_texts'][0]['views']
    assert meta['version'] == 2 and meta['limits'] == manifest['limits']
    assert meta['evidence']['sha256'] == hashlib.sha256((tmp_path / 'document-extraction.json').read_bytes()).hexdigest()
    assert meta['evidence']['path'] == '/run/job/document-extraction.json'
    assert prepared['source_texts'][0]['filename'] == 'Original.pdf'
    assert views['initial']['items'][0]['page'] == 1 and views['deferred']['items'][0]['page'] == 2
    assert views['deferred']['exact_pointer'] == '/attachments/0/deferred_image_paths'
    assert views['actual_review_inferred'] is False and not views['has_more']
    assert views['deferred']['items'][0]['sha256'] == hashlib.sha256((tmp_path / 'document-extraction/page-2.png').read_bytes()).hexdigest()
    verify_prepared_views(tmp_path, prepared)
    (tmp_path / 'document-extraction/page-2.png').write_bytes(b'Changed view; original source identity alone is insufficient')
    with pytest.raises(ValueError, match='view bytes changed'):
        verify_prepared_views(tmp_path, prepared)


@pytest.mark.parametrize('defect', ['outside', 'symlink', 'missing', 'unassociated'])
def test_prepared_view_identity_failure_preserves_precise_unknown(tmp_path, defect):
    manifest = prepared_manifest(tmp_path)
    image = tmp_path / 'document-extraction/page-1.png'
    row = manifest['attachments'][0]
    if defect == 'outside': row['initial_image_paths'] = row['page_images'] = [str(tmp_path / 'job.json')]
    elif defect == 'missing': image.unlink()
    elif defect == 'symlink':
        image.unlink(); image.symlink_to(tmp_path / 'job.json')
    else: row['initial_image_paths'] = ['/run/job/document-extraction/not-declared.png']
    (tmp_path / 'document-extraction.json').write_text(json.dumps(manifest))
    views = prepare_sources(tmp_path, {'texts': {}})['source_texts'][0]['views']
    assert views['initial']['has_more'] and views['errors']
    assert views['initial']['items'] == [] and views['actual_review_inferred'] is False


def test_view_projection_is_bounded_and_missing_channels_remain_unknown(tmp_path):
    prepared_manifest(tmp_path, pages=60)
    prepared = prepare_sources(tmp_path, {'texts': {}})
    views = prepared['source_texts'][0]['views']
    assert sum(len(views[name]['items']) for name in ['initial', 'deferred']) <= 32
    assert views['has_more'] and prepared['document_manifest']['view_metadata_has_more']
    manifest = json.loads((tmp_path / 'document-extraction.json').read_text())
    manifest['attachments'] = manifest['attachments'] * 100
    (tmp_path / 'document-extraction.json').write_text(json.dumps(manifest))
    prepared = prepare_sources(tmp_path, {'texts': {}}, limit=100)
    assert sum(len(json.dumps(s['views'], ensure_ascii=False).encode()) for s in prepared['source_texts']) <= 8192
    manifest['attachments'][0].pop('deferred_image_paths')
    (tmp_path / 'document-extraction.json').write_text(json.dumps(manifest))
    views = prepare_sources(tmp_path, {'texts': {}})['source_texts'][0]['views']
    assert views['deferred']['count'] is None and views['deferred']['has_more']


def test_native_diagnostics_always_use_actual_singleton_ids(tmp_path,monkeypatch,capsys):
    job=tmp_path/'job';job.mkdir();workspace=tmp_path/'workspace';workspace.mkdir()
    monkeypatch.setenv('EISLEDGER_JOB_DIR',str(job));monkeypatch.setenv('EISLEDGER_WORKSPACE',str(workspace))
    calls=[]
    class Client:
        def execute_kw(self,model,method,args,kwargs):
            calls.append((model,method,args,kwargs));assert len(args[0])==1
            return {'id':args[0][0],'native_diagnostics':['Precise native configuration gap']}
    monkeypatch.setattr(odoo_cli,'_recorded_client',lambda:Client())
    monkeypatch.setattr(sys,'argv',['eisledger-odoo','inspect','--preparation','lu.annual.accounts','--ids','7','11','--save','internal/diagnostics.json'])
    odoo_cli.main();result=json.loads(capsys.readouterr().out)
    assert [c[2] for c in calls]==[[[7]],[[11]]]
    assert result['preparations'][1]['native']['native_diagnostics']==['Precise native configuration gap']
    monkeypatch.setattr(sys,'argv',['eisledger-odoo','inspect','--preparation','lu.annual.accounts','--ids','7','7'])
    with pytest.raises(SystemExit):odoo_cli.main()
    assert len(calls)==2


def test_candidate_flags_use_existing_native_context_without_json_or_source_read(tmp_path,monkeypatch,capsys):
    job=tmp_path/'job';job.mkdir()
    monkeypatch.setenv('EISLEDGER_JOB_DIR',str(job));monkeypatch.setenv('EISLEDGER_WORKSPACE',str(tmp_path))
    calls=[]
    class Client:
        def execute_kw(self,*args):calls.append(args);return {'ranked_candidates':[],'unknown':True}
    monkeypatch.setattr(odoo_cli,'_recorded_client',lambda:Client())
    monkeypatch.setattr(sys,'argv',['eisledger-odoo','inspect','--candidates','purchase','--partner-name','Actual Source Party',
        '--tax-ids','17','19','--accounting-date','2025-12-31','--limit','10','--save','internal/candidate-flags.json'])
    odoo_cli.main();value=json.loads(capsys.readouterr().out)
    assert 'sources' not in value and len(calls)==1
    assert calls[0][2]==[{'candidate_context':{'direction':'purchase','partner_name':'Actual Source Party',
        'tax_ids':[17,19],'accounting_date':'2025-12-31','sections':['partners','history','taxes'],'mapping_selection':{'scope':'selected_taxes'}},'limit':10,'after':0}]
    monkeypatch.setattr(sys,'argv',['eisledger-odoo','inspect','--partner-name','Actual Source Party'])
    with pytest.raises(SystemExit):odoo_cli.main()
    assert len(calls)==1


def test_prepare_cli_returns_request_native_state_and_actual_field_contract_even_without_text(tmp_path,monkeypatch,capsys):
    job=tmp_path/'job';job.mkdir();workspace=tmp_path/'workspace';workspace.mkdir()
    (job/'document-extraction.json').write_text('{"attachments":[]}')
    (job/'job.json').write_text(json.dumps({'message':{'message_id':'<missing-text>','body':'Complete supported payroll'},'preparation_context':{'current_date':'2026-10-01'}}))
    monkeypatch.setenv('EISLEDGER_JOB_DIR',str(job));monkeypatch.setenv('EISLEDGER_WORKSPACE',str(workspace))
    calls=[]
    class Client:
        def execute_kw(self,*args):
            calls.append(args)
            if args[1]=='fields_get':return {'code':{'type':'char'},'reconcile':{'type':'boolean'},'custom_pcn_leaf':{'type':'char'}}
            return {'company':{'id':7},'ranked_history_candidates':[]}
    monkeypatch.setattr(odoo_cli,'_recorded_client',lambda:Client())
    monkeypatch.setattr(sys,'argv',['eisledger-odoo','inspect','--prepare','--save','internal/current.json'])
    odoo_cli.main();result=json.loads(capsys.readouterr().out)
    assert len(calls)==2 and result['company']['id']==7
    assert result['native_account_field_contract']['pcn_fields_present']==['custom_pcn_leaf']
    assert result['current_request']['text']=='Complete supported payroll'
    assert result['trusted_preparation_context']['current_date']=='2026-10-01'
    assert result['runtime_capabilities']['company_research']['module_entrypoint']=='python -m eisledger.company_research_cli'
    assert json.loads((workspace/'internal/current.json').read_text())['current_request']==result['current_request']
    calls.clear()
    monkeypatch.setattr(sys,'argv',['eisledger-odoo','inspect','--prepare','--field','/company'])
    odoo_cli.main();result=json.loads(capsys.readouterr().out)
    assert len(calls)==1 and result=={'/company':{'id':7}}
    calls.clear()
    monkeypatch.setattr(sys,'argv',['eisledger-odoo','inspect','--prepare','--field',''])
    odoo_cli.main();result=json.loads(capsys.readouterr().out)
    assert len(calls)==2 and result['']['native_account_field_contract']['pcn_fields_present']==['custom_pcn_leaf']


def test_conventional_read_query_options_preserve_exact_native_arguments(tmp_path,monkeypatch,capsys):
    (tmp_path/'job').mkdir();monkeypatch.setenv('EISLEDGER_JOB_DIR',str(tmp_path/'job'))
    calls=[]
    class Client:
        def execute_kw(self,*args):calls.append(args);return [{'id':7,'code':'0000123'}]
    monkeypatch.setattr(odoo_cli,'_recorded_client',lambda:Client())
    monkeypatch.setattr(sys,'argv',['eisledger-odoo','search-read','account.account','--domain','[["code","=","0000123"]]','--fields','["code"]'])
    odoo_cli.main();capsys.readouterr()
    assert calls==[('account.account','search_read',[[['code','=','0000123']]],{'fields':['code']})]
    monkeypatch.setattr(sys,'argv',['eisledger-odoo','search-read','account.account','--domain','[]','--kwargs-json','{"fields":["name"]}'])
    with pytest.raises(SystemExit):odoo_cli.main()
    assert len(calls)==1


def test_exact_account_metadata_selection_needs_no_prepare_or_unrelated_intake_reads(tmp_path,monkeypatch,capsys):
    (tmp_path/'job').mkdir()
    monkeypatch.setenv('EISLEDGER_JOB_DIR',str(tmp_path/'job'))
    calls=[]
    class Client:
        def execute_kw(self,*args):
            calls.append(args)
            assert args[1]=='fields_get'
            return {'code':{'type':'char'},'tenant_pcn':{'type':'char'}}
    monkeypatch.setattr(odoo_cli,'_recorded_client',lambda:Client())
    monkeypatch.setattr(sys,'argv',['eisledger-odoo','inspect','--field','/native_account_field_contract/pcn_fields_present'])
    odoo_cli.main()
    assert json.loads(capsys.readouterr().out)=={'/native_account_field_contract/pcn_fields_present':['tenant_pcn']}
    assert calls==[('account.account','fields_get',[],{'attributes':['type','string','readonly']})]
    def failed(*args):raise RuntimeError('Native metadata unavailable')
    monkeypatch.setattr(odoo_cli,'_recorded_client',failed)
    with pytest.raises(RuntimeError,match='Native metadata'):odoo_cli.main()


def test_saved_exact_field_projection_is_hash_bound_local_and_bounded(tmp_path,monkeypatch,capsys):
    import hashlib
    from eisledger.workbench_inspect import saved_projection
    (tmp_path/'internal').mkdir();f=tmp_path/'internal/saved.json'
    f.write_text(json.dumps({'receipts':[{'results':{'record':9},'native_value':'ODOO ONLY'}],'long':'x'*9000}))
    digest=hashlib.sha256(f.read_bytes()).hexdigest()
    monkeypatch.setenv('EISLEDGER_WORKSPACE',str(tmp_path));monkeypatch.setenv('EISLEDGER_JOB_DIR',str(tmp_path))
    def forbidden(*a,**kw):raise AssertionError('No native RPC for saved selection')
    monkeypatch.setattr(odoo_cli,'_recorded_client',forbidden)
    monkeypatch.setattr(sys,'argv',['eisledger-odoo','inspect','--saved','internal/saved.json',
        '--sha256',digest,'--field','/receipts/0/results/record','--field','/receipts/0/native_value'])
    odoo_cli.main();result=json.loads(capsys.readouterr().out)
    assert result['evidence']=={'path':'internal/saved.json','sha256':digest}
    assert result['selected']=={'/receipts/0/results/record':9,'/receipts/0/native_value':'ODOO ONLY'}
    preview=saved_projection(tmp_path,'internal/saved.json',['/long'],digest)
    assert preview['text']=='x'*1000 and preview['has_more'] and not preview['selection_complete']
    for pointers,sha in [([],digest),(['/missing'],digest),(['/receipts/0/results'], 'a'*64)]:
        with pytest.raises(ValueError):saved_projection(tmp_path,'internal/saved.json',pointers,sha)
    f.unlink();f.symlink_to(tmp_path/'foreign.json')
    with pytest.raises(ValueError,match='symlink|Symlink'):saved_projection(tmp_path,'internal/saved.json',[''])


def test_capability_projection_does_not_infer_service_absence_or_expose_url(monkeypatch):
    from eisledger.workbench_inspect import runtime_capabilities
    monkeypatch.delenv('EISLEDGER_COMPANY_RESEARCH_STATUS',raising=False)
    monkeypatch.delenv('EISLEDGER_COMPANY_RESEARCH_URL',raising=False)
    monkeypatch.setattr('eisledger.workbench_inspect.shutil.which',lambda _:None)
    value=runtime_capabilities()['company_research']
    assert value['service_state']=='unknown' and not value['cli_available']
    assert value['module_entrypoint']=='python -m eisledger.company_research_cli'
    monkeypatch.setenv('EISLEDGER_COMPANY_RESEARCH_STATUS','unavailable')
    monkeypatch.setenv('EISLEDGER_COMPANY_RESEARCH_URL','http://secret-user:secret-password@example.invalid')
    value=runtime_capabilities()['company_research']
    assert value['service_state']=='unavailable'
    assert 'secret-' not in json.dumps(value)
    assert 'internal lookup limitation' in value['next_action']


def test_oversized_saved_selection_returns_bounded_exact_continuations_and_enforces_hash(tmp_path):
    from eisledger.workbench_inspect import saved_projection
    import hashlib
    (tmp_path/'internal').mkdir()
    target=tmp_path/'internal/facts.json'
    value={'documents':[{'facts':{'full/text': 'PRIVATE_TEXT' * 1000,
                                  '~native': {'secret_child': 'SECRET_VALUE'}, 'assessment': 'PRIVATE_ASSESSMENT'}}],
           'small':'NOT_PRINTED'}
    target.write_text(json.dumps(value))
    digest=hashlib.sha256(target.read_bytes()).hexdigest()
    result=saved_projection(tmp_path,'internal/facts.json',['/small','/documents/0/facts'],digest)
    assert not result['selection_complete'] and result['entries'][0]['value']=='NOT_PRINTED'
    assert result['entries'][1]['inspect_argv'][-2:]==['--field','/documents/0/facts']
    assert 'PRIVATE_TEXT' not in json.dumps(result)
    child=saved_projection(tmp_path,'internal/facts.json',['/documents/0/facts'],digest)
    assert [row['pointer'] for row in child['entries']]==['/documents/0/facts/full~1text',
        '/documents/0/facts/~0native','/documents/0/facts/assessment']
    assert child['entries'][1]['value']=={'secret_child':'SECRET_VALUE'}
    assert len(json.dumps(child).encode())<=8192
    with pytest.raises(ValueError,match='hash differs') as caught:
        saved_projection(tmp_path,'internal/facts.json',['/documents/1/facts'],'0'*64)
    assert 'diagnostics=' not in str(caught.value)


def test_saved_missing_index_and_oversized_array_help_exact_selection_locally(tmp_path,monkeypatch):
    from eisledger.workbench_inspect import saved_projection
    (tmp_path/'internal').mkdir();target=tmp_path/'internal/sources.json'
    target.write_text(json.dumps({'documents':[{'facts':{'assessment':'PRIVATE_VALUE'*1000,'source_hash':'a'*64}}]}))
    monkeypatch.setattr(odoo_cli,'_recorded_client',lambda:(_ for _ in ()).throw(AssertionError('No RPC')))
    with pytest.raises(ValueError) as caught:
        saved_projection(tmp_path,'internal/sources.json',['/documents/1/facts'])
    missing=json.loads(str(caught.value).split('; diagnostics=',1)[1])
    assert missing['parent_pointer']=='/documents' and missing['array_length']==1
    oversized=saved_projection(tmp_path,'internal/sources.json',['/documents'])
    assert oversized['entry_count']==1 and oversized['entries'][0]['pointer']=='/documents/0'
    assert 'PRIVATE_VALUE' not in json.dumps(oversized)
    # Narrow typed fields still succeed without returning the large assessment.
    exact=saved_projection(tmp_path,'internal/sources.json',['/documents/0/facts/source_hash'])
    assert exact['selected']=={'/documents/0/facts/source_hash':'a'*64}


def test_all_advertised_saved_continuations_execute_locally_without_loss(tmp_path, monkeypatch, capsys):
    import hashlib
    path=tmp_path/'internal/evidence.json';path.parent.mkdir()
    value={'rows':[{'id':i,'notes':'é'*600} for i in range(24)],'long':'abc🌍'*2500,'unknown':None}
    path.write_text(json.dumps(value));digest=hashlib.sha256(path.read_bytes()).hexdigest()
    monkeypatch.setenv('EISLEDGER_WORKSPACE',str(tmp_path));monkeypatch.setenv('EISLEDGER_JOB_DIR',str(tmp_path))
    monkeypatch.setattr(odoo_cli,'_recorded_client',lambda:pytest.fail('Saved navigation must not query Odoo'))
    queue=[['eisledger-odoo','inspect','--saved','internal/evidence.json','--sha256',digest,'--field','']]
    seen=set();recovered=[];text=[]
    while queue:
        argv=queue.pop(0);assert tuple(argv) not in seen;seen.add(tuple(argv))
        monkeypatch.setattr(sys,'argv',argv);odoo_cli.main();raw=capsys.readouterr().out
        assert len(raw.encode())<8192
        result=json.loads(raw)
        if result.get('next_argv'):queue.append(result['next_argv'])
        for row in result.get('entries',[]):
            if row.get('inspect_argv'):queue.append(row['inspect_argv'])
        for pointer, item in result.get('selected',{}).items():
            if pointer.startswith('/rows/'):recovered.append(item['id'])
        if 'text' in result:text.append((result['after'],result['text']))
    assert sorted(recovered)==list(range(24))
    assert ''.join(t for _,t in sorted(text))==value['long']


@pytest.mark.parametrize('flag', ['--account-ids', '--partner-ids', '--tax-ids'])
def test_repeated_candidate_id_groups_accumulate_and_deduplicate(tmp_path, monkeypatch, capsys, flag):
    from types import SimpleNamespace
    monkeypatch.setenv('EISLEDGER_WORKSPACE', str(tmp_path))
    calls = []
    def execute(model, method, args, kwargs):
        calls.append(args[0])
        return {'candidate_context': {'selection': args[0]['candidate_context']}}
    monkeypatch.setattr(odoo_cli, '_recorded_client', lambda: SimpleNamespace(execute_kw=execute))
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', 'inspect', '--candidates', 'purchase',
        flag, '372', '377', flag, '157', flag, '379', '377', '--save', 'internal/candidates.json'])
    odoo_cli.main()
    assert calls[0]['candidate_context'][flag[2:].replace('-', '_')] == [372, 377, 157, 379]
    assert json.loads(capsys.readouterr().out)['saved']['path'] == 'internal/candidates.json'


@pytest.mark.parametrize('flags,query', [
    (['--bank-context', '--accounting-date', '2025-12-31'], {'bank_context': True, 'accounting_date': '2025-12-31'}),
    (['--capabilities', 'deferred', 'asset'], {'capabilities': ['deferred', 'asset']}),
])
def test_narrow_native_views_do_not_load_sources(tmp_path, monkeypatch, capsys, flags, query):
    from types import SimpleNamespace
    from eisledger import accounting_workbench
    monkeypatch.setenv('EISLEDGER_WORKSPACE', str(tmp_path))
    monkeypatch.setattr(accounting_workbench, 'document_manifest', lambda *a, **k: pytest.fail('No source payload'))
    calls = []
    def execute(model, method, args, kwargs):
        calls.append(args[0])
        return {'native_observation': 'retained'}
    monkeypatch.setattr(odoo_cli, '_recorded_client', lambda: SimpleNamespace(execute_kw=execute))
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', 'inspect', *flags, '--save', 'internal/native.json'])
    odoo_cli.main()
    assert calls == [{**query, 'limit': 20, 'after': 0}]
    assert 'sources' not in json.loads(capsys.readouterr().out)


def test_explicit_candidate_sections_reach_native_query(tmp_path, monkeypatch, capsys):
    from types import SimpleNamespace
    monkeypatch.setenv('EISLEDGER_WORKSPACE', str(tmp_path))
    calls = []
    def execute(model, method, args, kwargs):
        calls.append(args[0]['candidate_context'])
        return {'candidate_context': {'accounts': {'records': []}, 'bank_context': {'journals': []}}}
    monkeypatch.setattr(odoo_cli, '_recorded_client', lambda: SimpleNamespace(execute_kw=execute))
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', 'inspect', '--candidates', 'sale', '--account-ids', '7',
        '--candidate-section', 'accounts', '--candidate-section', 'bank', '--save', 'internal/native.json'])
    odoo_cli.main()
    assert calls[0]['sections'] == ['accounts', 'bank']
    assert json.loads(capsys.readouterr().out)['missing_selected_sections'] == []


@pytest.mark.parametrize('argv,prefix', [(['--chart'], ''), (['--chart', '613'], '613')])
def test_chart_flag_walks_the_official_chart_and_shows_every_child(tmp_path, monkeypatch, capsys, argv, prefix):
    job = tmp_path / 'job'; job.mkdir()
    monkeypatch.setenv('EISLEDGER_JOB_DIR', str(job)); monkeypatch.setenv('EISLEDGER_WORKSPACE', str(tmp_path))
    calls = []
    children = [{'code': '613' + str(i), 'label': {'EN': 'Node ' + str(i), 'FR': 'Noeud ' + str(i)}, 'tenant_accounts': i}
                for i in range(1, 10)]
    class Client:
        def execute_kw(self, *args):
            calls.append(args)
            return {'candidate_context': {'direction': 'purchase', 'chart': {'state': 'resolved', 'children': children,
                    'account_ids': []}, 'accounts': {'state': 'not_listed', 'records': [], 'has_more': None}}}
    monkeypatch.setattr(odoo_cli, '_recorded_client', lambda: Client())
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', 'inspect', '--candidates', 'purchase', *argv,
                                      '--limit', '3', '--save', 'internal/chart.json'])
    odoo_cli.main(); value = json.loads(capsys.readouterr().out)
    assert calls[0][2] == [{'candidate_context': {'direction': 'purchase', 'chart_prefix': prefix, 'sections': ['accounts']},
                            'limit': 3, 'after': 0}]
    shown = value['candidate_context']['chart']['children']
    assert [{k: v for k, v in c.items() if k != 'next_argv'} for c in shown] == children
    assert shown[0]['next_argv'] == ['eisledger-odoo', 'inspect', '--candidates', 'purchase', '--chart', '6131',
                                     '--save', 'internal/chart-6131.json']
    assert 'post_with' not in value['candidate_context']['chart']
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', 'inspect', '--chart', '61'])
    with pytest.raises(SystemExit): odoo_cli.main()
    assert len(calls) == 1


def test_chart_listing_names_the_account_id_and_fresh_save_paths(tmp_path, monkeypatch, capsys):
    job = tmp_path / 'job'; job.mkdir()
    monkeypatch.setenv('EISLEDGER_JOB_DIR', str(job)); monkeypatch.setenv('EISLEDGER_WORKSPACE', str(tmp_path))
    (tmp_path / 'internal').mkdir(); (tmp_path / 'internal/chart-61348.json').write_text('{}')
    class Client:
        def execute_kw(self, *args):
            return {'candidate_context': {'direction': 'purchase', 'chart': {'state': 'resolved',
                    'children': [{'code': '61348', 'has_children': False, 'tenant_accounts': 1}], 'account_ids': [77]},
                    'accounts': {'state': 'resolved', 'records': [{'id': 77, 'code': '613480'}], 'has_more': False}}}
    monkeypatch.setattr(odoo_cli, '_recorded_client', lambda: Client())
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', 'inspect', '--candidates', 'purchase', '--chart', '6134',
                                      '--accounting-date', '2026-08-31', '--save', 'internal/chart-6134.json'])
    odoo_cli.main(); chart = json.loads(capsys.readouterr().out)['candidate_context']['chart']
    assert chart['children'][0]['next_argv'][-4:] == ['--accounting-date', '2026-08-31', '--save', 'internal/chart-61348-2.json']
    assert 'work line --account ID' in chart['post_with']


@pytest.mark.parametrize('flags', [['--chart', '6134', '--chart', '6132'], ['--chart', '--chart', '61'],
                                   ['--account-code', '61', '--account-code', '62']])
def test_repeated_single_value_selector_is_rejected_before_rpc(tmp_path, monkeypatch, capsys, flags):
    monkeypatch.setenv('EISLEDGER_WORKSPACE', str(tmp_path))
    monkeypatch.setattr(odoo_cli, '_recorded_client', lambda: pytest.fail('no RPC for a rejected selector'))
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', 'inspect', '--candidates', 'purchase', *flags, '--save', 'internal/c.json'])
    with pytest.raises(SystemExit): odoo_cli.main()
    assert 'takes one value per call' in capsys.readouterr().err


def test_tax_menu_sends_only_chosen_account_and_evidenced_filters(tmp_path, monkeypatch, capsys):
    job = tmp_path / 'job'; job.mkdir()
    monkeypatch.setenv('EISLEDGER_JOB_DIR', str(job)); monkeypatch.setenv('EISLEDGER_WORKSPACE', str(tmp_path))
    calls = []
    families = [{'family': 'a' * 8, 'vat_return_effect': ['tax +Total input tax > Invoiced by other taxable persons'],
                 'taxes': [[27, '17% G', 17]], 'has_more': False} for _ in range(12)]
    class Client:
        def execute_kw(self, *args):
            calls.append(args)
            return {'candidate_context': {'direction': 'purchase', 'tax_menu': {'state': 'observed', 'families': families,
                    'defaults': [{'id': 51, 'name': '17% S'}]}}}
    monkeypatch.setattr(odoo_cli, '_recorded_client', lambda: Client())
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', 'inspect', '--candidates', 'purchase', '--tax-menu', '--account-ids', '77',
                                      '--tax-rate', '17', '--limit', '3', '--save', 'internal/taxes.json'])
    odoo_cli.main(); menu = json.loads(capsys.readouterr().out)['candidate_context']['tax_menu']
    assert calls[0][2] == [{'candidate_context': {'direction': 'purchase', 'account_ids': [77], 'tax_menu': {'rate': 17}},
                            'limit': 3, 'after': 0}]
    assert len(menu['families']) == 12
    assert menu['families'][0]['next_argv'] == ['eisledger-odoo', 'inspect', '--candidates', 'purchase', '--tax-family', 'a' * 8,
        '--account-ids', '77', '--tax-rate', '17', '--save', 'internal/tax-aaaaaaaa.json']
    assert 'work line --tax ID' in menu['post_with']
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', 'inspect', '--candidates', 'purchase', '--tax-menu', '--partner-name', 'X',
                                      '--save', 'internal/t2.json'])
    with pytest.raises(SystemExit): odoo_cli.main()
    assert len(calls) == 1


def test_account_menu_is_an_on_demand_standalone_read(tmp_path, monkeypatch, capsys):
    job = tmp_path / 'job'; job.mkdir()
    monkeypatch.setenv('EISLEDGER_JOB_DIR', str(job)); monkeypatch.setenv('EISLEDGER_WORKSPACE', str(tmp_path))
    calls = []
    kinds = [[str(60 + i), 'Kind ' + str(i), i, [['6' + str(i) + '1', 'Group', 1, [['6' + str(i) + '11', 'Parent', 1]]]]] for i in range(12)]
    class Client:
        def execute_kw(self, *args):
            calls.append(args)
            return {'candidate_context': {'direction': 'purchase', 'accounting_date': '2026-08-31',
                    'account_menu': {'state': 'resolved', 'year': 2026, 'purchase': kinds}}}
    monkeypatch.setattr(odoo_cli, '_recorded_client', lambda: Client())
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', 'inspect', '--candidates', 'purchase', '--account-menu',
                                      '--accounting-date', '2026-08-31', '--limit', '3', '--save', 'internal/menu.json'])
    odoo_cli.main(); value = json.loads(capsys.readouterr().out)
    assert calls[0][2] == [{'candidate_context': {'direction': 'purchase', 'account_menu': True, 'accounting_date': '2026-08-31'},
                            'limit': 3, 'after': 0}]
    assert value['candidate_context']['account_menu']['purchase'] == kinds
    for extra in (['--chart', '61'], ['--tax-menu'], ['--account-ids', '7']):
        monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', 'inspect', '--candidates', 'purchase', '--account-menu', *extra,
                                          '--save', 'internal/menu-x.json'])
        with pytest.raises(SystemExit): odoo_cli.main()
    assert len(calls) == 1
