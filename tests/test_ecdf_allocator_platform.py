import json
from pathlib import Path
from dataclasses import replace
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from eisledger.config import Settings
from eisledger.ecdf_allocator import EcdfReferenceAllocator
from eisledger.ecdf_allocator_provisioning import ensure_allocator_credential, configure_existing_tenant
from eisledger.ecdf_allocator_server import create_app

TENANT = 'tnt_0123456789abcdefabcd'
OTHER = 'tnt_fedcba9876543210abcd'


def configuration(tmp_path, monkeypatch):
    monkeypatch.setenv('EISLEDGER_DATA_ROOT', str(tmp_path / 'tenant-state'))
    monkeypatch.setenv('EISLEDGER_HOST_DATA_ROOT', str(tmp_path / 'tenant-state'))
    monkeypatch.setenv('EISLEDGER_ECDF_ALLOCATOR_DATABASE', str(tmp_path / 'shared' / 'ecdf.sqlite3'))
    monkeypatch.setenv('EISLEDGER_ECDF_ALLOCATOR_URL', 'http://ecdf-allocator:8080')
    monkeypatch.setenv('EISLEDGER_MAIL_MODE', 'mock')
    monkeypatch.setenv('EISLEDGER_MAIL_AUTHENTICATION_MODE', 'synthetic')
    return Settings.from_env()


def bootstrap(path, tenant=TENANT):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({'tenant_id': tenant, 'database': f'acct_{tenant}', 'admin_password': 'existing-unchanged'}))
    return path


def test_shared_store_across_environment_provisioners(tmp_path, monkeypatch):
    settings = configuration(tmp_path, monkeypatch)
    test_settings = replace(settings, data_root=tmp_path / 'test-state')
    first_path = bootstrap(settings.data_root / 'bootstrap.json')
    second_path = bootstrap(test_settings.data_root / 'bootstrap.json', OTHER)
    first = ensure_allocator_credential(settings, first_path, TENANT, f'acct_{TENANT}')
    second = ensure_allocator_credential(test_settings, second_path, OTHER, f'acct_{OTHER}')
    assert first['ecdf_allocator']['token'] != second['ecdf_allocator']['token']
    assert ensure_allocator_credential(settings, first_path, TENANT, f'acct_{TENANT}') == first
    assert first['admin_password'] == 'existing-unchanged'
    assert first_path.stat().st_mode & 0o777 == 0o400
    client = TestClient(create_app(settings.ecdf_allocator_database))
    body = {'prefix': 'ABC123', 'request_key': 'a' * 64}
    def reserve(credential):
        return client.post('/internal/ecdf/references', json=body, headers={'Authorization': 'Bearer ' + credential['ecdf_allocator']['token']})
    a, b = reserve(first), reserve(second)
    assert a.status_code == b.status_code == 200
    assert a.json()['reference'] != b.json()['reference']
    assert reserve(first).json() == a.json()
    assert client.get('/health').status_code == 200
    assert client.get('/v1/clients').status_code == 404
    assert client.post('/internal/ecdf/references', json=body).status_code == 401


def test_registration_failure_retains_retry_token(tmp_path, monkeypatch):
    settings = configuration(tmp_path, monkeypatch)
    path = bootstrap(tmp_path / 'bootstrap.json')
    register = EcdfReferenceAllocator.register_tenant
    monkeypatch.setattr(EcdfReferenceAllocator, 'register_tenant', MagicMock(side_effect=RuntimeError('interrupted')))
    with pytest.raises(RuntimeError):
        ensure_allocator_credential(settings, path, TENANT, f'acct_{TENANT}')
    token = json.loads(path.read_text())['ecdf_allocator']['token']
    monkeypatch.setattr(EcdfReferenceAllocator, 'register_tenant', register)
    assert ensure_allocator_credential(settings, path, TENANT, f'acct_{TENANT}')['ecdf_allocator']['token'] == token
    assert EcdfReferenceAllocator(settings.ecdf_allocator_database).authenticate(token) == TENANT


def test_no_implicit_store_and_no_cross_tenant_bootstrap(tmp_path, monkeypatch):
    settings = configuration(tmp_path, monkeypatch)
    with pytest.raises(ValueError, match='together'):
        replace(settings, ecdf_allocator_database=None).validate_allocator()
    with pytest.raises(ValueError, match='base URL'):
        replace(settings, ecdf_allocator_url='http://ecdf-allocator:8080/internal/ecdf/references').validate_allocator()
    path = bootstrap(tmp_path / 'bootstrap.json', OTHER)
    with pytest.raises(ValueError, match='identity'):
        ensure_allocator_credential(settings, path, TENANT, f'acct_{TENANT}')
    assert not settings.ecdf_allocator_database.exists()
    monkeypatch.delenv('EISLEDGER_ECDF_ALLOCATOR_DATABASE')
    with pytest.raises(RuntimeError, match='shared allocator store'):
        create_app()


