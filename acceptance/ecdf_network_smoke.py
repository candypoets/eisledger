"""Manually run inside the HTTP-test orchestrator against the nominated ORM tenant.

No agent execution or external submission. Retains synthetic export records.
Never print credentials, raw RPC errors, or bearer tokens.
"""
import base64
import hashlib
import json
import os
import sqlite3

from eisledger.config import Settings
from eisledger.odoo import OdooClient, OdooCredentials


def main():
    tenant = 'tnt_918eb7909be9c169c76e'
    assert os.environ.get('EISLEDGER_RUN_ALLOCATOR_SMOKE') == tenant
    settings = Settings.from_env()
    assert settings.simulation_mode and settings.mail_mode == 'mock'
    assert settings.odoo_provisioner == 'live'
    with sqlite3.connect(settings.database_path.as_uri() + '?mode=ro', uri=True) as db:
        assert db.execute('SELECT odoo_database,simulation_mode,status FROM tenants WHERE id=?',
                          (tenant,)).fetchone() == ('acct_' + tenant, 1, 'ready')
        assert db.execute('SELECT count(*) FROM jobs WHERE tenant_id=?', (tenant,)).fetchone()[0] == 0
    client = OdooClient(OdooCredentials.from_file(
        settings.data_root / 'secrets' / 'tenants' / tenant / 'odoo.json',
        expected_tenant_id=tenant, expected_database='acct_' + tenant))
    rpc = client.execute_kw
    assert rpc('ir.config_parameter', 'get_param', ['l10n_lu_ecdf.allocator_mode']) == 'shared'
    assert rpc('ir.config_parameter', 'get_param', ['l10n_lu_ecdf.allocator_url']) == 'http://ecdf-allocator:8080'
    companies = rpc('res.company', 'search', [[]])
    assert len(companies) == 1
    rpc('res.company', 'write', [companies, {'l10n_lu_ecdf_matricule': '20250000000'}])
    record = rpc('lu.vat.declaration', 'create', [{
        'filing_frequency': 'monthly', 'period_start': '2024-01-01', 'period_end': '2024-01-31'}])
    rpc('lu.vat.declaration', 'action_generate_xml', [[record]])
    fields = ['file_reference', 'ecdf_reference_request_key', 'filing_version_id']
    first = rpc('lu.vat.declaration', 'read', [[record]], {'fields': fields})[0]
    rpc('lu.vat.declaration', 'action_generate_xml', [[record]])
    second = rpc('lu.vat.declaration', 'read', [[record]], {'fields': fields})[0]
    assert first == second and first['file_reference'].startswith('000000X')
    assert len(first['ecdf_reference_request_key']) == 64
    rpc('lu.vat.declaration', 'action_generate_pdf', [[record]])
    version = rpc('ecdf.filing.version', 'read', [[first['filing_version_id'][0]]],
                  {'fields': ['pdf_file', 'pdf_sha256', 'xml_content', 'validation_report']})[0]
    pdf = base64.b64decode(version['pdf_file'], validate=True)
    assert pdf.startswith(b'%PDF-') and hashlib.sha256(pdf).hexdigest() == version['pdf_sha256']
    assert first['file_reference'] in version['xml_content']
    validation = json.loads(version['validation_report'])
    assert validation['integration_configuration']['test_only'] is True
    assert validation['submission_ready'] is False
    print(json.dumps({'status': 'passed', 'tenant_id': tenant, 'database': 'acct_' + tenant,
                      'record_id': record, 'reference': first['file_reference'],
                      'request_key': first['ecdf_reference_request_key'],
                      'version_id': first['filing_version_id'][0],
                      'xml_retry_identity': 'passed', 'pdf_bytes_and_hash': 'passed',
                      'pdf_sha256': version['pdf_sha256'],
                      'external_submission': 'not_invoked', 'synthetic': True}))


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print(json.dumps({'status': 'failed', 'error_type': type(exc).__name__}))
        raise SystemExit(1) from None
