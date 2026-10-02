"""Stdin routing retains exact evidence; all tests are offline temporary state."""
import hashlib
import io
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

from eisledger import odoo_cli
from eisledger.odoo_evidence import MAX_JSON_BYTES, read_json_file
from eisledger.workbench_operator_input import STDIN_ARGUMENTS, retain_stdin, route_stdin


class Parser:
    def error(self, message):
        raise ValueError(message)


def cli(monkeypatch, workspace, arguments, raw):
    monkeypatch.setenv('EISLEDGER_WORKSPACE', str(workspace))
    monkeypatch.setenv('EISLEDGER_JOB_DIR', str(workspace / 'job'))
    (workspace / 'job').mkdir(exist_ok=True)
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', *arguments])
    monkeypatch.setattr(sys, 'stdin', SimpleNamespace(buffer=io.BytesIO(raw)))
    monkeypatch.setattr(odoo_cli, '_client', lambda: pytest.fail('No native client allowed'))
    return odoo_cli.main()


@pytest.mark.parametrize('command,attribute', list(STDIN_ARGUMENTS.items()))
def test_each_existing_command_routes_to_exact_retained_file(tmp_path, command, attribute):
    raw=b' { "literal": "000.00\\n\\u00e9", "source": {"id": 7} } \n'
    args=SimpleNamespace(command=command, input_save=Path('internal/operator.json'), prepare=False, template=False)
    setattr(args, attribute, Path('-'))
    route_stdin(args, Parser(), tmp_path, io.BytesIO(raw))
    path=getattr(args, attribute)
    assert path == tmp_path/'internal/operator.json'
    assert path.read_bytes() == raw
    assert read_json_file(path, dict)['literal'] == '000.00\né'
    assert path.stat().st_mode & 0o777 == 0o600
    assert path.parent.stat().st_mode & 0o777 == 0o700


@pytest.mark.parametrize('command,attribute', list(STDIN_ARGUMENTS.items()))
@pytest.mark.parametrize('selected,destination', [(True,None),(False,Path('internal/input.json'))])
def test_invalid_routing_does_not_read_or_create_input(tmp_path,command,attribute,selected,destination):
    args=SimpleNamespace(command=command,input_save=destination)
    setattr(args,attribute,Path('-' if selected else 'ordinary.json'))
    stream=SimpleNamespace(read=lambda *args: pytest.fail('Invalid routing must not read stdin'))
    with pytest.raises(ValueError,match='requires'):
        route_stdin(args,Parser(),tmp_path,stream)
    assert not (tmp_path/'internal').exists()


@pytest.mark.parametrize('raw', [b'{private-secret', b'[]', b'{"a":1,"a":2}',
    b'{"a":1,"\\u0061":2}', b'{"a":{"x":1,"x":2}}', b'{"a":NaN}',
    b'{"a":Infinity}', b'{"a":1e999}', b'{"a":"\xff"}', b'{}'+b' '*(MAX_JSON_BYTES-1)])
def test_invalid_stdin_cli_proves_zero_rpc_and_suppresses_contents(tmp_path,monkeypatch,capsys,raw):
    with pytest.raises(ValueError,match='contents suppressed') as error:
        cli(monkeypatch,tmp_path,['apply','-','--input-save','internal/input.json'],raw)
    assert 'private-secret' not in str(error.value)
    assert not (tmp_path/'internal/input.json').exists()
    assert 'private-secret' not in capsys.readouterr().err
    receipt=list((tmp_path/'job'/'odoo-calls').glob('*.jsonl'))
    assert receipt
    events=[json.loads(line) for line in receipt[0].read_text().splitlines()]
    assert not any(e.get('kind')=='rpc_started' or e.get('event')=='rpc_started' for e in events)
    assert events[-1]['ledger_dispatch']=='not_called'


@pytest.mark.parametrize('destination',['../escape.json','internal/../../escape.json','reports/input.json'])
def test_escape_or_nonprivate_paths_never_dispatch(tmp_path,monkeypatch,destination):
    with pytest.raises(ValueError):
        cli(monkeypatch,tmp_path,['apply','-','--input-save',destination],b'{}')
    assert not (tmp_path/'internal').exists()


