"""Text completion must preserve the existing evidence and readiness boundary."""
import hashlib
import json
import sys
import pytest

from eisledger.workbench_decisions import prepare, compose
from eisledger.workbench_commands import WorkCommandError, compile_commands
from eisledger.source_identifiers import snapshot_sources, save_catalog


def fixture(tmp_path, blocked=False):
    workspace=tmp_path/'workspace';(workspace/'inbox').mkdir(parents=True);(workspace/'internal').mkdir()
    job=tmp_path/'job';(job/'document-extraction').mkdir(parents=True)
    raw=b'Original native test source';(workspace/'inbox/invoice.pdf').write_bytes(raw)
    source={'source_path':'inbox/invoice.pdf','sha256':hashlib.sha256(raw).hexdigest(),
            'embedded_text_path':'invoice.txt','page_count':2,'status':'partial','warnings':['Review page 2']}
    (job/'document-extraction/invoice.txt').write_text('Invoice 000123/26\nMutually exclusive fees: 50 or 80\n')
    (job/'document-extraction.json').write_text(json.dumps({'attachments':[source]}))
    (job/'job.json').write_text(json.dumps({'message':{'message_id':'<fixture>'}}))
    save_catalog(snapshot_sources(job/'document-extraction.json',workspace),job)
    receipt={'key':'invoice-v1','state':'verified','request_sha256':'b'*64,
        'sources':[{'reference':source['source_path'],'sha256':source['sha256']}],
        'readbacks':[{'model':'account.move','records':[{'id':7,'ref':'000123/26','state':'posted'}]}]}
    rows=[receipt]
    if blocked:rows.append({**receipt,'key':'invoice-blocked','state':'blocked','blockers':[{'reason':'ambiguous_source'}]})
    (workspace/'internal/receipts.json').write_text(json.dumps({'receipts':rows}))
    settlement={'reports':[{'kind':'vat','model':'lu.vat.declaration','record_id':1,
        'scope':{'period_start':'2026-01-01','period_end':'2026-03-31','filing_frequency':'quarterly'},
        'blockers':[{'reason':'missing_native_configuration','owner':'configuration'}]}]}
    (workspace/'internal/settlement.json').write_text(json.dumps(settlement))
    (workspace/'internal/reply.txt').write_text('Please confirm which of the two source fees applies.\nOther supported work is retained.\n')
    bundle=prepare(job,workspace,'internal/settlement.json',['internal/receipts.json'],'internal/prepared')
    return job,workspace,bundle


COMMANDS='''document 1 --archive purchase_invoices/2026 --disposition needs_review --assessment 'Invoice posted; conflicting printed fees preserved for review' --pages 1 --unreadable 2 --fact reference s1-embedded:L1:T2
native N1 --owner internal_configuration --message 'Native report configuration missing, internal work remains'
exception fees --owner client --source 1 --message 'Which printed fee applies: 50 or 80?'
scope S1 --state preparing --assessment 'Native Q1 draft retained with actual configuration blocker' --blocker fees
check S1 period_confirmed passed --evidence internal/settlement.json
note comparison 'No independent amounts calculated; original native posting read back'
review 'Source page 1 reviewed, page 2 unreadable; no artifact previews available, professional review not performed'
action 'Posted supported invoice through native Odoo'
missing 'Which of the two printed fees applies?'
risk 'Internal native configuration prevents report preparation'
status needs_client_input
reply --subject 'Source fee clarification' --body internal/reply.txt
'''


