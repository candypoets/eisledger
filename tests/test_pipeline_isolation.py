"""Runner/session privilege separation and per-session deadlines (no Docker, no setuid).

Every uid switch is mocked: the tests record what would run and keep the test
process's own identity. A real-container check lives outside the suite.
"""
import json
import os
import stat
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from eisledger import codex_workflow
from eisledger.pipeline import isolation, limits
from eisledger.pipeline import runner as runner_module
from eisledger.pipeline import sessions
from eisledger.runtime import DockerAgentRuntime
from test_pipeline_core import COMPANY, DONE, REPLY, World, good


@pytest.fixture(autouse=True)
def _isolation_off(monkeypatch):
    monkeypatch.setattr(isolation, '_active', False)
    monkeypatch.setenv('EISLEDGER_AGENT_TIMEOUT_SECONDS', '120')
    monkeypatch.delenv('EISLEDGER_PIPELINE_TIMEOUT_SECONDS', raising=False)


class Ids:
    """Records setgroups/setresgid/setresuid/seteuid/umask instead of calling them."""

    def __init__(self, monkeypatch, euid=0):
        self.calls = []
        monkeypatch.setattr(os, 'geteuid', lambda: euid)
        for name in ('setgroups', 'setresgid', 'setresuid', 'seteuid', 'umask'):
            monkeypatch.setattr(os, name, lambda *a, _n=name: self.calls.append((_n, *a)))


@pytest.fixture
def active(monkeypatch):
    """Isolation on, but chown / session helpers / preexec recorded, never executed."""
    record = SimpleNamespace(chown=[], helpers=[], spawns=[])
    monkeypatch.setattr(isolation, '_active', True)
    monkeypatch.setattr(os, 'chown', lambda path, uid, gid: record.chown.append((Path(path), uid, gid)))
    monkeypatch.setattr(isolation, '_as_session',
                        lambda code, paths: record.helpers.append((code, [Path(p) for p in paths])))
    real_run = subprocess.run

    def run(argv, **kwargs):
        record.spawns.append({'preexec_fn': kwargs.get('preexec_fn'), 'env': dict(kwargs['env'])})
        kwargs['preexec_fn'] = None    # the test process never switches uid
        return real_run(argv, **kwargs)
    monkeypatch.setattr(codex_workflow.subprocess, 'run', run)
    return record


def _mode(path):
    return stat.S_IMODE(path.stat().st_mode)


def _scenario():
    return {'company': [{'files': {'results/company.json': COMPANY,
                                   'results/note.json': {'learned': ['x'], 'next': ''}}, 'final': DONE}],
            'documents': [{'files': {'results/weber.pdf.json': good('weber.pdf')}, 'final': DONE}],
            'reply': [{'files': {'results/reply.json': REPLY}, 'final': DONE}]}


# ---------- sessions run as the session uid, without secrets ----------
def test_sessions_spawn_as_session_user_without_secrets(tmp_path, monkeypatch, active):
    monkeypatch.setenv('EISLEDGER_ODOO_SECRET', '/run/secrets/odoo.json')
    monkeypatch.setenv('EISLEDGER_ODOO_DATABASE', 'tenant_db')
    monkeypatch.setenv('EISLEDGER_JEV_KEY_FILE', '/run/secrets/jev.key')
    world = World(tmp_path, _scenario(), attachments=('weber.pdf',))
    world.run()
    assert [c['story'] for c in world.calls()] == ['company', 'documents', 'reply']
    assert len(active.spawns) == 3
    for spawn in active.spawns:
        assert spawn['preexec_fn'] is isolation.become_session
        assert not {'EISLEDGER_ODOO_SECRET', 'EISLEDGER_ODOO_DATABASE',
                    'EISLEDGER_JEV_KEY_FILE'} & set(spawn['env'])
    # After every session: one helper (as the session user) kills leftovers and shares files.
    after = [paths for code, paths in active.helpers if 'SIGKILL' in code]
    assert len(after) == 3
    assert all(world.job_dir / 'results' in paths and world.job_dir / 'attachments' in paths
               for paths in after)
    assert world.progress()[0]['learned'] == ['x']    # results/note.json was read


def test_sessions_without_isolation_run_as_the_caller(tmp_path, monkeypatch):
    seen = []
    real_run = subprocess.run
    monkeypatch.setattr(codex_workflow.subprocess, 'run',
                        lambda argv, **kw: seen.append(kw.get('preexec_fn')) or real_run(argv, **kw))
    World(tmp_path, _scenario(), attachments=('weber.pdf',)).run()
    assert seen == [None, None, None]


