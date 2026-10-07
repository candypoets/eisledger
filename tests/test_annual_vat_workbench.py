"""Native annual adapter orchestration, without a database or accounting arithmetic."""
import ast
from contextlib import nullcontext
from datetime import date
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from eisledger.accounting_workbench import deliver_settlement
from eisledger.workbench_artifacts import result_scaffold


ROOT = Path(__file__).resolve().parents[1]
ANNUAL = 'lu.annual.vat.declaration'


class UserError(Exception):
    pass


def transport(value):
    if isinstance(value, Rows):
        return value.ids
    if isinstance(value, date):
        return str(value)
    return value


class Row(SimpleNamespace):
    def read(self, fields, load=False):
        return [{'id': self.id, **{field: transport(getattr(self, field)) for field in fields}}]

    def write(self, values):
        self.__dict__.update(values)


class Rows(list):
    @property
    def ids(self):
        return [row.id for row in self]

    def filtered(self, predicate):
        return Rows(row for row in self if predicate(row))

    def mapped(self, field):
        values = [getattr(row, field) for row in self]
        if field == 'filing_version_id' or any(isinstance(value, (Row, Rows)) for value in values):
            return Rows(item for value in values for item in (value if isinstance(value, Rows) else [value]) if item)
        return values

    def read(self, fields, load=False):
        return [row.read(fields, load=load)[0] for row in self]

    def __getattr__(self, field):
        if len(self) != 1:
            raise AssertionError('singleton required: ' + field)
        return getattr(self[0], field)


class Model:
    def __init__(self, rows=(), factory=None):
        self.rows = Rows(rows)
        self.factory = factory
        self._fields = {}
        self.created = []

    def search(self, domain, **kwargs):
        def matches(row):
            for field, op, value in domain:
                actual = transport(getattr(row, field))
                actual, value = (str(actual), str(value)) if op in {'>=', '<='} else (actual, value)
                if not {'=': lambda: actual == value, '>=': lambda: actual >= value,
                        '<=': lambda: actual <= value, 'in': lambda: actual in value}[op]():
                    return False
            return True
        rows = self.rows.filtered(matches)
        return Rows(rows[:kwargs.get('limit')]) if kwargs.get('limit') else rows

    def search_read(self, domain, fields, **kwargs):
        return self.search(domain, **kwargs).read(fields)

    def search_count(self, domain):
        return len(self.search(domain))

    def create(self, values):
        self.created.append(dict(values))
        row = self.factory(values) if self.factory else Row(id=len(self.rows) + 1, result_json='{}', fingerprint=False, **values)
        self.rows.append(row)
        return Rows([row])


class AnnualRow(Row):
    def action_compute(self):
        self.compute_calls += 1
        self.version_id = False
        self.ledger_snapshot_json = '{"native":"supported computation"}'
        self.field_values_json = '{"native":"literal output"}'
        self.exceptions_json = '[]'
        self.preparation_state = 'computed'
        return True

    def action_prepare(self):
        self.prepare_calls += 1
        self.ledger_snapshot_json = '{"native":"supported computation"}'
        self.field_values_json = '{"native":"literal output"}'
        if self.blocked:
            self.exceptions_json = json.dumps([{'kind': 'unmapped_account', 'line_id': 21, 'account_id': 8}])
            self.preparation_state = 'needs_review'
            return False
        self.exceptions_json = '[]'
        self.preparation_state = 'prepared'
        self.version_id = Row(id=81, validation_report='{"authority_acceptance":false}',
                              source_model=ANNUAL, source_id=self.id,
                              snapshot_sha256='s' * 64, xml_sha256='x' * 64, pdf_sha256=False)
        return self.version_id.id

    def action_generate_pdf(self):
        if self.pdf_failure:
            raise UserError('native PDF service unavailable')
        self.version_id.pdf_sha256 = 'p' * 64


class Env(dict):
    pass