def test_full_text_completion_reuses_sources_receipts_all_scopes_and_unknown_checks(tmp_path):
    job,root,bundle=fixture(tmp_path)
    result=compose(job,root,bundle['bundle']['path'],COMMANDS.encode(),'internal/finish')
    assert result['valid'] and result['sources']==1 and result['scopes']==1
    audit=json.loads((root/result['audit']['path']).read_text());doc=audit['documents'][0]
    assert doc['facts']['reference']['value']=='000123/26'
    assert doc['native_receipts'][0]['readback_records']==[{'model':'account.move','ids':[7]}]
    assert doc['reviewed_pages']==[1] and doc['unreadable_pages']==[2]
    assert (root/doc['archive_path']).read_bytes()==(root/'inbox/invoice.pdf').read_bytes()
    final=json.loads((root/result['handoff']['result_path']).read_text());case=final['filing_preparations'][0]
    assert case['state']=='preparing' and len(case['blockers'])==2
    assert len(case['checks'])==7 and sum(c['status']=='unknown' for c in case['checks'])==6
    assert final['reply']['body']==(root/'internal/reply.txt').read_text()
    assert final['summary']['odoo_records'][0]['reference']=='000123/26'
    assert result['exception_counts']['client']==1 and result['exception_counts']['internal_configuration']==1
    assert hashlib.sha256((root/result['decisions']['path']).read_bytes()).hexdigest()==result['decisions']['sha256']


@pytest.mark.parametrize('change', ['source','receipt','settlement','scaffold','missing_source','missing_scope','missing_native_owner','invented_pass','unreviewed_page','wrong_source_handle','duplicate_status','traversal','bad_archive','missing_review'])
def test_rejected_completion_dispatches_nothing_and_archives_nothing(tmp_path,change):
    job,root,bundle=fixture(tmp_path);text=COMMANDS
    if change=='source':(root/'inbox/invoice.pdf').write_bytes(b'Changed source')
    if change=='receipt':(root/'internal/receipts.json').write_text('{}')
    if change=='settlement':(root/'internal/settlement.json').write_text('{}')
    if change=='scaffold':(root/'internal/prepared/scaffold-scoped.json').write_text('{}')
    if change=='missing_source':text='\n'.join(l for l in text.splitlines() if not l.startswith('document'))
    if change=='missing_scope':text='\n'.join(l for l in text.splitlines() if not l.startswith('scope'))
    if change=='missing_native_owner':text='\n'.join(l for l in text.splitlines() if not l.startswith('native'))
    if change=='missing_review':text='\n'.join(l for l in text.splitlines() if not l.startswith('review'))
    if change=='invented_pass':text=text.replace('passed --evidence internal/settlement.json','passed')
    if change=='unreviewed_page':text=text.replace('--pages 1','--pages 3')
    if change=='wrong_source_handle':text=text.replace('s1-embedded:L1:T2','s2-embedded:L1:T2')
    if change=='duplicate_status':text+='status needs_client_input\n'
    if change=='traversal':text+='exception invalid --owner internal_helper --message test --evidence ../secret\n'
    if change=='bad_archive':text=text.replace('purchase_invoices/2026','guessed/2026')
    with pytest.raises(WorkCommandError):compose(job,root,bundle['bundle']['path'],text.encode(),'internal/failure')
    assert not (root/'archive').exists()
    failure=json.loads((root/'internal/failure/failure.json').read_text())
    assert failure['ledger_dispatch']=='not_called' and failure['retried'] is False
    assert (root/'internal/failure/commands.txt').read_bytes()==text.encode()


def test_blocked_native_receipt_requires_exception_and_cannot_become_verified_reference(tmp_path):
    job,root,bundle=fixture(tmp_path,blocked=True)
    assert bundle['outcomes']['O1']['key']=='invoice-blocked'
    with pytest.raises(WorkCommandError,match='outcomes'):
        compose(job,root,bundle['bundle']['path'],COMMANDS.encode(),'internal/missing-outcome')
    text=COMMANDS+'outcome O1 --exception fees\n'
    final=compose(job,root,bundle['bundle']['path'],text.encode(),'internal/resolved')
    audit=json.loads((root/final['audit']['path']).read_text())
    assert audit['exceptions'][-1]['native_outcome']['receipt']['state']=='blocked'
    result=json.loads((root/final['handoff']['result_path']).read_text())
    assert len(result['summary']['odoo_records'])==1


