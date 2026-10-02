"""Native coverage/readback/artifact regression in a fresh goal-owned tenant.

Only orchestration/verification: native Odoo owns boundaries and calculations.
No client database, worker credential expansion, model run or external filing.
"""
import argparse
import hashlib
import json
from pathlib import Path

from eisledger.accounting_workbench import bound_sources, deliver_settlement, validate_operations
from eisledger.odoo import OdooClient, OdooCredentials, OdooProvisioningError
from eisledger.workbench_artifacts import artifact_check, save_private


ROOT = Path(__file__).resolve().parents[1]
MODEL = 'eisledger.accounting.workbench'


def run(state, frequency):
    state = state.resolve()
    if not state.is_relative_to(ROOT / 'runtime'):
        raise ValueError('Requires state inside goal runtime')
    meta = json.loads((state / 'manifest.json').read_text())
    if meta['purpose'] != 'fresh disposable goal tests' or meta['root'] != str(state):
        raise ValueError('Disposable ownership proof missing')
    seed = json.loads((state / 'seed.json').read_text())
    client = OdooClient(OdooCredentials(seed['tenant_id'], 'http://127.0.0.1:' + str(meta['port']),
        seed['database'], seed['username'], seed['password']), timeout=120)
    def rpc(model, method, args, kwargs=None):
        return client.execute_kw(model, method, args, kwargs or {})
    def count(model):
        return rpc(model, 'search_count', [[]])
    def read(model, ids, fields):
        return rpc(model, 'read', [ids, fields])
    def step(identity, model, method, args, kwargs=None):
        return {'id': identity, 'model': model, 'method': method, 'args': args, 'kwargs': kwargs or {}}
    def check(model, ids, fields, expected):
        return {'model': model, 'ids': ids, 'fields': fields, 'expected': expected}
    def apply(key, sources, steps, verify, *, lose_response=False):
        operation = {'key': key, 'sources': sources, 'steps': steps, 'verify': verify}
        bound_sources(validate_operations([operation]), state)
        original = client._call
        def lost(service, method, args):
            result = original(service, method, args)
            if service == 'object' and args[3:5] == [MODEL, 'apply']:
                raise OdooProvisioningError('Simulated coverage response lost after native commit')
            return result
        if lose_response:
            client._call = lost
        try:
            receipt = rpc(MODEL, 'apply', [[operation]])['receipts'][0]
            assert not lose_response, 'Expected lost response after initial coverage creation'
        except OdooProvisioningError:
            if not lose_response:
                raise
            client._call = original
            # Recover exact native receipt and current readbacks, never replay.
            receipt = rpc(MODEL, 'status', [], {'keys': [key]})['operations'][0]['receipt']
        finally:
            client._call = original
        assert receipt['state'] == 'verified', receipt
        save_private(state, 'internal/' + key.replace(':', '-') + '.json', receipt)
        return operation, receipt
    if count('account.move') or count('lu.vat.declaration') or count('lu.annual.accounts') or count('ecdf.filing.version'):
        raise ValueError('Coverage regression requires unused fresh disposable ledger/report state')
    company = rpc('res.company', 'search_read', [[]], {'fields': ['name']})[0]['id']
    source = state / 'coverage-source.txt'
    source.write_text('DISPOSABLE TEST ONLY. Company Goal Disposable Accounting, VAT LU12345678, RCS B123456, '
        'national matricule 20250000001, fiscal boundaries 1 January to 31 December. '
        f'VAT filing frequency {frequency}, invoice accounting. '
        'Requested periodic VAT, annual VAT and financial-year coverage: 2025-01-01 to 2025-12-31. '
        'Trading completeness, staff and size confirmations are not supplied. No external act is authorized.\n')
    sources = [{'reference': str(source.relative_to(state)), 'sha256': hashlib.sha256(source.read_bytes()).hexdigest()}]
    config = {'fiscalyear_last_day': 31, 'fiscalyear_last_month': '12',
        'l10n_lu_vat_filing_regime': frequency, 'l10n_lu_ecdf_matricule': '20250000001',
        'company_registry': 'B123456', 'vat': 'LU12345678'}
    apply('coverage:company', sources,
        [step('configure', 'res.company', 'write', [[company], config], {'context': {'no_vat_validation': True}})],
        [check('res.company', [company], list(config), config)])
    rpc('ir.config_parameter', 'set_param', ['l10n_lu_ecdf.allocator_mode', 'local_test'])
    assert rpc('ir.config_parameter', 'get_param', ['l10n_lu_ecdf.allocator_mode']) == 'local_test'
    before = rpc(MODEL, 'settle', [])
    assert before['reports'] == [] and count('ecdf.filing.version') == 0
    selected = {}
    for kind, native_model, fields in [
        ('vat', 'lu.vat.declaration', ['company_id', 'period_start', 'period_end', 'filing_frequency', 'accounting_regime']),
        ('year_end', 'lu.annual.accounts', ['company_id', 'period_start', 'period_end']),
        ('annual_vat', 'lu.annual.vat.declaration', ['company_id', 'year', 'filing_regime', 'source_mode']),
    ]:
        coverage = {'kind': kind, 'period_start': '2025-01-01', 'period_end': '2025-12-31'}
        operation, receipt = apply('coverage:' + kind, sources,
            [step('ensure', MODEL, 'ensure_report_coverage', [coverage, sources])],
            [check(native_model, {'$ref': 'ensure', 'path': ['record_ids']}, fields,
                   {'company_id': {'$ref': 'ensure', 'path': ['company_id']}}),
             check('eisledger.accounting.draft', {'$ref': 'ensure', 'path': ['checkpoint_ids']},
                   ['company_id', 'report_model', 'report_id', 'coverage_binding_json'],
                   {'company_id': company, 'report_model': native_model})], lose_response=True)
        output = receipt['results']['ensure']
        assert output['computed'] is False and output['readiness'] == 'not_assessed'
        assert count('ecdf.filing.version') == 0
        native_rows = read(native_model, output['record_ids'], fields)
        assert len(native_rows) == len(output['scopes'])
        for row, scope in zip(native_rows, output['scopes'], strict=True):
            assert all(row[field] == value for field, value in scope.items())
        bindings = read('eisledger.accounting.draft', output['checkpoint_ids'], ['coverage_binding_json'])
        assert all(json.loads(row['coverage_binding_json'])['requests'][0]['sources'] == sources for row in bindings)
        recovered = rpc(MODEL, 'apply', [[operation]])['receipts'][0]
        assert recovered['reused'] and recovered['results']['ensure'] == output
        assert read('eisledger.accounting.draft', output['checkpoint_ids'], ['coverage_binding_json']) == bindings
        selected[kind] = output
    assert len(selected['vat']['record_ids']) == (4 if frequency == 'quarterly' else 12)
    assert len(selected['year_end']['record_ids']) == len(selected['annual_vat']['record_ids']) == 1
    first = rpc(MODEL, 'settle', [])
    delivered = deliver_settlement(client, first, state)
    save_private(state, 'internal/coverage-settlement.json', delivered)
    periodic = [row for row in delivered['reports'] if row['kind'] == 'vat']
    assert {row['record_id'] for row in periodic} == set(selected['vat']['record_ids'])
    assert all(row['version_id'] and len(row['delivered_artifacts']) == 4 for row in periodic)
    assert all(row['filing_ready'] is False for row in delivered['reports'])
    annual = next(row for row in delivered['reports'] if row['kind'] == 'year_end')
    assert annual['blockers']  # Missing staff/size confirmations were not invented.
    # Blocked annual preparation is retained, not counted as a generated artifact.
    checked = artifact_check({'reports': periodic, 'external_authority': False}, state, 'internal/coverage-inspection')
    assert checked['mechanical_checks_passed'], checked
    versions = count('ecdf.filing.version')
    second = rpc(MODEL, 'settle', [])
    assert all(not row['recomputed'] for row in second['reports'])
    assert [(row['model'], row['record_id'], row.get('version_id')) for row in second['reports']] == [
        (row['model'], row['record_id'], row.get('version_id')) for row in first['reports']]
    assert count('ecdf.filing.version') == versions and count('account.move') == 0
    repeated = deliver_settlement(client, second, state)
    assert all(artifact.get('reused') for row in repeated['reports'] for artifact in row.get('delivered_artifacts', []))
    bindings_after = {kind: read('eisledger.accounting.draft', output['checkpoint_ids'], ['coverage_binding_json'])
                      for kind, output in selected.items()}
    assert all(json.loads(row['coverage_binding_json'])['requests'][0]['sources'] == sources
               for rows in bindings_after.values() for row in rows)
    taxes = rpc('account.tax', 'search_read', [[('type_tax_use', '=', 'purchase')]], {'fields': ['name'], 'limit': 1})
    assert taxes
    selected_tax = taxes[0]['id']
    candidates = rpc(MODEL, 'inspect', [{'candidate_context': {'direction': 'purchase', 'tax_ids': [selected_tax],
        'mapping_selection': {'scope': 'selected_taxes'}}, 'limit': 10}])['candidate_context']
    mappings = candidates['fiscal_mappings']
    assert mappings['coverage']['scope'] == 'selected_taxes' and mappings['coverage']['state'] == 'observed'
    expected = rpc('account.fiscal.position.tax', 'search_read', [[('position_id.company_id', '=', company),
        '|', ('tax_src_id', 'in', [selected_tax]), ('tax_dest_id', 'in', [selected_tax])]], {'fields': ['id'], 'order': 'id'})
    assert [row['id'] for row in mappings['records']] == [row['id'] for row in expected]
    fallback = rpc(MODEL, 'inspect', [candidates['taxes']['fallback_query']])
    assert [row['id'] for row in fallback['records']] == [selected_tax]
    save_private(state, 'internal/coverage-native-candidates.json', candidates)
    report = {'status': 'passed', 'frequency': frequency, 'explicit_periodic_drafts': len(periodic),
        'explicit_year_end_drafts': 1, 'explicit_annual_vat_drafts': 1,
        'posted_records': 0, 'native_version_count': versions,
        'artifact_count': sum(len(row.get('delivered_artifacts', [])) for row in delivered['reports']),
        'fixed_point': True, 'source_bindings_survive_settlement': True,
        'native_receipt_readback_recovery': True, 'trading_completeness': 'unassessed',
        'native_mapping_selector_and_fallback': True,
        'operator_visual_review': 'not_performed', 'external_authority': False,
        'model_speedup_claim': None}
    save_private(state, 'internal/native-coverage-regression.json', report)
    print(json.dumps(report))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('state', type=Path)
    parser.add_argument('--frequency', choices=['quarterly', 'monthly'], required=True)
    args = parser.parse_args()
    run(args.state, args.frequency)
