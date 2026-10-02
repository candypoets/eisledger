import json
from types import SimpleNamespace

from eisledger.runtime import DockerAgentRuntime


def test_agent_scratch_capacity_preserves_memory_and_security_limits(tmp_path, monkeypatch):
    import docker

    captured = {}
    container = SimpleNamespace(start=lambda: None, wait=lambda **_: {'StatusCode': 0},
                                remove=lambda **_: None)

    def create(**kwargs):
        captured.update(kwargs)
        return container

    monkeypatch.setattr(docker, 'from_env', lambda: SimpleNamespace(
        containers=SimpleNamespace(create=create), close=lambda: None))
    (tmp_path / 'result.json').write_text(json.dumps({'ok': True}))
    runtime = DockerAgentRuntime('test-image', 'deterministic', 'none', None,
                                 30, tmp_path, tmp_path)
    assert runtime.run(tmp_path / 'job.json', tmp_path, tmp_path) == {'ok': True}
    assert captured['tmpfs'] == {'/tmp': 'rw,noexec,nosuid,size=512m'}
    assert captured['mem_limit'] == '1g'
    assert captured['read_only'] is True
    assert captured['cap_drop'] == ['ALL']
    assert captured['security_opt'] == ['no-new-privileges:true']
    assert captured['network_mode'] == 'none'
    assert set(v['bind'] for v in captured['volumes'].values()) <= {'/workspace', '/run/job'}


def test_trusted_specialist_profile_mounts_provider_files_without_exposing_keys(tmp_path, monkeypatch):
    import docker

    captured = {}
    container = SimpleNamespace(start=lambda: None, wait=lambda **_: {'StatusCode': 0}, remove=lambda **_: None)

    def create(**kwargs):
        captured.update(kwargs)
        return container

    monkeypatch.setattr(docker, 'from_env', lambda: SimpleNamespace(
        containers=SimpleNamespace(create=create), close=lambda: None))
    (tmp_path / 'result.json').write_text(json.dumps({'ok': True}))
    keys = {'typesafe': tmp_path / 'typesafe.key', 'openrouter': tmp_path / 'openrouter.key'}
    runtime = DockerAgentRuntime('test-image', 'deterministic', 'none', None, 30, tmp_path, tmp_path,
                                 specialist_tools=True, provider_key_files=keys)
    runtime.run(tmp_path / 'job.json', tmp_path, tmp_path)
    assert captured['environment']['EISLEDGER_SPECIALIST_TOOLS'] == '1'
    assert captured['environment']['EISLEDGER_TYPESAFE_KEY_FILE'] == '/run/secrets/typesafe.key'
    assert captured['environment']['EISLEDGER_OPENROUTER_KEY_FILE'] == '/run/secrets/openrouter.key'
    for kind, path in keys.items():
        assert captured['volumes'][str(path)] == {'bind': '/run/secrets/' + kind + '.key', 'mode': 'ro'}
    assert not any('API_KEY' in name for name in captured['environment'])