def test_pinned_delta_changes_only_explicit_judgment_preserves_receipts_and_lineage(tmp_path):
    job,root,bundle=fixture(tmp_path)
    first=compose(job,root,bundle['bundle']['path'],COMMANDS.encode(),'internal/first')
    second=compose(job,root,bundle['bundle']['path'],b"note extra 'Additional explicit comparison'\n",'internal/second',
        previous=first['decisions']['path'],previous_sha256=first['decisions']['sha256'])
    checkpoint=json.loads((root/second['decisions']['path']).read_text())
    assert checkpoint['previous']==first['decisions'] and len(checkpoint['decisions']['notes'])==2
    assert checkpoint['decisions']['exceptions']['fees']['owner']=='client'
    with pytest.raises(WorkCommandError,match='checksum'):
        compose(job,root,bundle['bundle']['path'],b'review changed\n','internal/stale',
            previous=first['decisions']['path'],previous_sha256='0'*64)


def test_cli_completion_has_no_native_client_or_repeat_validation(tmp_path,monkeypatch,capsys):
    from eisledger import odoo_cli
    job,root,bundle=fixture(tmp_path)
    monkeypatch.setenv('EISLEDGER_JOB_DIR',str(job));monkeypatch.setenv('EISLEDGER_WORKSPACE',str(root))
    monkeypatch.setattr(odoo_cli,'_recorded_client',lambda *a,**k:pytest.fail('Local completion cannot call Odoo'))
    (root/'internal/commands.txt').write_text(COMMANDS)
    monkeypatch.setattr(sys,'argv',['eisledger-odoo','decide',bundle['bundle']['path'],str(root/'internal/commands.txt'),'--output','internal/final'])
    odoo_cli.main();result=json.loads(capsys.readouterr().out)
    assert result['valid'] and result['handoff']


def test_work_copy_exposes_existing_exact_handle_without_offset_arithmetic():
    manifest=[{'source_id':1,'source_path':'inbox/source.pdf','sha256':'a'*64}]
    recipe=compile_commands('record exact --source 1 --model res.partner --create --copy name s1-embedded:L1:T2',manifest)['records'][0]
    assert recipe['values']['name']=={'$source':'s1-embedded:L1:T2'}


def test_recorded_exception_reuses_owner_reason_and_summary_without_rewriting(tmp_path):
    from eisledger.workbench_decision_record import record
    job, root, bundle = fixture(tmp_path)
    early = record(job, root, (COMMANDS.splitlines()[0] + "\nexception fees --owner client --source 1 --message 'Which printed fee applies: 50 or 80?'\nexception config --owner internal_configuration --message 'Native configuration remains unresolved'\n").encode(), 'internal/early')
    assert early['recorded_exception_keys'] == ['fees', 'config']
    text = '\n'.join(line for line in COMMANDS.splitlines() if not line.startswith(('document ', 'exception ')))
    text = text.replace("native N1 --owner internal_configuration --message 'Native report configuration missing, internal work remains'", 'native N1 --exception config')
    text = text.replace("--assessment 'Native Q1 draft retained with actual configuration blocker'", '--assessment-exception config')
    text = text.replace("missing 'Which of the two printed fees applies?'", 'missing --exception fees')
    text = text.replace("risk 'Internal native configuration prevents report preparation'", 'risk --exception config')
    result = compose(job, root, bundle['bundle']['path'], text.encode(), 'internal/reuse',
                     previous=early['decisions']['path'], previous_sha256=early['decisions']['sha256'])
    final = json.loads((root / result['handoff']['result_path']).read_text())
    assert final['summary']['missing_information'] == ['Which printed fee applies: 50 or 80?']
    assert final['summary']['risks'] == ['Native configuration remains unresolved']
    case = final['filing_preparations'][0]
    assert case['assessment'] == 'Native configuration remains unresolved' and case['state'] == 'preparing'
    assert sum(c['status'] == 'unknown' for c in case['checks']) == 6
    audit = json.loads((root / result['audit']['path']).read_text())
    native = next(e for e in audit['exceptions'] if e['code'] == 'N1')
    assert native['owner'] == 'internal_configuration' and native['reason'] == 'Native configuration remains unresolved'
    checkpoint = json.loads((root / result['decisions']['path']).read_text())
    assert checkpoint['decisions']['native']['N1'] == {'exception': 'config'}
    assert checkpoint['decisions']['missing'] == [{'exception': 'fees'}]


