"""Freeze official ECB bytes or preload them into an explicitly owned test tenant.

No exchange arithmetic; the native OCA provider imports and verifies the rates.
"""
from __future__ import annotations
import argparse
import base64
from datetime import datetime, timezone
import gzip
import fcntl
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
spec = importlib.util.spec_from_file_location('fx_evidence', ROOT / 'odoo_addons/eisledger_currency_rates/evidence.py')
evidence = importlib.util.module_from_spec(spec)
spec.loader.exec_module(evidence)


def freeze(destination, currencies, start, end):
    if (destination / 'manifest.json').exists():
        raise ValueError('Choose a new frozen directory; manifest already exists')
    requested = [{'currency': c, 'date_from': start, 'date_to': end} for c in sorted(set(currencies))]
    requirements = evidence.requirements(requested)
    with urlopen(evidence.ECB_URL, timeout=40) as response:
        if response.geturl() != evidence.ECB_URL:
            raise ValueError('Unexpected authority redirect')
        raw = response.read(evidence.MAX_BYTES + 1)
    digest, data = evidence.parse_download(raw)
    missing = [(c, day, pub) for c, day, pub in requirements if c != 'EUR' and c not in data.get(pub, {})]
    if missing:
        raise ValueError(f'Source coverage absent: {missing[:10]}')
    destination.mkdir(parents=True, exist_ok=True)
    archive = destination / (digest + '.xml.gz')
    compressed = gzip.compress(raw, mtime=0)
    if archive.exists() and archive.read_bytes() != compressed:
        raise ValueError('Frozen source conflict')
    archive.write_bytes(compressed)
    manifest = {'version': 1, 'source_url': evidence.ECB_URL, 'sha256': digest,
                'archive': archive.name, 'fetched_at': datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S'),
                'requested': requested, 'earliest_required_publication': min(r[2] for r in requirements),
                'bytes': len(raw)}
    path = destination / 'manifest.json'
    if path.exists():
        raise ValueError('Choose a new frozen directory; manifest already exists')
    path.write_text(json.dumps(manifest, indent=2) + '\n')
    return manifest


def load_frozen(path):
    manifest = json.loads(path.read_text())
    if manifest['source_url'] != evidence.ECB_URL or Path(manifest['archive']).name != manifest['archive']:
        raise ValueError('Frozen source manifest invalid')
    with gzip.open(path.parent / manifest['archive'], 'rb') as stream:
        raw = stream.read(evidence.MAX_BYTES + 1)
    evidence.parse_download(raw, manifest['sha256'])
    return manifest, {'source_url': manifest['source_url'], 'sha256': manifest['sha256'],
                      'fetched_at': manifest['fetched_at'], 'data': base64.b64encode(raw).decode()}


def preload(tenant_path, frozen_path):
    with (tenant_path.parent / 'run.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return _preload(tenant_path, frozen_path)


def _preload(tenant_path, frozen_path):
    from eisledger.odoo import OdooClient, OdooCredentials
    tenant = json.loads(tenant_path.read_text())
    environment = json.loads(Path(tenant['environment']).read_text())
    owned = environment['tenants'][tenant['tenant']]
    if (tenant.get('createdBy') != 'eisledger-event-test-controller-v1'
            or environment['owner'] != tenant['createdBy'] or tenant['phase'] != 'ready'
            or owned['state'] != 'acquired' or owned.get('run') != tenant['run']
            or owned['database'] != tenant['database'] or owned['secret'] != tenant['secret']):
        raise ValueError('Explicit acquired test tenant required')
    credentials = OdooCredentials.from_file(Path(tenant['secret']), expected_tenant_id=tenant['tenant'], expected_database=tenant['database'])
    if credentials.url != environment['url']:
        raise ValueError('Test tenant URL mismatch')
    manifest, frozen = load_frozen(frozen_path)
    client = OdooClient(credentials, timeout=600)
    requested = manifest['requested']
    key = 'preload:' + hashlib.sha256(json.dumps([manifest['sha256'], requested], sort_keys=True).encode()).hexdigest()
    result = client.execute_kw('eisledger.currency.rates', 'acquire', [tenant['companyId'], requested, key, frozen])
    verified = client.execute_kw('eisledger.currency.rates', 'inspect_coverage', [tenant['companyId'], requested])
    if result['status'] != 'covered' or verified['status'] != 'covered':
        raise RuntimeError('Native historical coverage failed: ' + json.dumps(result))
    output = tenant_path.parent / ('fx-preload-' + manifest['sha256'] + '.json')
    report = {'manifest': str(frozen_path.resolve()), 'source_sha256': manifest['sha256'], 'requested': requested,
              'native_result': result, 'verified': verified}
    output.write_text(json.dumps(report, indent=2) + '\n')
    return {'report': str(output), 'status': verified['status'], 'acquisition_id': result.get('acquisition_id'), 'days': len(verified['evidence'])}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    download = commands.add_parser('freeze')
    download.add_argument('--out', type=Path, required=True)
    download.add_argument('--currencies', nargs='+', default=['USD', 'GBP', 'CHF'])
    download.add_argument('--from', dest='start', default='2025-01-01')
    download.add_argument('--to', dest='end', default='2026-03-31')
    load = commands.add_parser('preload')
    load.add_argument('--tenant', type=Path, required=True)
    load.add_argument('--frozen', type=Path, required=True)
    args = parser.parse_args()
    result = freeze(args.out, args.currencies, args.start, args.end) if args.command == 'freeze' else preload(args.tenant, args.frozen)
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