def test_symlink_and_existing_input_refused_without_native_dispatch(tmp_path,monkeypatch):
    (tmp_path/'internal').mkdir()
    p=tmp_path/'internal/input.json'; p.write_bytes(b'prior evidence')
    with pytest.raises(FileExistsError):
        cli(monkeypatch,tmp_path,['apply','-','--input-save',str(p)],b'{}')
    assert p.read_bytes()==b'prior evidence'
    p.unlink();p.symlink_to(tmp_path/'missing.json')
    with pytest.raises(ValueError,match='symlinks'):
        cli(monkeypatch,tmp_path,['apply','-','--input-save',str(p)],b'{}')
    assert p.is_symlink()


def test_full_size_valid_object_retained_without_reformatting(tmp_path):
    raw=b'{}'+b' '*(MAX_JSON_BYTES-2)
    p=retain_stdin(tmp_path,Path('internal/full.json'),io.BytesIO(raw))
    assert p.read_bytes()==raw


def test_text_only_stdin_retains_exact_utf8_and_checks_encoded_byte_limit(tmp_path):
    text=' {"literal":"é € 000.00"} \n'
    p=retain_stdin(tmp_path,Path('internal/text.json'),io.StringIO(text))
    assert p.read_bytes()==text.encode('utf-8')
    oversized='{"literal":"'+'€'*(MAX_JSON_BYTES//3)+'"}'
    with pytest.raises(ValueError,match='4 MiB'):
        retain_stdin(tmp_path,Path('internal/oversized.json'),io.StringIO(oversized))
    assert not (tmp_path/'internal/oversized.json').exists()


def test_text_only_cli_fallback_remains_local_and_uses_utf8_evidence(tmp_path,monkeypatch,capsys):
    cli(monkeypatch,tmp_path,['workbench-help','input'],b'')
    capsys.readouterr()
    monkeypatch.setattr(sys,'argv',['eisledger-odoo','apply','-', '--input-save','internal/text.json'])
    monkeypatch.setattr(sys,'stdin',io.StringIO('{"operations":[]}\n'))
    with pytest.raises(ValueError):
        odoo_cli.main()  # Existing semantic validator rejects empty operations.
    assert (tmp_path/'internal/text.json').read_bytes()==b'{"operations":[]}\n'


@pytest.mark.parametrize('stream',[io.StringIO('{"secret":"\ud800"}'),SimpleNamespace(read=lambda size:None)])
def test_invalid_text_or_stream_type_has_clear_suppressed_local_error(tmp_path,stream):
    with pytest.raises(ValueError,match='contents suppressed'):
        retain_stdin(tmp_path,Path('internal/input.json'),stream)
    assert not (tmp_path/'internal/input.json').exists()


def test_atomic_publication_fsyncs_data_and_directory_and_preserves_racing_file(tmp_path,monkeypatch):
    from eisledger import workbench_operator_input as helper
    real_sync=os.fsync; real_link=os.link; sync=[]
    def fsync(fd):
        sync.append(fd);real_sync(fd)
    monkeypatch.setattr(helper.os,'fsync',fsync)
    p=retain_stdin(tmp_path,Path('internal/input.json'),io.BytesIO(b'{}\n'))
    assert len(sync)==2 and p.read_bytes()==b'{}\n'
    def race(source,target):
        Path(target).write_bytes(b'concurrent immutable evidence')
        real_link(source,target)
    monkeypatch.setattr(helper.os,'link',race)
    with pytest.raises(FileExistsError):
        retain_stdin(tmp_path,Path('internal/race.json'),io.BytesIO(b'{}'))
    assert (tmp_path/'internal/race.json').read_bytes()==b'concurrent immutable evidence'
    assert not list((tmp_path/'internal').glob('.operator-input-*'))


def test_failed_data_fsync_publishes_nothing_and_never_dispatches(tmp_path,monkeypatch):
    from eisledger import workbench_operator_input as helper
    def fail(fd):
        raise OSError('Cannot durably retain operator input')
    monkeypatch.setattr(helper.os,'fsync',fail)
    with pytest.raises(OSError,match='durably'):
        cli(monkeypatch,tmp_path,['apply','-','--input-save','internal/input.json'],b'{}')
    assert not (tmp_path/'internal/input.json').exists()
    assert not list((tmp_path/'internal').glob('.operator-input-*'))


def test_source_audit_real_local_composition_binds_retained_operator_path(tmp_path,monkeypatch,capsys):
    job=tmp_path/'job';job.mkdir();(tmp_path/'inbox').mkdir()
    raw=b'exact source bytes'; (tmp_path/'inbox/source.pdf').write_bytes(raw)
    sha=hashlib.sha256(raw).hexdigest()
    (job/'job.json').write_text(json.dumps({'message':{'message_id':'<test>'}}))
    (job/'document-extraction.json').write_text(json.dumps({'attachments':[{'source_path':'inbox/source.pdf','sha256':sha,'page_count':1,'status':'complete','warnings':[]}]}))
    plan={'documents':[{'source_id':1,'archive_path':'archive/needs_review/undated/source.pdf',
        'disposition':'Retained unresolved source fact','reviewed_pages':[1], 'unreadable_pages':[], 'native_receipts':[],
        'facts':{'assessment':'Source fact contradicts the separate contract; treatment remains unresolved.'}}],
        'checks':{'source_review':'Actual page reviewed'},'exceptions':[{'owner':'client','reason':'Which source contract applies?'}],
        'scope_assessment':{'supported':'Unchanged source retained'},'review_limits':{'expert_review':'not performed'}}
    raw_plan=(json.dumps(plan,ensure_ascii=False,indent=1)+'\n').encode()
    cli(monkeypatch,tmp_path,['source-audit','-','--input-save','internal/operator-plan.json','--output','internal/audit.json'],raw_plan)
    result=json.loads(capsys.readouterr().out)
    audit=json.loads((tmp_path/result['audit']['path']).read_text())
    assert audit['operator_selection']=={'path':'internal/operator-plan.json','sha256':hashlib.sha256(raw_plan).hexdigest()}
    assert (tmp_path/'internal/operator-plan.json').read_bytes()==raw_plan
    assert (tmp_path/'archive/needs_review/undated/source.pdf').read_bytes()==raw


def test_result_compose_real_local_command_uses_retained_decisions(tmp_path,monkeypatch,capsys):
    from eisledger.workbench_artifacts import result_scaffold
    result_scaffold({'reports':[]},tmp_path,'internal/scaffold.json')
    scaffold=json.loads((tmp_path/'internal/scaffold.json').read_text())
    decisions={'status':'needs_client_input','reply':{'subject':'Source conflict','body':'Please clarify the conflicting source contract.'},
        'summary':{**scaffold['summary'],'risks':[],'missing_information':['Which source contract applies?']},'cases':[]}
    raw=(json.dumps(decisions,indent=1)+'\n').encode()
    cli(monkeypatch,tmp_path,['result-compose',str(tmp_path/'internal/scaffold.json'),'-',
        '--input-save','internal/decisions.json','--output','internal/result.json'],raw)
    result=json.loads(capsys.readouterr().out)
    assert result['valid'] is True
    assert (tmp_path/'internal/decisions.json').read_bytes()==raw
    composed=json.loads((tmp_path/'internal/result.json').read_text())
    assert composed['reply']==decisions['reply'] and composed['status']=='needs_client_input'


def test_help_discloses_stdin_without_echoing_or_schema_duplication():
    from eisledger.workbench_help import help_contract
    help=help_contract('input')
    assert 'quoted heredoc' in help['efficiency']
    assert '--input-save' in help['routing']
    assert 'input' in help_contract()['topics']


def test_inspect_stdin_forwards_same_native_query_only_after_exact_retention(tmp_path,monkeypatch,capsys):
    raw=b'{"model":"res.partner","fields":["name"],"domain":[["name","=","Exact source"]]}\n'
    calls=[]
    def execute(model,method,args,kwargs):
        assert (tmp_path/'internal/query.json').read_bytes()==raw
        calls.append((model,method,args,kwargs))
        return {'records':[{'id':17,'name':'Exact source'}]}
    monkeypatch.setattr(odoo_cli,'_recorded_client',lambda:SimpleNamespace(execute_kw=execute))
    cli(monkeypatch,tmp_path,['inspect','--query-file','-','--input-save','internal/query.json'],raw)
    assert calls==[('eisledger.accounting.workbench','inspect',
        [{**json.loads(raw),'limit':20,'after':0}],{})]
    assert json.loads(capsys.readouterr().out)['records'][0]['id']==17


@pytest.mark.parametrize('arguments',[
    ['apply','ordinary.json','--input-save','internal/input.json'],
    ['apply','-'],
    ['intake','--prepare','bundle.json','-','--input-save','internal/input.json','--output','internal/output'],
    ['source-audit','--template','-','--input-save','internal/input.json','--output','internal/output'],
])
def test_cli_rejects_unsupported_stdin_combinations_before_native_or_retention(tmp_path,monkeypatch,arguments):
    with pytest.raises(SystemExit) as exc:
        cli(monkeypatch,tmp_path,arguments,b'{}')
    assert exc.value.code==2
    assert not (tmp_path/'internal').exists()