def test_early_review_is_retained_source_note_and_cannot_supply_final_review(tmp_path):
    from eisledger.workbench_decision_record import record
    job, root, bundle = fixture(tmp_path)
    early = record(job, root, (COMMANDS.splitlines()[0] + "\nreview 'Page 1 reviewed; page 2 unreadable'\n").encode(), 'internal/early-review')
    checkpoint = json.loads((root / early['decisions']['path']).read_text())
    assert checkpoint['decisions']['review'] is None
    assert checkpoint['decisions']['notes']['source_review_limits'] == early['source_review_limits']
    text = '\n'.join(line for line in COMMANDS.splitlines() if not line.startswith(('document ', 'review ')))
    with pytest.raises(WorkCommandError, match='Supply review limits'):
        compose(job, root, bundle['bundle']['path'], text.encode(), 'internal/missing-final-review',
                previous=early['decisions']['path'], previous_sha256=early['decisions']['sha256'])
    result = compose(job, root, bundle['bundle']['path'], (text + "\nreview 'Actual completion coverage limits'\n").encode(), 'internal/with-final-review',
                     previous=early['decisions']['path'], previous_sha256=early['decisions']['sha256'])
    assert result['valid']


@pytest.mark.parametrize('extra', ['missing --exception unknown', "missing text --exception fees",
    "native N1 --exception fees --owner client --message conflict", 'scope S1 --state preparing --assessment-exception unknown'])
def test_exception_references_are_explicit_and_cannot_infer_missing_decisions(tmp_path, extra):
    job, root, bundle = fixture(tmp_path)
    lines = COMMANDS.splitlines()
    # Replace the existing selected record rather than duplicate a singleton.
    prefix = extra.split()[0] + ' '
    text = '\n'.join(l for l in lines if not l.startswith(prefix)) + '\n' + extra + '\n'
    with pytest.raises(WorkCommandError):
        compose(job, root, bundle['bundle']['path'], text.encode(), 'internal/rejected')
    assert not (root / 'archive').exists()


def test_distinct_native_gaps_with_same_reason_are_all_retained(tmp_path):
    job,root,bundle=fixture(tmp_path)
    data=json.loads((root/'internal/settlement.json').read_text())
    data['reports'][0]['blockers']=[{'reason':'unmapped_account','account_id':1},{'reason':'unmapped_account','account_id':2}]
    (root/'internal/settlement.json').write_text(json.dumps(data))
    bundle=prepare(job,root,'internal/settlement.json',['internal/receipts.json'],'internal/reprepared')
    assert len(bundle['native_blockers'])==2
    text=COMMANDS.replace('native N1 ','native N1,N2 ')
    final=compose(job,root,bundle['bundle']['path'],text.encode(),'internal/mapping-finish')
    result=json.loads((root/final['handoff']['result_path']).read_text())
    assert result['filing_preparations'][0]['blockers'][0]['code']=='unmapped_account'
    assert json.loads(result['filing_preparations'][0]['blockers'][0]['message'])['native_gap_handles']==['N1','N2']
    audit=json.loads((root/final['audit']['path']).read_text())
    assert {json.loads(e['native_blocker']['message'])['account_id'] for e in audit['exceptions'] if 'native_blocker' in e}=={1,2}


