import hashlib
import json
from pathlib import Path
import pytest
from eisledger.result_handoff import resolve_handoff, ResultHandoff
from eisledger.agent_runner import _codex_prompt, _codex_command


def setup(tmp_path):
    workspace=tmp_path/'workspace';workspace.mkdir();(workspace/'internal').mkdir()
    source=workspace/'internal/result.json';source.write_text('{"schema_version":2,"status":"needs_client_input"}')
    final=tmp_path/'codex-final.json'
    final.write_text(json.dumps({'schema_version':1,'result_path':'internal/result.json',
        'sha256':hashlib.sha256(source.read_bytes()).hexdigest()}))
    return workspace,source,final


def test_handoff_preserves_complete_payload_and_original_receipt(tmp_path):
    workspace,source,final=setup(tmp_path)
    receipt=final.read_bytes()
    resolve_handoff(final,workspace)
    assert final.read_bytes()==source.read_bytes()
    assert (tmp_path/'codex-final.handoff.json').read_bytes()==receipt


def test_changed_bytes_missing_or_escaping_file_cannot_be_accepted(tmp_path):
    workspace,source,final=setup(tmp_path)
    source.write_text('{"different":true}')
    with pytest.raises(ValueError,match='checksum'):
        resolve_handoff(final,workspace)
    assert not (tmp_path/'codex-final.handoff.json').exists()
    for path in ['../result.json','archive/result.json','/workspace/internal/../source']:
        with pytest.raises(ValueError):
            ResultHandoff(schema_version=1,result_path=path,sha256='a'*64)


def test_symlink_result_is_rejected(tmp_path):
    workspace,source,final=setup(tmp_path)
    content=source.read_bytes();source.unlink()
    outside=tmp_path/'outside.json';outside.write_bytes(content);source.symlink_to(outside)
    with pytest.raises(ValueError,match='Symlink'):
        resolve_handoff(final,workspace)


def test_handoff_uses_same_complete_contract_with_small_final_message():
    prompt=_codex_prompt({'tenant':{'id':'tnt_test'},'id':'job_test'},None,file_handoff=True)
    assert 'schema_version=2' in prompt and 'only the schema_version=1 file handoff' in prompt
    command=_codex_command(Path('/job/final.json'),Path('/workspace'),output_schema=Path('/job/handoff.schema.json'))
    assert command[command.index('--output-schema')+1]=='/job/handoff.schema.json'
