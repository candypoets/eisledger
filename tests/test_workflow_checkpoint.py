from pathlib import Path

import pytest
from eisledger.agent_runner import _codex_command, RESULT_SCHEMA
from eisledger.workflow_checkpoint import validate_checkpoint


def checkpoint():
    return dict(phase='process', completed=[], records=[], evidence=[],
                affected_periods=[], unresolved=[], preparation_handoff=[])


def test_checkpoint_never_accepts_client_reply_or_wrong_phase():
    validate_checkpoint(checkpoint(), 'process')
    with pytest.raises(ValueError): validate_checkpoint(dict(checkpoint(), reply={}), 'process')
    with pytest.raises(ValueError): validate_checkpoint(checkpoint(), 'reconcile')
    with pytest.raises(ValueError): validate_checkpoint({'phase':'process'}, 'process')


@pytest.mark.parametrize('name', ['process','reconcile','final','correct-1','correct-2'])
def test_schema_matches_pass_not_session_presence(name, tmp_path):
    final=tmp_path/f'codex-{name}.json'
    command=_codex_command(final, Path('/workspace'), session_id='11111111-1111-4111-8111-111111111111')
    expected=tmp_path/'codex-checkpoint.schema.json' if name in {'process','reconcile'} else RESULT_SCHEMA
    assert command[command.index('--output-schema')+1]==str(expected)