def test_condition_checkpoint_blocks_unknown_work_without_rpc_and_pins_evidence(tmp_path):
    from eisledger.workbench_decision_record import record
    from eisledger.workbench_commands import run_commands
    job, root, bundle = fixture(tmp_path)
    early = record(job, root, b"condition deduction --state unknown --scope 'August purchase entitlement' --reason 'Missing evidence'\n", 'internal/conditions')
    commands = b'record selected --source 1 --model res.partner --create --text name Supplier --depends-on deduction\n'
    def forbidden():
        raise AssertionError('Unresolved condition must not call Odoo')
    with pytest.raises(WorkCommandError, match='Unresolved dependency'):
        run_commands(commands, job, root, 'internal/blocked-work', forbidden, lambda value: value,
                     decisions=early['decisions']['path'], decisions_sha256=early['decisions']['sha256'])
    failure = json.loads((root / 'internal/blocked-work/failure.json').read_text())
    assert failure['ledger_dispatch'] == 'not_called'
    old = early['decisions']
    updated = record(job, root, b"condition deduction --state supported --scope 'August purchase entitlement' --reason 'Reviewed supporting record' --evidence inbox/invoice.pdf\n", 'internal/conditions-supported', previous=old['path'], previous_sha256=old['sha256'])
    assert updated['conditions']['deduction']['state'] == 'supported'
    assert json.loads((root / old['path']).read_text())['decisions']['conditions']['deduction']['state'] == 'unknown'
    (root / 'inbox/invoice.pdf').write_bytes(b'Changed evidence')
    with pytest.raises(WorkCommandError):
        run_commands(commands, job, root, 'internal/changed-evidence', forbidden, lambda value: value,
                     decisions=updated['decisions']['path'], decisions_sha256=updated['decisions']['sha256'])


def test_printed_condition_cannot_be_declared_without_retained_evidence(tmp_path):
    from eisledger.workbench_decision_record import record
    job, root, bundle = fixture(tmp_path)
    with pytest.raises(WorkCommandError, match='retained evidence'):
        record(job, root, b"condition registry --state printed --scope Company --reason Placeholder\n", 'internal/invalid-condition')


def test_identity_provenance_pointer_is_returned_and_resolves_after_pinned_reuse(tmp_path):
    from eisledger.workbench_decision_record import record
    from eisledger.workbench_inspect import saved_projection
    job, root, bundle = fixture(tmp_path)
    text = 'company.name: source <fixture>, inbox/invoice.pdf, hash ' + 'a' * 64 + ', 2026-01-01, document-supported'
    first = record(job, root, ('note field_sources "' + text + '"').encode(), 'internal/identity')
    result = compose(job, root, bundle['bundle']['path'], COMMANDS.encode(), 'internal/finish',
                     previous=first['decisions']['path'], previous_sha256=first['decisions']['sha256'])
    assert result['valid']
    for output in (first, result):
        provenance = output['provenance']
        assert provenance['state'] == 'retained' and provenance['evidence'] == output['decisions']
        view = saved_projection(root, provenance['evidence']['path'], [provenance['exact_pointer']], provenance['evidence']['sha256'])
        assert view['selected'][provenance['exact_pointer']] == text


def test_final_receipt_veto_replaces_successful_composition_instruction(tmp_path, monkeypatch, capsys):
    from eisledger import odoo_cli, workbench_decisions, odoo_receipts
    job = tmp_path / 'job'; job.mkdir()
    commands = tmp_path / 'commands.txt'; commands.write_text('retained authored decisions')
    (tmp_path/'internal').mkdir(); (tmp_path/'internal/bundle.json').write_text('{}')
    monkeypatch.setenv('EISLEDGER_JOB_DIR', str(job))
    monkeypatch.setenv('EISLEDGER_WORKSPACE', str(tmp_path))
    monkeypatch.setattr(workbench_decisions, 'compose', lambda *a, **k: {
        'valid': True, 'handoff': {'result_path': 'internal/result.json'},
        'next_action': 'Handoff validated. Finish the response.'})
    monkeypatch.setattr(workbench_decisions, 'precheck', lambda *a, **k: None)
    monkeypatch.setattr(odoo_receipts, 'feedback', lambda *a, **k: ['Unreviewed failed native call'])
    monkeypatch.setattr(odoo_cli, '_client', lambda *a, **k: pytest.fail('Local receipt veto must not query Odoo'))
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', 'decide', 'internal/bundle.json',
                                    str(commands), '--output', 'internal/finish'])
    with pytest.raises(SystemExit) as stopped:
        odoo_cli.main()
    assert stopped.value.code == 1
    value = json.loads(capsys.readouterr().out)
    assert value['valid'] is False and 'handoff' not in value
    assert value['issues'] == ['Unreviewed failed native call']
    assert 'Handoff validated' not in value['next_action']
    assert 'receipt-review' in value['next_action']
