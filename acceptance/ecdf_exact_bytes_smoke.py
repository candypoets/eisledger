"""Opt-in post-deployment exact-byte CLI smoke; no jobs or ledger mutations.

Reads the retained synthetic allocator-smoke version, exports only to a NEW path,
and compares the XML bytes with the stored hash and cached PDF's printed hash.
"""
import base64
import hashlib
import json
import os
from pathlib import Path
import secrets
import sqlite3
import subprocess

TENANT = 'tnt_918eb7909be9c169c76e'
VERSION = 8
ROOT = Path('/srv/eisledger-test')


def main():
    assert os.environ.get('EISLEDGER_RUN_EXACT_XML_SMOKE') == TENANT
    with sqlite3.connect(f'file:{ROOT}/control/eisledger.sqlite3?mode=ro', uri=True) as db:
        assert db.execute('SELECT odoo_database,simulation_mode,status FROM tenants WHERE id=?',
                          (TENANT,)).fetchone() == ('acct_' + TENANT, 1, 'ready')
        assert db.execute('SELECT count(*) FROM jobs WHERE tenant_id=?', (TENANT,)).fetchone()[0] == 0
    run = secrets.token_hex(12)
    evidence = Path('/srv/eisledger-test-library/accounting/runs') / ('exact-xml-' + run)
    evidence.mkdir(mode=0o700)
    relative = Path('tenants') / TENANT / 'workspace/reports' / ('exact-byte-smoke-' + run)
    destination = ROOT / relative
    destination.mkdir(mode=0o700)
    code = '''import json
from pathlib import Path
from eisledger.odoo import OdooClient,OdooCredentials
t="tnt_918eb7909be9c169c76e"
c=OdooClient(OdooCredentials.from_file(Path('/data/secrets/tenants')/t/'odoo.json',expected_tenant_id=t,expected_database='acct_'+t))
print(json.dumps(c.execute_kw('ecdf.filing.version','read',[[8]],{'fields':['xml_content','xml_sha256','pdf_file','pdf_sha256']})))'''
    result = subprocess.run(['docker', 'exec', 'eisledger-orchestrator-test-1', 'python', '-c', code],
                            capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, 'Scoped Odoo read failed; private errors suppressed'
    version = json.loads(result.stdout)[0]
    command = ['docker', 'exec',
               '-e', 'EISLEDGER_ODOO_SECRET=/data/secrets/tenants/' + TENANT + '/odoo.json',
               '-e', 'EISLEDGER_TENANT_ID=' + TENANT,
               '-e', 'EISLEDGER_ODOO_DATABASE=acct_' + TENANT,
               'eisledger-orchestrator-test-1', 'eisledger-odoo', 'export-xml', str(VERSION)]
    target = str(Path('/data') / relative / 'exact.xml')
    exported = subprocess.run(command + [target], capture_output=True, text=True, timeout=60)
    assert exported.returncode == 0, 'CLI export failed; private errors suppressed'
    metadata = json.loads(exported.stdout)
    payload = (destination / 'exact.xml').read_bytes()
    digest = hashlib.sha256(payload).hexdigest()
    assert payload == version['xml_content'].encode('utf-8')
    assert digest == version['xml_sha256'] == metadata['sha256']
    assert len(payload) == metadata['bytes']
    pdf = base64.b64decode(version['pdf_file'], validate=True)
    assert pdf.startswith(b'%PDF-') and hashlib.sha256(pdf).hexdigest() == version['pdf_sha256']
    (evidence / 'review.pdf').write_bytes(pdf)
    text = subprocess.run(['pdftotext', str(evidence / 'review.pdf'), '-'],
                          capture_output=True, text=True, check=True, timeout=30).stdout
    assert digest in ''.join(text.split())
    repeated = subprocess.run(command + [target], capture_output=True, text=True, timeout=60)
    assert repeated.returncode != 0 and (destination / 'exact.xml').read_bytes() == payload
    (destination / 'existing-link.xml').symlink_to('exact.xml')
    refused = subprocess.run(command + [str(Path('/data') / relative / 'existing-link.xml')],
                             capture_output=True, text=True, timeout=60)
    assert refused.returncode != 0 and (destination / 'exact.xml').read_bytes() == payload
    report = {'status': 'passed', 'run_id': run, 'tenant_id': TENANT, 'database': 'acct_' + TENANT,
              'version_id': VERSION, 'xml_sha256': digest, 'bytes': len(payload),
              'exact_cli_bytes_stored_hash_pdf_printed_hash': 'passed',
              'overwrite_and_symlink_refusal': 'passed', 'old_artifacts': 'unchanged',
              'paid_jobs_or_submission': 'not_invoked', 'new_export_path': str(destination / 'exact.xml')}
    (evidence / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps({'status': 'passed', 'evidence': str(evidence / 'report.json')}))


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print(json.dumps({'status': 'failed', 'error_type': type(exc).__name__}))
        raise SystemExit(1) from None
