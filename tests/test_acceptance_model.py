from pathlib import Path

import pytest

from eisledger.agent_runner import _codex_command, codex_execution_profile


def test_default_keeps_production_sol(monkeypatch):
    monkeypatch.delenv('EISLEDGER_ACCEPTANCE_CODEX_MODEL', raising=False)
    monkeypatch.delenv('EISLEDGER_ACCEPTANCE_CODEX_REASONING_EFFORT', raising=False)
    assert codex_execution_profile() == ('gpt-6.1-sol', 'medium')


@pytest.mark.parametrize('simulation,mail', [('0', 'mock'), ('1', 'imap'), ('', '')])
def test_luna_refused_outside_simulation(monkeypatch, simulation, mail):
    monkeypatch.setenv('EISLEDGER_ACCEPTANCE_CODEX_MODEL', 'gpt-5.6-luna')
    monkeypatch.setenv('EISLEDGER_SIMULATION_MODE', simulation)
    monkeypatch.setenv('EISLEDGER_MAIL_MODE', mail)
    with pytest.raises(ValueError, match='mock-mail simulation'):
        codex_execution_profile()


@pytest.mark.parametrize('model,effort', [('gpt-5.6-luna','low'), ('gpt-5.6-luna','max'), ('gpt-5.6-sol','low')])
def test_comparison_keeps_visual_inputs(monkeypatch, model, effort):
    monkeypatch.setenv('EISLEDGER_ACCEPTANCE_CODEX_MODEL', model)
    monkeypatch.setenv('EISLEDGER_ACCEPTANCE_CODEX_REASONING_EFFORT', effort)
    monkeypatch.setenv('EISLEDGER_SIMULATION_MODE', '1')
    monkeypatch.setenv('EISLEDGER_MAIL_MODE', 'mock')
    command = _codex_command(Path('/run/job/final.json'), Path('/workspace'),
                             (Path('/run/job/page.jpg'),))
    assert command[command.index('--model') + 1] == model
    assert command[command.index('-c') + 1] == f'model_reasoning_effort="{effort}"'
    assert command[command.index('--image') + 1] == '/run/job/page.jpg'
    assert command[-1] == '-'


def test_unknown_comparison_model_refused(monkeypatch):
    monkeypatch.setenv('EISLEDGER_ACCEPTANCE_CODEX_MODEL', 'unreviewed-model')
    with pytest.raises(ValueError, match='Unsupported acceptance'):
        codex_execution_profile()


@pytest.mark.parametrize('model,effort', [('gpt-5.6-luna','low'), ('gpt-5.6-luna','max'), ('gpt-5.6-sol','low')])
def test_runtime_forwards_comparison_without_extra_mounts(tmp_path, monkeypatch, model, effort):
    from unittest.mock import MagicMock
    import docker
    from eisledger.runtime import DockerAgentRuntime

    monkeypatch.setenv('EISLEDGER_ACCEPTANCE_CODEX_MODEL', model)
    monkeypatch.setenv('EISLEDGER_ACCEPTANCE_CODEX_REASONING_EFFORT', effort)
    monkeypatch.setenv('EISLEDGER_SIMULATION_MODE', '1')
    monkeypatch.setenv('EISLEDGER_MAIL_MODE', 'mock')
    client = MagicMock()
    monkeypatch.setattr(docker, 'from_env', lambda: client)
    client.containers.create.return_value.wait.return_value = {'StatusCode': 0}
    (tmp_path / 'result.json').write_text('{}')
    profile = tmp_path / 'codex'
    profile.mkdir()
    runtime = DockerAgentRuntime('agent:test', 'codex', 'isolated-test', None, 30,
                                 profile, profile)
    assert runtime.run(tmp_path / 'job.json', tmp_path, tmp_path / 'workspace') == {}
    kwargs = client.containers.create.call_args.kwargs
    assert kwargs['environment']['EISLEDGER_ACCEPTANCE_CODEX_MODEL'] == model
    assert kwargs['environment']['EISLEDGER_ACCEPTANCE_CODEX_REASONING_EFFORT'] == effort
    assert kwargs['network'] == 'isolated-test'
    assert {m['bind'] for m in kwargs['volumes'].values()} == {'/workspace', '/run/job', '/run/codex'}
    assert not any('POSTGRES' in key or 'PASSWORD' in key for key in kwargs['environment'])


def test_effort_alone_cannot_change_production_profile(monkeypatch):
    monkeypatch.delenv('EISLEDGER_ACCEPTANCE_CODEX_MODEL', raising=False)
    monkeypatch.setenv('EISLEDGER_ACCEPTANCE_CODEX_REASONING_EFFORT', 'max')
    with pytest.raises(ValueError): codex_execution_profile()


@pytest.mark.parametrize('effort', ['typo', 'ultra', 'high'])
def test_unreviewed_comparison_effort_fails_closed(monkeypatch, effort):
    monkeypatch.setenv('EISLEDGER_ACCEPTANCE_CODEX_MODEL', 'gpt-5.6-luna')
    monkeypatch.setenv('EISLEDGER_ACCEPTANCE_CODEX_REASONING_EFFORT', effort)
    with pytest.raises(ValueError): codex_execution_profile()