@pytest.fixture
def native():
    # Compile the actual model methods, without importing the Odoo runtime.
    tree = ast.parse((ROOT / 'odoo_addons/l10n_lu_ecdf_base/models/accounting_workbench.py').read_text())
    names = {'AUTHORITATIVE', 'REPORTS', 'REPORT_INPUTS', 'ANNUAL_VAT_INPUTS'}
    nodes = [n for n in tree.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id in names for t in n.targets)]
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'AccountingWorkbench')
    methods = [n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name in {
        '_scopes', '_fingerprint', '_annual_vat_authoritative', '_settle_annual_vat', 'settle'}]
    for node in methods:
        node.decorator_list = []
    nodes.append(ast.ClassDef(name='Workbench', bases=[], keywords=[], body=methods, decorator_list=[]))
    canonical = lambda value: json.dumps(value, sort_keys=True, separators=(',', ':'))
    namespace = {'date': date, 'json': json, 'hashlib': hashlib, 'UserError': UserError,
                 'canonical': canonical, 'digest': lambda value: hashlib.sha256(canonical(value).encode()).hexdigest()}
    exec(compile(ast.fix_missing_locations(ast.Module(body=nodes, type_ignores=[])), '<native-workbench>', 'exec'), namespace)
    company = Row(id=1, l10n_lu_vat_filing_regime='quarterly', name='Disposable company')
    company._fields = {name: SimpleNamespace(store=True, type='char') for name in ('name', 'l10n_lu_vat_filing_regime')}
    company._lu_vat_declaration_regime = lambda: company.l10n_lu_vat_filing_regime if company.l10n_lu_vat_filing_regime != 'unknown' else False

    def annual(values):
        row = AnnualRow(id=len(env[ANNUAL].rows) + 1, _name=ANNUAL, **values,
            form_type='TVA_DECA', legacy_annual_mapping_json='{}', adjustment_fields_json='{}',
            text_fields_json='{}', expense_rows_json='[]', source_evidence_json='[]',
            periodic_version_ids=Rows(), reconciliation_notes_json='{}', choice_fields_json='{}',
            periodic_snapshots_json='[]', field_values_json='{}', ledger_snapshot_json=False,
            exceptions_json='[]', preparation_state='draft', version_id=False,
            prepare_calls=0, compute_calls=0, blocked=False, pdf_failure=False)
        row._fields = {name: None for name in namespace['ANNUAL_VAT_INPUTS']}
        return row

    env = Env({ANNUAL: Model(factory=annual), 'eisledger.accounting.draft': Model(),
               'lu.vat.declaration': Model(), 'account.move': Model(), 'account.move.line': Model(),
               'account.bank.statement.line': Model()})
    env.company = company
    env.cr = SimpleNamespace(savepoint=lambda: nullcontext())
    env[ANNUAL]._fields = {name: None for name in namespace['ANNUAL_VAT_INPUTS'] +
        ('preparation_state', 'version_id', 'exceptions_json', 'ledger_snapshot_json')}
    env[ANNUAL].action_compute = lambda: None
    env[ANNUAL].working_draft_values = lambda: None
    env[ANNUAL].action_prepare = lambda: None
    env[ANNUAL].action_generate_pdf = lambda: None
    workbench = namespace['Workbench']()
    workbench.env = env
    workbench._lock = lambda: company
    workbench._retain_working_draft = lambda outcome: None
    return SimpleNamespace(workbench=workbench, company=company, env=env, namespace=namespace)


def scope(regime='quarterly', year=2026):
    return {'year': year, 'filing_regime': regime, 'source_mode': 'ledger'}


def run(native):
    return native.workbench._settle_annual_vat(native.company, scope(native.company.l10n_lu_vat_filing_regime),
                                             native.env['eisledger.accounting.draft'], prepare_filings=True)


@pytest.mark.parametrize('regime', ['quarterly', 'monthly', 'annual_only'])
def test_native_regime_calendar_scope_not_fiscal_year_and_empty_books(native, regime):
    native.company.l10n_lu_vat_filing_regime = regime
    values = native.workbench._scopes(native.company, [date(2025, 12, 31), date(2026, 7, 1), date(2026, 8, 2)], 'annual_vat')
    assert values == [scope(regime, 2025), scope(regime)]
    assert native.workbench._scopes(native.company, [], 'annual_vat') == []
    if regime == 'annual_only':
        assert native.workbench._scopes(native.company, [date(2026, 7, 1)], 'vat') == []