def test_become_session_drops_every_id_after_regaining_root(monkeypatch):
    ids = Ids(monkeypatch, euid=isolation.RUNNER_UID)
    isolation.become_session()
    assert ids.calls == [('seteuid', 0), ('setgroups', []),
                         ('setresgid', 10003, 10003, 10003), ('setresuid', 10003, 10003, 10003),
                         ('umask', 0o007)]


# ---------- the runner's own drop ----------
def test_enter_runner_drops_to_runner_and_keeps_a_private_jev_copy(tmp_path, monkeypatch):
    monkeypatch.setattr(isolation, 'ROOT_UID', os.getuid())   # the test user plays root
    monkeypatch.setattr(isolation.tempfile, 'tempdir', str(tmp_path))
    odoo, key = tmp_path / 'odoo.json', tmp_path / 'jev.key'
    odoo.write_text('{}')
    odoo.chmod(0o400)
    key.write_text('k-123\n')
    key.chmod(0o600)
    environ = {'EISLEDGER_ODOO_SECRET': str(odoo), 'EISLEDGER_JEV_KEY_FILE': str(key)}
    ids = Ids(monkeypatch, euid=0)
    assert isolation.enter_runner(environ) is True and isolation.active()
    assert ids.calls == [('setgroups', [10003]), ('setresgid', 10001, 10001, 10001),
                         ('setresuid', 10001, 10001, 0), ('umask', 0o022)]
    copy = Path(environ['EISLEDGER_JEV_KEY_FILE'])
    assert copy != key and copy.read_text() == 'k-123\n'
    assert _mode(copy) == 0o600 and _mode(copy.parent) == 0o700
    assert environ['HOME'] == '/home/eisledger'
    from eisledger.pipeline.jev import load_key
    assert load_key(environ) == ('k-123', '')


@pytest.mark.parametrize('mode', [0o640, 0o604, 0o644])
def test_enter_runner_refuses_a_secret_a_session_could_read(tmp_path, monkeypatch, mode):
    monkeypatch.setattr(isolation, 'ROOT_UID', os.getuid())
    key = tmp_path / 'jev.key'
    key.write_text('k')
    key.chmod(mode)
    ids = Ids(monkeypatch, euid=0)
    with pytest.raises(RuntimeError, match='private'):
        isolation.enter_runner({'EISLEDGER_JEV_KEY_FILE': str(key)})
    assert ids.calls == [] and not isolation.active()


def test_enter_runner_outside_the_container(monkeypatch):
    ids = Ids(monkeypatch, euid=1000)
    assert isolation.enter_runner({}) is False and ids.calls == []
    with pytest.raises(RuntimeError, match='isolation is required'):
        isolation.enter_runner({'EISLEDGER_SESSION_ISOLATION': 'required'})


def test_jev_key_that_cannot_be_read_is_reported_not_raised(tmp_path, monkeypatch):
    from eisledger.pipeline import jev
    key = tmp_path / 'jev.key'
    key.write_text('k')
    key.chmod(0o600)
    monkeypatch.setattr(Path, 'read_text', lambda *a, **k: (_ for _ in ()).throw(PermissionError()))
    assert jev.load_key({'EISLEDGER_JEV_KEY_FILE': str(key)}) == (
        None, 'the Jev key file cannot be read (PermissionError)')


# ---------- the job folder layout ----------
def test_job_folder_layout_shares_only_session_folders(tmp_path, active):
    world = World(tmp_path, _scenario(), attachments=('weber.pdf',))
    world.run()
    job = world.job_dir
    shared = {path for path, uid, gid in active.chown if gid == isolation.SESSION_GID and uid == -1}
    rounds = {p for p in (job / 'sessions').iterdir()}
    assert shared == {job / 'results', job / 'attachments', job / 'work', *rounds}
    for path in (job / 'results', job / 'attachments', job / 'work', *rounds):
        assert _mode(path) == 0o3775          # setgid + sticky
    # Not shared, not group/other writable: job folder files, lists, tools, locked copies.
    for path in (job, job / 'prd.json', job / 'progress.json', job / 'run.json', job / 'lists',
                 job / '.tools', job / 'sessions', job / 'results' / '.locked'):
        assert path not in shared and not _mode(path) & 0o022, path
    for name in ('company.json', 'weber.pdf.json', 'reply.json'):
        assert _mode(job / 'results' / name) == 0o444
        assert _mode(job / 'results' / '.locked' / name) == 0o444


