"""Fresh private Odoo only. Never connect to or clone an existing database.

Run with --start to retain this goal-owned instance for matched benchmark jobs.
State, manifests and private logs are restricted to this worktree's runtime/.
"""
import argparse
import json
import os
import ipaddress
from pathlib import Path
import secrets
import subprocess
import time

import docker

ROOT = Path(__file__).resolve().parents[1]
MODULES = 'base,eisledger_company_seed,l10n_lu_ecdf,l10n_lu_ecdf_annual_accounts,eisledger_agent_access,eisledger_authority_evidence,eisledger_lu_payroll'


def start(source_root=ROOT):
    state = ROOT / 'runtime' / ('goal-native-' + secrets.token_hex(8))
    state.mkdir(mode=0o700, parents=True)
    client = docker.from_env()
    prefix = state.name
    allocated = [ipaddress.ip_network(config['Subnet']) for net in client.networks.list()
                 for config in (net.attrs.get('IPAM', {}).get('Config') or []) if config.get('Subnet')]
    subnet = next(net for net in ipaddress.ip_network('10.242.0.0/16').subnets(new_prefix=24)
                  if not any(net.overlaps(existing) for existing in allocated if existing.version == 4))
    ipam = docker.types.IPAMConfig(pool_configs=[docker.types.IPAMPool(subnet=str(subnet))])
    network = client.networks.create(prefix, internal=False, ipam=ipam,
                                    labels={'eisledger.goal.disposable': prefix})
    password = secrets.token_hex(24)
    tenant = 'tnt_' + secrets.token_hex(10)
    database = 'acct_' + tenant
    admin_password = secrets.token_hex(24)
    image = client.images.get('eisledger-odoo-validation:xmlschema-4.2.0').id
    pg = client.containers.run('postgres:15-alpine', name=prefix + '-postgres', network=network.name,
        environment={'POSTGRES_USER': 'odoo', 'POSTGRES_PASSWORD': password, 'POSTGRES_DB': 'postgres'},
        labels={'eisledger.goal.disposable': prefix}, detach=True)
    manifest = {'prefix': prefix, 'network': network.name, 'postgres': pg.name, 'image': image,
                'root': str(state), 'databases': [], 'purpose': 'fresh disposable goal tests'}
    (state / 'private.json').write_text(json.dumps({'password': password}))
    (state / 'private.json').chmod(0o600)
    (state / 'manifest.json').write_text(json.dumps(manifest, indent=2))
    deadline = time.monotonic() + 60
    while pg.exec_run(['pg_isready', '-U', 'odoo']).exit_code and time.monotonic() < deadline:
        time.sleep(1)
    shared = ['--db_host=' + pg.name, '--db_user=odoo', '--db_password=' + password,
        '--addons-path=/goal-addons,/usr/lib/python3/dist-packages/odoo/addons',
        '--without-demo=all', '--log-level=warn', '--data-dir=/var/lib/odoo']
    seed = state / 'seed.json'
    seed.write_text(json.dumps({'database': database, 'tenant_id': tenant,
        'company': {'name': 'Goal Disposable Accounting', 'email': 'goal@example.invalid'},
        'admin_username': 'goal-admin', 'admin_password': admin_password,
        'username': 'goal-agent', 'password': secrets.token_hex(24)}))
    seed.chmod(0o600)
    os.chown(seed, 101, 101)
    os.chown(state, 101, 101)
    volumes = {str(source_root / 'odoo_addons'): {'bind': '/goal-addons', 'mode': 'ro'},
               str(seed): {'bind': '/run/goal-seed.json', 'mode': 'ro'}}
    environment = {'EISLEDGER_TENANT_CONFIG': '/run/goal-seed.json'}
    manifest.update(database=database, tenant_id=tenant)

    init = client.containers.run(image, ['odoo', *shared, '-d', database, '-i', MODULES, '--stop-after-init', '--no-http'],
        name=prefix + '-init', network=network.name, volumes=volumes, environment=environment, entrypoint=[],
        labels={'eisledger.goal.disposable': prefix}, detach=True)
    manifest['init'] = init.name
    (state / 'manifest.json').write_text(json.dumps(manifest, indent=2))
    print(str(state), flush=True)
    status = init.wait(timeout=600)
    (state / 'init.log').write_bytes(init.logs())
    if status['StatusCode']:
        raise RuntimeError('Disposable initialization failed; inspect ' + str(state / 'init.log'))
    # Initial DB is newly authored empty state, never a client DB template.
    manifest['databases'] = [database]
    server = client.containers.run(image, ['odoo', *shared, '-d', database, '--db-filter=^acct_tnt_[a-f0-9]{20}$', '--no-database-list', '--workers=0', '--max-cron-threads=0'],
        name=prefix + '-odoo', network=network.name, volumes=volumes, environment=environment, entrypoint=[],
        ports={'8069/tcp': ('127.0.0.1', None)}, labels={'eisledger.goal.disposable': prefix}, detach=True)
    server.reload()
    manifest.update(odoo=server.name, port=int(server.attrs['NetworkSettings']['Ports']['8069/tcp'][0]['HostPort']))
    (state / 'manifest.json').write_text(json.dumps(manifest, indent=2))
    print(json.dumps({'state': str(state), 'port': manifest['port'], 'status': 'ready'}), flush=True)
    return state


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--start', action='store_true', required=True)
    parser.parse_args()
    start()
