import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from eisledger.runtime import DockerAgentRuntime


def setup(tmp_path, monkeypatch, *, status='running', wrong_mount=False, count=1):
    job = tmp_path / 'job'
    workspace = tmp_path / 'workspace'
    job.mkdir(); workspace.mkdir()
    path = job / 'job.json'
    path.write_text('{}')
    (job / 'result.json').write_text(json.dumps({'status': 'work_complete'}))
    worker = Mock()
    worker.status = status
    worker.attrs = {'State': {'ExitCode': 0}, 'Mounts': [
        {'Source': str(tmp_path if wrong_mount else job), 'Destination': '/run/job'},
        {'Source': str(workspace), 'Destination': '/workspace'}]}
    worker.wait.return_value = {'StatusCode': 0}
    client = Mock()
    client.containers.list.return_value = [worker] * count
    import docker
    monkeypatch.setattr(docker, 'from_env', lambda: client)
    runtime = DockerAgentRuntime('image', 'deterministic', 'none', None, 60, tmp_path, tmp_path)
    return runtime, path, workspace, worker, client


@pytest.mark.parametrize('status', ['running', 'exited'])
def test_restart_adopts_existing_worker_without_another_accounting_process(tmp_path, monkeypatch, status):
    runtime, path, workspace, worker, client = setup(tmp_path, monkeypatch, status=status)
    assert runtime.run(path, path.parent, workspace)['status'] == 'work_complete'
    client.containers.create.assert_not_called()
    worker.start.assert_not_called()
    worker.wait.assert_called_once()
    assert client.containers.list.call_args.kwargs['filters']['label'] == [
        'com.eisledger.role=agent-job', 'com.eisledger.job=job']


def test_recovery_rejects_mismatched_job_mounts_without_stopping_another_worker(tmp_path, monkeypatch):
    runtime, path, workspace, worker, client = setup(tmp_path, monkeypatch, wrong_mount=True)
    with pytest.raises(RuntimeError, match='mounts do not match'):
        runtime.run(path, path.parent, workspace)
    client.containers.create.assert_not_called()
    worker.kill.assert_not_called(); worker.remove.assert_not_called()


def test_duplicate_existing_workers_do_not_start_a_third_accountant(tmp_path, monkeypatch):
    runtime, path, workspace, worker, client = setup(tmp_path, monkeypatch, count=2)
    with pytest.raises(RuntimeError, match='Multiple existing workers'):
        runtime.run(path, path.parent, workspace)
    client.containers.create.assert_not_called()
    worker.kill.assert_not_called()


def test_existing_worker_probe_is_read_only_and_closes_client(tmp_path, monkeypatch):
    runtime, path, workspace, worker, client = setup(tmp_path, monkeypatch)
    assert runtime.has_existing_worker(path, path.parent, workspace)
    client.close.assert_called_once()
    worker.wait.assert_not_called()
    worker.kill.assert_not_called()
    client.containers.create.assert_not_called()