def test_lock_replaces_the_session_file_with_a_runner_owned_copy(tmp_path):
    job = tmp_path / 'job'
    (job / 'results').mkdir(parents=True)
    result = job / 'results' / 'company.json'
    result.write_text('{"a": 1}')
    before = result.stat().st_ino
    pipeline = runner_module.Pipeline(job, tmp_path, {}, None, None)
    run = {'locked': {}}
    assert pipeline.lock(run, ['company.json']) == ['company.json']
    assert result.stat().st_ino != before and _mode(result) == 0o444
    assert _mode(job / 'results' / '.locked') == 0o755
    result.chmod(0o644)
    result.unlink()
    result.symlink_to(tmp_path / 'elsewhere')
    assert pipeline.enforce_locks(run)[0]['file'] == 'company.json'
    assert not result.is_symlink() and json.loads(result.read_text()) == {'a': 1}


def test_sanitize_drops_links_and_special_files(tmp_path):
    secret = tmp_path / 'odoo.json'
    secret.write_text('{"password": "x"}')
    folder = tmp_path / 'results'
    folder.mkdir()
    (folder / 'ok.json').write_text('{}')
    (folder / 'sub').mkdir()
    (folder / 'company.json').symlink_to(secret)
    os.mkfifo(folder / 'reply.json')
    assert sorted(isolation.sanitize(folder)) == ['company.json', 'reply.json']
    assert sorted(p.name for p in folder.iterdir()) == ['ok.json', 'sub']


def test_private_codex_home_is_shared_with_the_session_group(tmp_path, monkeypatch, active):
    home = tmp_path / 'codex'
    home.mkdir()
    (home / 'auth.json').write_text('{}')
    monkeypatch.setenv('CODEX_HOME', str(home))
    job = tmp_path / 'job'
    job.mkdir()
    with sessions.PrivateCodexHome(job) as private:
        path = private.path
        assert _mode(path) == 0o2770 and _mode(path / 'auth.json') == 0o660
        assert (path, -1, isolation.SESSION_GID) in active.chown
    codes = [(code, paths) for code, paths in active.helpers]
    assert any('SIGKILL' in code and paths == [path] for code, paths in codes)
    assert any('rmtree' in code and paths == [path] for code, paths in codes)
    assert not path.exists()


# ---------- the container ----------
def _container(tmp_path, monkeypatch, engine='deterministic', secret=None, timeout=30):
    import docker
    captured = {}
    container = SimpleNamespace(start=lambda: None, remove=lambda **_: None,
                                wait=lambda **kw: captured.update(wait=kw) or {'StatusCode': 0})
    monkeypatch.setattr(docker, 'from_env', lambda: SimpleNamespace(
        containers=SimpleNamespace(create=lambda **kw: captured.update(kw) or container),
        close=lambda: None))
    (tmp_path / 'result.json').write_text('{"ok": true}')
    (tmp_path / 'job.json').write_text(json.dumps({'tenant': {'id': 't1', 'odoo_database': 'db1'}}))
    runtime = DockerAgentRuntime('test-image', engine, 'none', None, timeout, tmp_path, tmp_path)
    (tmp_path / 'ws').mkdir(exist_ok=True)
    runtime.run(tmp_path / 'job.json', tmp_path, tmp_path / 'ws', secret)
    return captured


def test_container_starts_as_root_with_only_setuid_setgid(tmp_path, monkeypatch):
    monkeypatch.delenv('EISLEDGER_JEV_KEY_FILE', raising=False)
    spec = _container(tmp_path, monkeypatch, secret=tmp_path / 'odoo.json')
    assert spec['user'] == '0:0' and spec['init'] is True
    assert spec['cap_drop'] == ['ALL'] and spec['cap_add'] == ['SETUID', 'SETGID']
    assert spec['security_opt'] == ['no-new-privileges:true'] and spec['read_only'] is True
    env = spec['environment']
    assert env['EISLEDGER_SESSION_ISOLATION'] == 'required'
    assert env['EISLEDGER_ODOO_SECRET'] == '/run/secrets/odoo.json'
    assert 'EISLEDGER_JEV_KEY_FILE' not in env
    binds = {v['bind']: v['mode'] for v in spec['volumes'].values()}
    assert binds == {'/workspace': 'rw', '/run/job': 'rw', '/run/secrets/odoo.json': 'ro'}
    assert not any('docker.sock' in host for host in spec['volumes'])
    assert not any('POSTGRES' in name or 'PG' in name.split('_')[0] for name in env)