def test_unknown_configuration_and_conflicting_native_history_block_without_creation(native):
    native.company.l10n_lu_vat_filing_regime = 'unknown'
    with pytest.raises(UserError, match='frequency_not_configured'):
        native.workbench._scopes(native.company, [date(2026, 7, 1)], 'annual_vat')
    native.company.l10n_lu_vat_filing_regime = 'monthly'
    native.env[ANNUAL].create({**scope(), 'company_id': 1, 'name': 'Known annual draft'})
    with pytest.raises(UserError, match='configuration_conflict'):
        native.workbench._scopes(native.company, [date(2026, 7, 1)], 'annual_vat')
    assert len(native.env[ANNUAL].created) == 1


def test_native_prepare_once_unchanged_fixed_point_and_no_duplicate_version(native):
    result, blocker = run(native)
    report = native.env[ANNUAL].rows[0]
    assert blocker is None and result['recomputed'] and result['version_id'] == 81
    assert report.source_mode == 'ledger' and report.prepare_calls == 1
    assert result['readiness'] == 'draft_generated_requires_review' and not result['filing_ready']
    assert result['scope']['period_start'] == '2026-01-01'
    again, _ = run(native)
    assert not again['recomputed'] and report.prepare_calls == 1
    assert len(native.env[ANNUAL].rows) == len(native.env['eisledger.accounting.draft'].rows) == 1


def test_blocked_native_computation_survives_and_is_cached_until_evidenced_inputs_change(native):
    report = native.env[ANNUAL].create({**scope(), 'company_id': 1, 'name': 'Known annual draft'})[0]
    report.blocked = True
    result, blocker = run(native)
    assert blocker is None and result['state'] == 'needs_review'
    assert result['blockers'][0]['detail']['line_id'] == 21
    assert 'version_id' not in result and report.field_values_json == '{"native":"literal output"}'
    assert result['native_computation']['sha256'] == hashlib.sha256(report.ledger_snapshot_json.encode()).hexdigest()
    again, _ = run(native)
    assert again['reused_blocker'] and report.prepare_calls == 1
    report.legacy_annual_mapping_json = '{"accounts":{"8":{"fields":[],"reason":"source classification"}}}'
    run(native)
    assert report.prepare_calls == 1  # Archived report mapping has no calculation effect.
    report.source_evidence_json = '[{"reference":"source","sha256":"' + 'a' * 64 + '"}]'
    run(native)
    assert report.prepare_calls == 2


@pytest.mark.parametrize('change', ['company', 'ledger', 'tax_configuration', 'periodic_version'])
def test_native_configuration_ledger_and_periodic_dependencies_invalidate_fingerprint(native, change):
    run(native)
    report = native.env[ANNUAL].rows[0]
    if change == 'company':
        native.company.name = 'Evidenced corrected legal name'
    elif change == 'ledger':
        native.env['account.move'].rows.append(Row(id=11, company_id=1, state='posted', date=date(2026, 8, 1), write_date='changed'))
    elif change == 'tax_configuration':
        native.env['account.tax'] = Model([Row(id=8, write_date='changed')])
    else:
        version = Row(id=37, source_model='lu.vat.declaration', source_id=2, snapshot_sha256='new-snapshot', xml_sha256='new-xml')
        native.env['lu.vat.declaration'].rows.append(Row(id=2, company_id=1, period_start=date(2026, 1, 1),
            period_end=date(2026, 3, 31), filing_frequency='quarterly', filing_version_id=version))
    changed, _ = run(native)
    assert changed['recomputed'] and report.prepare_calls == 2
    again, _ = run(native)
    assert not again['recomputed'] and report.prepare_calls == 2


@pytest.mark.parametrize('problem', ['duplicate', 'authoritative', 'manual'])
def test_existing_obligations_preserved_on_duplicate_authority_or_manual_conflict(native, problem):
    report = native.env[ANNUAL].create({**scope(), 'company_id': 1, 'name': 'Existing preparation'})[0]
    if problem == 'duplicate':
        native.env[ANNUAL].create({**scope(), 'company_id': 1, 'name': 'Duplicate preparation'})
    elif problem == 'authoritative':
        report.version_id = Row(id=20, validation_report='{"state":"externally_submitted"}')
    else:
        report.source_mode = 'manual'
    count = len(native.env[ANNUAL].rows)
    result, blocker = run(native)
    assert result is None and blocker['owner'] == 'review'
    assert len(native.env[ANNUAL].rows) == count and report.prepare_calls == 0


