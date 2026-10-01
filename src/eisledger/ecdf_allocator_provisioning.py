"""Orchestrator-only tenant credential provisioning, without a registration HTTP API."""
from __future__ import annotations

import argparse
import fcntl
import json
import os
from pathlib import Path
import secrets
import sqlite3
import tempfile
from contextlib import closing

from .config import Settings
from .ecdf_allocator import EcdfReferenceAllocator

MODE_PARAMETER = 'l10n_lu_ecdf.allocator_mode'
URL_PARAMETER = 'l10n_lu_ecdf.allocator_url'
TOKEN_PARAMETER = 'l10n_lu_ecdf.allocator_token'


def ensure_allocator_credential(settings: Settings, bootstrap_path: Path, tenant_id: str, database: str) -> dict:
    """Persist before registering, so interrupted provisioning retries the same token."""
    settings.validate_allocator()
    with bootstrap_path.with_suffix('.allocator.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        values = json.loads(bootstrap_path.read_text())
        if values.get('tenant_id') != tenant_id or values.get('database') != database or database != f'acct_{tenant_id}':
            raise ValueError('Allocator bootstrap identity does not match the assigned tenant database')
        if settings.ecdf_allocator_database is None:
            return values
        credential = values.get('ecdf_allocator')
        if credential is None:
            credential = {'url': settings.ecdf_allocator_url, 'token': secrets.token_urlsafe(48)}
        elif not isinstance(credential, dict) or not isinstance(credential.get('token'), str) or len(credential['token']) < 32:
            raise ValueError('Existing allocator credential is invalid; refusing automatic replacement')
        credential['url'] = settings.ecdf_allocator_url
        values['ecdf_allocator'] = credential
        original = bootstrap_path.stat()
        fd, temporary = tempfile.mkstemp(prefix='.allocator-', dir=bootstrap_path.parent)
        try:
            with os.fdopen(fd, 'w') as stream:
                os.fchmod(stream.fileno(), 0o400)
                os.fchown(stream.fileno(), original.st_uid, original.st_gid)
                json.dump(values, stream, indent=2)
                stream.write('\n')
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, bootstrap_path)
        finally:
            Path(temporary).unlink(missing_ok=True)
        EcdfReferenceAllocator(settings.ecdf_allocator_database).register_tenant(tenant_id, credential['token'])
        return values


def configure_existing_tenant(settings: Settings, tenant: dict) -> None:
    # Import locally: OdooProvisioner also invokes ensure_allocator_credential.
    from .odoo import OdooClient, OdooCredentials, OdooProvisioner

    if settings.odoo_provisioner != 'live':
        raise ValueError('Existing Odoo configuration requires explicitly enabled live provisioning')
    settings.validate_allocator()
    if settings.ecdf_allocator_database is None:
        raise ValueError('Shared allocator configuration is required')
    provisioner = OdooProvisioner(settings)
    tenant_id = tenant['id']
    database = provisioner.database_name(tenant_id)
    if tenant.get('odoo_database') != database:
        raise ValueError('Registered tenant database binding is inconsistent')
    client = OdooClient(OdooCredentials.from_file(
        provisioner.secret_path(tenant_id), expected_tenant_id=tenant_id, expected_database=database))
    # Confirm the database's bootstrap identity before installing any credential.
    for key, expected in (('eisledger.tenant_id', tenant_id), ('eisledger.database', database)):
        if client.execute_kw('ir.config_parameter', 'get_param', [key]) != expected:
            raise ValueError('Odoo bootstrap identity does not match the registered tenant')
    values = ensure_allocator_credential(settings, provisioner.bootstrap_secret_path(tenant_id), tenant_id, database)
    credential = values['ecdf_allocator']
    # Select shared mode first so interrupted setup cannot retain a local fallback.
    client.execute_kw('ir.config_parameter', 'set_param', [MODE_PARAMETER, 'shared'])
    # Configure URL last; a partially completed installation is retryable.
    client.execute_kw('ir.config_parameter', 'set_param', [TOKEN_PARAMETER, credential['token']])
    client.execute_kw('ir.config_parameter', 'set_param', [URL_PARAMETER, credential['url']])


def main():
    parser = argparse.ArgumentParser(description='Provision shared allocator access into registered Odoo databases')
    scope = parser.add_mutually_exclusive_group(required=True)
    scope.add_argument('--tenant')
    scope.add_argument('--all', action='store_true')
    parser.add_argument('--apply', action='store_true', help='Apply configuration; default only lists scoped tenant IDs')
    args = parser.parse_args()
    settings = Settings.from_env()
    with closing(sqlite3.connect(settings.database_path.as_uri() + '?mode=ro', uri=True)) as db:
        db.row_factory = sqlite3.Row
        rows = db.execute('SELECT id,odoo_database FROM tenants WHERE id=?', (args.tenant,)).fetchall() if args.tenant else db.execute('SELECT id,odoo_database FROM tenants ORDER BY id').fetchall()
    if args.tenant and not rows:
        parser.error('Tenant is not registered in this environment')
    failures = 0
    for row in rows:
        tenant = dict(row)
        try:
            if args.apply:
                configure_existing_tenant(settings, tenant)
            print(json.dumps({'tenant_id': tenant['id'], 'status': 'configured' if args.apply else 'planned'}))
        except Exception as exc:
            failures += 1
            # Never print RPC error messages: they may echo submitted credentials.
            print(json.dumps({'tenant_id': tenant['id'], 'status': 'failed', 'error_type': type(exc).__name__}))
    if failures:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