def test_container_mounts_the_jev_key_only_when_configured(tmp_path, monkeypatch):
    host_key = tmp_path / 'typesafe.key'
    monkeypatch.setenv('EISLEDGER_JEV_KEY_FILE', str(host_key))
    spec = _container(tmp_path, monkeypatch)
    assert spec['volumes'][str(host_key)] == {'bind': '/run/secrets/jev.key', 'mode': 'ro'}
    assert spec['environment']['EISLEDGER_JEV_KEY_FILE'] == '/run/secrets/jev.key'
    monkeypatch.setenv('EISLEDGER_JEV_KEY_FILE', '')
    spec = _container(tmp_path, monkeypatch)
    assert '/run/secrets/jev.key' not in {v['bind'] for v in spec['volumes'].values()}
    assert 'EISLEDGER_JEV_KEY_FILE' not in spec['environment']


def test_container_wait_uses_the_pipeline_total(tmp_path, monkeypatch):
    spec = _container(tmp_path, monkeypatch, timeout=30)
    assert spec['environment']['EISLEDGER_AGENT_TIMEOUT_SECONDS'] == '30'
    assert spec['environment']['EISLEDGER_PIPELINE_TIMEOUT_SECONDS'] == '120'
    assert spec['wait'] == {'timeout': 120 + limits.CONTAINER_GRACE_SECONDS}
    monkeypatch.setenv('EISLEDGER_PIPELINE_TIMEOUT_SECONDS', '500')
    spec = _container(tmp_path, monkeypatch, timeout=30)
    assert spec['environment']['EISLEDGER_PIPELINE_TIMEOUT_SECONDS'] == '500'
    assert spec['wait'] == {'timeout': 500 + limits.CONTAINER_GRACE_SECONDS}


def test_compose_passes_jev_key_and_pipeline_limit_to_both_orchestrators():
    compose = (Path(__file__).resolve().parents[1] / 'compose.yaml').read_text()
    assert 'EISLEDGER_JEV_KEY_FILE: ${EISLEDGER_JEV_KEY_FILE:-}' in compose
    assert 'EISLEDGER_JEV_KEY_FILE: ${EISLEDGER_TEST_JEV_KEY_FILE:-}' in compose
    assert 'EISLEDGER_PIPELINE_TIMEOUT_SECONDS: ${EISLEDGER_PIPELINE_TIMEOUT_SECONDS:-}' in compose


# ---------- deadlines ----------
def test_limits_defaults_and_validation():
    assert limits.session_seconds({}) == 1800
    assert limits.pipeline_seconds({}) == 7200
    assert limits.pipeline_seconds({'EISLEDGER_AGENT_TIMEOUT_SECONDS': '100'}) == 400
    assert limits.pipeline_seconds({'EISLEDGER_PIPELINE_TIMEOUT_SECONDS': '50'}) == 50
    for bad in ('0', '-1', 'nan', 'soon'):
        with pytest.raises(ValueError):
            limits.session_seconds({'EISLEDGER_AGENT_TIMEOUT_SECONDS': bad})


def test_each_session_gets_its_own_deadline_within_the_pipeline(tmp_path, monkeypatch):
    budgets = []
    real = runner_module.run_session

    def spy(*args, started, budget, **kwargs):
        budgets.append((started, budget))
        return real(*args, started=started, budget=budget, **kwargs)
    monkeypatch.setattr(runner_module, 'run_session', spy)
    monkeypatch.setenv('EISLEDGER_AGENT_TIMEOUT_SECONDS', '100')
    begin = time.monotonic()
    World(tmp_path, _scenario(), attachments=('weber.pdf',)).run()
    assert len(budgets) == 3
    assert all(budget == 100 for _, budget in budgets)      # 400 s total, plenty left
    assert begin <= budgets[0][0] < budgets[1][0] < budgets[2][0]   # each restarts the clock


def test_session_budget_is_capped_by_what_the_pipeline_has_left(tmp_path, monkeypatch):
    budgets = []
    real = runner_module.run_session
    monkeypatch.setattr(runner_module, 'run_session', lambda *a, budget, **k: budgets.append(budget)
                        or real(*a, budget=budget, **k))
    monkeypatch.setenv('EISLEDGER_AGENT_TIMEOUT_SECONDS', '100')
    monkeypatch.setenv('EISLEDGER_PIPELINE_TIMEOUT_SECONDS', '60')
    World(tmp_path, _scenario(), attachments=('weber.pdf',)).run()
    assert all(0 < budget <= 60 for budget in budgets)


def test_pipeline_deadline_stops_the_loop(tmp_path, monkeypatch):
    monkeypatch.setenv('EISLEDGER_PIPELINE_TIMEOUT_SECONDS', '0.000001')
    with pytest.raises(TimeoutError):
        World(tmp_path, _scenario(), attachments=('weber.pdf',)).run()