def test_pdf_failure_preserves_native_xml_version_and_partial_computation(native):
    report = native.env[ANNUAL].create({**scope(), 'company_id': 1, 'name': 'Existing preparation'})[0]
    report.pdf_failure = True
    result, _ = run(native)
    assert result['version_id'] == 81 and result['artifacts']['xml_sha256'] == 'x' * 64
    assert result['artifacts']['pdf_sha256'] is False and result['native_computation']
    assert result['readiness'] == 'preparing'
    assert any(b['reason'] == 'native_annual_vat_pdf_generation_failed' for b in result['blockers'])
    run(native)
    assert report.prepare_calls == 1


def test_changed_inputs_during_native_preparation_stop_replay_until_new_evidence(native):
    report = native.env[ANNUAL].create({**scope(), 'company_id': 1, 'name': 'Existing preparation'})[0]
    prepare = report.action_prepare
    def changing_prepare():
        result = prepare()
        report.source_evidence_json = json.dumps([{'reference': 'changed during calculation', 'sha256': 'a' * 64}])
        return result
    report.action_prepare = changing_prepare
    result, _ = run(native)
    assert result['automatic_retry'] is False and result['readiness'] == 'preparing'
    assert result['blockers'][0]['reason'] == 'settlement_inputs_changed_during_compute'
    again, _ = run(native)
    assert again['reused_blocker'] and report.prepare_calls == 1


def test_native_error_after_partial_compute_keeps_output_and_exact_configuration_exception(native):
    report = native.env[ANNUAL].create({**scope(), 'company_id': 1, 'name': 'Existing preparation'})[0]
    def prepare_error():
        report.prepare_calls += 1
        report.ledger_snapshot_json = '{"native":"classified output survives"}'
        report.field_values_json = '{"native":"supported fields"}'
        raise UserError('Configure the internal shared eCDF allocator and tenant credential')
    report.action_prepare = prepare_error
    result, _ = run(native)
    assert result['blockers'][0]['owner'] == 'configuration'
    assert result['blockers'][0]['detail'].startswith('Configure the internal shared eCDF allocator')
    assert result['native_computation'] and report.field_values_json == '{"native":"supported fields"}'
    run(native)
    assert report.prepare_calls == 1


def test_native_readback_change_does_not_reuse_stale_blocked_checkpoint(native):
    report = native.env[ANNUAL].create({**scope(), 'company_id': 1, 'name': 'Existing preparation'})[0]
    report.blocked = True
    run(native)
    report.blocked = False
    # An independently invoked native preparation changed the native output,
    # so the old blocked checkpoint cannot continue presenting stale evidence.
    report.action_prepare()
    result, _ = run(native)
    assert not result['blockers'] and not result.get('reused_blocker')
    assert result['version_id'] == report.version_id.id


def test_malformed_authority_evidence_preserves_existing_version(native):
    report = native.env[ANNUAL].create({**scope(), 'company_id': 1, 'name': 'Existing preparation'})[0]
    report.version_id = Row(id=20, validation_report='not JSON')
    result, blocker = run(native)
    assert result is None and blocker['reason'] == 'native_annual_vat_authority_evidence_invalid'
    assert report.version_id.id == 20 and report.prepare_calls == 0


@pytest.mark.parametrize('missing', ['model', 'field', 'method'])
def test_missing_native_annual_capability_blocks_without_creating_draft(native, missing):
    native.namespace['REPORTS'] = {'annual_vat': ANNUAL}
    if missing == 'model':
        del native.env[ANNUAL]
    elif missing == 'field':
        del native.env[ANNUAL]._fields['year']
    else:
        del native.env[ANNUAL].action_compute
    result = native.workbench.settle()
    assert result['reports'] == [] and result['blockers'][0]['owner'] == 'capability'
    assert native.env['eisledger.accounting.draft'].created == []


def test_settle_dispatches_native_annual_adapter_once_per_posted_year(native):
    native.namespace['REPORTS'] = {'annual_vat': ANNUAL}
    native.env['account.move'].rows.extend([Row(id=1, company_id=1, state='posted', date=date(2026, 2, 1), write_date='t1'),
        Row(id=2, company_id=1, state='draft', date=date(2025, 2, 1), write_date='t2')])
    result = native.workbench.settle()
    assert len(result['reports']) == 1 and result['reports'][0]['kind'] == 'annual_vat'
    assert result['reports'][0]['scope']['year'] == 2026 and result['external_authority'] is False