def test_existing_tenant_configuration_is_scoped_and_retryable(tmp_path, monkeypatch):
    import eisledger.odoo as odoo
    settings = replace(configuration(tmp_path, monkeypatch), odoo_provisioner='live')
    provisioner = odoo.OdooProvisioner(settings)
    path = bootstrap(provisioner.bootstrap_secret_path(TENANT))
    provisioner.secret_path(TENANT).write_text(json.dumps({
        'tenant_id': TENANT, 'database': f'acct_{TENANT}', 'username': 'agent',
        'password': 'synthetic', 'url': 'http://unused.invalid'}))
    client = MagicMock()
    def execute(model, method, args):
        if method == 'get_param':
            return {'eisledger.tenant_id': TENANT, 'eisledger.database': f'acct_{TENANT}'}[args[0]]
    client.execute_kw.side_effect = execute
    monkeypatch.setattr(odoo, 'OdooClient', lambda credentials: client)
    tenant = {'id': TENANT, 'odoo_database': f'acct_{TENANT}'}
    configure_existing_tenant(settings, tenant)
    token = json.loads(path.read_text())['ecdf_allocator']['token']
    writes = [call.args[2] for call in client.execute_kw.call_args_list if call.args[1] == 'set_param']
    assert writes == [['l10n_lu_ecdf.allocator_mode', 'shared'], ['l10n_lu_ecdf.allocator_token', token], ['l10n_lu_ecdf.allocator_url', 'http://ecdf-allocator:8080']]
    configure_existing_tenant(settings, tenant)
    assert json.loads(path.read_text())['ecdf_allocator']['token'] == token
    client.execute_kw.side_effect = lambda *args: OTHER
    with pytest.raises(ValueError, match='identity'):
        configure_existing_tenant(settings, tenant)


def test_bootstrap_shell_uses_settled_parameters(tmp_path, monkeypatch):
    from types import SimpleNamespace
    root = Path(__file__).resolve().parents[1]
    script = (root / 'docker/odoo-bootstrap/entrypoint.sh').read_text()
    command = next(line for line in script.splitlines() if line.startswith('odoo_shell "import json'))[len('odoo_shell "'):-1]
    path = bootstrap(tmp_path / 'bootstrap.json')
    settings = configuration(tmp_path, monkeypatch)
    values = ensure_allocator_credential(settings, path, TENANT, f'acct_{TENANT}')
    monkeypatch.setenv('EISLEDGER_TENANT_CONFIG', str(path))
    parameters = MagicMock()
    parameters.sudo.return_value = parameters
    class Env:
        cr = SimpleNamespace(dbname=f'acct_{TENANT}', commit=lambda: None)
        def __getitem__(self, name):
            assert name == 'ir.config_parameter'
            return parameters
    exec(command, {'env': Env()})
    assert [c.args for c in parameters.set_param.call_args_list] == [
        ('l10n_lu_ecdf.allocator_mode', 'shared'),
        ('l10n_lu_ecdf.allocator_token', values['ecdf_allocator']['token']),
        ('l10n_lu_ecdf.allocator_url', 'http://ecdf-allocator:8080')]


def test_live_provisioner_registers_before_bootstrap_and_reuses_token(tmp_path, monkeypatch):
    import docker
    import eisledger.odoo as odoo
    settings = replace(configuration(tmp_path, monkeypatch), odoo_provisioner='live')
    client = MagicMock()
    monkeypatch.setattr(docker, 'from_env', lambda: client)
    monkeypatch.setattr(odoo.os, 'chown', lambda *args: None)
    workspace = tmp_path / 'workspace'
    (workspace / 'odoo').mkdir(parents=True)
    provisioner = odoo.OdooProvisioner(settings)
    tokens = []
    def run(**kwargs):
        config = json.loads(provisioner.bootstrap_secret_path(TENANT).read_text())
        token = config['ecdf_allocator']['token']
        assert EcdfReferenceAllocator(settings.ecdf_allocator_database).authenticate(token) == TENANT
        tokens.append(token)
        assert kwargs['environment'] == {'EISLEDGER_TENANT_CONFIG': '/run/secrets/tenant.json'}
        assert not any('/allocator' == mount['bind'] for mount in kwargs['volumes'].values())
        return b'initialized'
    client.containers.run.side_effect = run
    tenant = {'id': TENANT, 'email': 'synthetic@example.invalid', 'legal_name': 'Synthetic'}
    assert provisioner.provision(tenant, workspace) == f'acct_{TENANT}'
    assert provisioner.provision(tenant, workspace) == f'acct_{TENANT}'
    assert tokens[0] == tokens[1]
    assert [c.kwargs['command'][0] for c in client.containers.run.call_args_list] == ['create', 'ensure']
    assert 'ecdf_allocator' not in json.loads(provisioner.secret_path(TENANT).read_text())