@pytest.mark.parametrize('partial', [False, True])
def test_native_annual_delivery_uses_vat_calendar_folder_and_scaffold(tmp_path, monkeypatch, partial):
    payloads = {'xml': b'<native/>', 'pdf': b'%PDF-native', 'snapshot_json': b'{"native":"snapshot"}', 'validation_report': b'{"state":"generated"}'}
    class Client:
        def execute_kw(self, model, method, args, kwargs):
            assert model == 'ecdf.filing.version' and method == 'read'
            assert 'annual_statement_pdfs' not in args[1]
            return [{'id': 81, **{f: payloads[f].decode() for f in args[1]}}]
    def export(client, version, path, *args):
        kind = path.stem
        path.write_bytes(payloads[kind])
        return {'path': str(path), 'sha256': hashlib.sha256(payloads[kind]).hexdigest(), 'odoo_id': version}
    monkeypatch.setattr('eisledger.odoo_cli.export_xml', export)
    monkeypatch.setattr('eisledger.odoo_cli.export_pdf', export)
    report = {'kind': 'annual_vat', 'model': ANNUAL, 'record_id': 1, 'version_id': 81,
        'scope': {**scope(), 'period_start': '2026-01-01', 'period_end': '2026-12-31'},
        'financial_year': {'date_from': '2026-01-01', 'date_to': '2026-12-31'},
        'readiness': 'preparing' if partial else 'draft_generated_requires_review',
        'blockers': [{'reason': 'native_annual_vat_pdf_generation_failed', 'owner': 'capability'}] if partial else [],
        'artifacts': {f'{kind}_sha256': hashlib.sha256(payloads[kind]).hexdigest() for kind in ('xml', 'pdf')}
        | {'snapshot_sha256': hashlib.sha256(payloads['snapshot_json']).hexdigest()}}
    if partial:
        report['artifacts']['pdf_sha256'] = False
    deliver_settlement(Client(), {'reports': [report]}, tmp_path)
    assert len(report['delivered_artifacts']) == (3 if partial else 4)
    assert all('/reports/vat_tva/2026/native-v81/' in r['path'] for r in report['delivered_artifacts'])
    deliver_settlement(Client(), {'reports': [report]}, tmp_path)
    assert all(r['reused'] for r in report['delivered_artifacts'])
    result_scaffold({'reports': [report]}, tmp_path, 'internal/annual-result.json')
    case = json.loads((tmp_path / 'internal/annual-result.json').read_text())['filing_preparations'][0]
    assert (case['kind'], case['scope'], case['period_basis']) == ('tva_annual', 'annual_vat', 'calendar_year')
    assert case['date_from'] == '2026-01-01' and case['state'] == 'preparing'
    assert bool(case['blockers']) == partial


def test_generated_annual_delivery_refuses_missing_required_artifact(tmp_path):
    report = {'kind': 'annual_vat', 'version_id': 81, 'readiness': 'draft_generated_requires_review',
              'financial_year': {'date_from': '2026-01-01', 'date_to': '2026-12-31'},
              'artifacts': {'xml_sha256': 'x', 'snapshot_sha256': 's', 'pdf_sha256': False}}
    with pytest.raises(ValueError, match='lacks required artifacts'):
        deliver_settlement(None, {'reports': [report]}, tmp_path)


def test_default_refresh_calculates_without_filing_setup_and_reuses_native_draft(native):
    method = native.workbench._settle_annual_vat
    first, gap = method(native.company, scope(), native.env['eisledger.accounting.draft'])
    report = native.env[ANNUAL].rows[0]
    assert gap is None and first['working_calculation_succeeded']
    assert first['readiness'] == 'draft_generated' and not first.get('version_id')
    assert report.compute_calls == 1 and report.prepare_calls == 0
    second, _ = method(native.company, scope(), native.env['eisledger.accounting.draft'])
    assert not second['recomputed'] and report.compute_calls == 1
    filing, _ = run(native)
    assert filing['version_id'] == 81 and report.prepare_calls == 1
