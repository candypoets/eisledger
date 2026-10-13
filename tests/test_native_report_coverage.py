"""Execute actual native coverage methods offline; no live ledger or calculations."""
import ast
import calendar
from contextlib import contextmanager
from copy import deepcopy
from datetime import date, timedelta
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from eisledger.accounting_workbench import transport_contract

ROOT = Path(__file__).resolve().parents[1]
MODEL = 'eisledger.accounting.workbench'
TRACKERS = 'eisledger.accounting.draft'
SOURCES = [{'reference': 'inbox/original-request.eml', 'sha256': 'a' * 64}]
CONTRACT = transport_contract()


class UserError(Exception):
    pass


class Row(SimpleNamespace):
    def __eq__(self, other):
        return isinstance(other, Row) and (self._name, self.id) == (other._name, other.id)

    def read(self, fields, load=True):
        def value(item):
            if isinstance(item, Row):
                return [item.id, getattr(item, 'name', str(item.id))] if load else item.id
            if isinstance(item, date):
                return str(item)
            return item
        return [{'id': self.id, **{key: value(getattr(self, key)) for key in fields}}]

    def write(self, values):
        self.__dict__.update(values)

    def working_draft_values(self):
        return {'issues': [], 'rows': []}

    def action_compute(self):
        self.compute_calls += 1
        if self.compute_error:
            raise UserError(self.compute_error)

    def action_generate_xml(self):
        self.filing_version_id = self.native_version

    def action_validate_xml(self):
        pass

    def action_generate_pdf(self):
        pass

    def action_generate_pdfs(self):
        self.filing_version_id = self.native_version

    def action_prepare(self):
        self.compute_calls += 1
        self.version_id = self.native_version
        self.preparation_state = 'prepared'


class Rows(list):
    @property
    def ids(self):
        return [r.id for r in self]

    def filtered(self, predicate):
        return Rows(r for r in self if predicate(r))

    def mapped(self, name):
        return [getattr(r, name) for r in self]

    def read(self, fields, load=True):
        return [r.read(fields, load=load)[0] for r in self]

    def exists(self):
        return self

    def browse(self, record_id):
        return Rows(r for r in self if r.id == record_id)

    @property
    def _fields(self):
        return self[0]._fields if self else {}

    def __getattr__(self, name):
        if name.startswith('__'):
            raise AttributeError(name)
        if len(self) != 1:
            raise AssertionError('Expected native singleton: ' + name)
        value = getattr(self[0], name)
        return value


class Model:
    def __init__(self, env, name):
        self.env, self.name, self.rows, self.created = env, name, Rows(), []
        self._fields = {}
        self.distort_created_field = None

    def search(self, domain, limit=None, **kwargs):
        def matches(row):
            for key, op, wanted in domain:
                actual = getattr(row, key)
                if isinstance(actual, Row):
                    actual = actual.id
                if isinstance(actual, date):
                    actual = str(actual)
                if isinstance(wanted, date):
                    wanted = str(wanted)
                if op == '=' and actual != wanted:
                    return False
                if op == 'in' and actual not in wanted:
                    return False
                if op == '<=' and actual > wanted:
                    return False
                if op == '>=' and actual < wanted:
                    return False
            return True
        selected = self.rows.filtered(matches)
        return Rows(selected[:limit]) if limit else selected

    def search_count(self, domain):
        return len(self.search(domain))

    def browse(self, ids):
        return Rows(r for r in self.rows if r.id in ids)

    def with_company(self, company):
        return self

    def default_get(self, fields):
        return {'accounting_regime': self.env.accounting_regime}

    def create(self, values):
        self.created.append(dict(values))
        values = dict(values)
        if values.get('company_id') == self.env.company.id:
            values['company_id'] = self.env.company
        for key in ('period_start', 'period_end'):
            if isinstance(values.get(key), str):
                values[key] = date.fromisoformat(values[key])
        defaults = {'result_json': '{}', 'coverage_binding_json': '{}', 'fingerprint': False}
        if self.name.startswith('lu.'):
            defaults.update(state='draft', source_mode='ledger', preparation_state='draft',
                            version_id=False, filing_version_id=False, exceptions_json='[]',
                            ledger_snapshot_json=False, compute_calls=0, compute_error=None,
                            input_revision=0)
            version = Row(_name='lu.ecdf.filing.version', id=1000 + len(self.rows),
                xml_sha256='x' * 64, snapshot_sha256='s' * 64, pdf_sha256='p' * 64,
                validation_report='{}')
            defaults['native_version'] = version
        row = Row(_name=self.name, id=len(self.rows) + 1, **{**defaults, **values})
        row._fields = {key: SimpleNamespace(type='many2one' if key == 'company_id' else 'char')
                       for key in row.__dict__ if not key.startswith('_')}
        if self.distort_created_field:
            setattr(row, *self.distort_created_field)
        self.rows.append(row)
        return Rows([row])


class Env(dict):
    @contextmanager
    def savepoint(self):
        snapshots = {name: ([(row, deepcopy(row.__dict__)) for row in model.rows], deepcopy(model.created))
                     for name, model in self.items() if isinstance(model, Model)}
        try:
            yield
        except Exception:
            for name, (rows, created) in snapshots.items():
                for row, values in rows:
                    row.__dict__.clear()
                    row.__dict__.update(values)
                self[name].rows = Rows(row for row, _ in rows)
                self[name].created = created
            raise


@pytest.fixture
def native():
    tree = ast.parse((ROOT / 'odoo_addons/l10n_lu_ecdf_base/models/accounting_workbench.py').read_text())
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'AccountingWorkbench')
    names = {'_scopes', '_working_vat_dates', '_coverage_scopes', '_coverage_key', '_coverage_target', '_coverage_binding',
             'ensure_report_coverage', '_bound_coverage_scopes', '_coverage_scope_overlaps', '_annual_vat_authoritative',
             '_settle_annual_vat', 'settle', 'apply'}
    methods = [deepcopy(n) for n in cls.body if isinstance(n, ast.FunctionDef) and n.name in names]
    for method in methods:
        method.decorator_list = []
    assignments = [n for n in tree.body if isinstance(n, ast.Assign)]
    module = ast.Module(body=[*assignments, ast.ClassDef(name='Workbench', bases=[], keywords=[], body=methods, decorator_list=[])], type_ignores=[])
    namespace = dict(date=date, timedelta=timedelta, calendar=calendar, json=json, hashlib=hashlib,
        UserError=UserError, ValidationError=UserError, canonical=CONTRACT.canonical,
        digest=CONTRACT.digest, resolve=CONTRACT.resolve,
        validate_operations=CONTRACT.validate_operations, validate_report_coverage=CONTRACT.validate_report_coverage,
        call_kw=lambda target, method, args, kwargs: getattr(target, method)(*args, **kwargs),
        models=SimpleNamespace(BaseModel=Rows),
        fields=SimpleNamespace(Date=SimpleNamespace(context_today=lambda record: date(2030, 1, 1))))
    exec(compile(ast.fix_missing_locations(module), '<actual-native-coverage>', 'exec'), namespace)
    env = Env()
    env.company = Row(_name='res.company', id=1, l10n_lu_vat_filing_regime='quarterly', name='Disposable')
    env.company._lu_vat_declaration_regime = lambda: env.company.l10n_lu_vat_filing_regime
    env.company.compute_fiscalyear_dates = lambda day: {'date_from': date(day.year, 1, 1), 'date_to': date(day.year, 12, 31)}
    env.accounting_regime = 'accrual'
    env.cr = SimpleNamespace(savepoint=env.savepoint)
    for name in [*namespace['REPORTS'].values(), TRACKERS, 'account.move', 'account.bank.statement.line', 'eisledger.accounting.operation']:
        env[name] = Model(env, name)
    annual = env[namespace['REPORTS']['annual_vat']]
    annual._fields = {key: None for key in (*namespace['ANNUAL_VAT_INPUTS'], 'preparation_state', 'version_id', 'exceptions_json', 'ledger_snapshot_json')}
    annual.action_prepare = annual.action_generate_pdf = annual.action_compute = annual.working_draft_values = lambda: None
    wb = namespace['Workbench']()
    wb.env = env
    wb._lock = lambda: env.company
    wb.with_company = lambda company: wb
    # Scope orchestration tests supply an immutable native fingerprint, never an
    # independently computed accounting result. Full fingerprint/native artifact
    # integration remains a separate disposable native test.
    wb._fingerprint = lambda report: str(report.input_revision)
    # PDF/native partial-output behavior is exercised by test_report_refresh;
    # this fixture models coverage and transaction ownership only.
    wb._retain_working_draft = lambda outcome: None
    env[MODEL] = wb
    return SimpleNamespace(wb=wb, env=env, company=env.company, namespace=namespace)


def coverage(kind='vat', start='2025-01-01', end='2025-12-31'):
    return {'kind': kind, 'period_start': start, 'period_end': end}


def ensure(native, intent=None, sources=None):
    return native.wb.ensure_report_coverage(intent or coverage(), sources or SOURCES)


def operation(intent=None):
    return {'key': 'coverage:2025:v1', 'sources': deepcopy(SOURCES), 'steps': [
        {'id': 'coverage', 'model': MODEL, 'method': 'ensure_report_coverage',
         'args': [intent or coverage(), deepcopy(SOURCES)], 'kwargs': {}}], 'verify': [
        {'model': 'lu.vat.declaration', 'ids': {'$ref': 'coverage', 'path': ['record_ids']},
         'fields': ['company_id', 'period_start', 'period_end', 'filing_frequency'],
         'expected': {'company_id': 1, 'filing_frequency': 'quarterly'}}]}


@pytest.mark.parametrize('frequency,count', [('monthly', 12), ('quarterly', 4)])
def test_native_calendar_split_source_bindings_and_no_computation(native, frequency, count):
    native.company.l10n_lu_vat_filing_regime = frequency
    result = ensure(native, coverage(start='2024-01-01', end='2024-12-31'))
    assert len(result['record_ids']) == len(result['checkpoint_ids']) == count
    assert result['scopes'][0]['period_start'] == '2024-01-01'
    assert result['scopes'][-1]['period_end'] == '2024-12-31'
    if frequency == 'monthly':
        assert result['scopes'][1]['period_end'] == '2024-02-29'
    assert result['company_id'] == 1 and result['readiness'] == 'not_assessed'
    assert not result['computed']
    assert all(r.compute_calls == 0 and not r.filing_version_id for r in native.env[result['model']].rows)
    for tracker, value in zip(native.env[TRACKERS].rows, result['coverage_binding_jsons']):
        binding = json.loads(value)
        assert tracker.coverage_binding_json == value
        assert binding['requests'][0]['sources'] == SOURCES
        assert binding['requests'][0]['coverage']['kind'] == 'vat'


def test_overlapping_requests_and_same_request_are_idempotent(native):
    first = ensure(native, coverage(end='2025-06-30'))
    same = ensure(native, coverage(end='2025-06-30'))
    assert first == same
    second = ensure(native, coverage(start='2025-04-01', end='2025-09-30'))
    assert first['record_ids'][1] == second['record_ids'][0]
    assert len(native.env['lu.vat.declaration'].rows) == 3
    requests = json.loads(native.env[TRACKERS].rows[1].coverage_binding_json)['requests']
    assert len(requests) == 2
    later = native.wb.settle()
    assert len(later['reports']) == 3 and all(r['recomputed'] for r in later['reports'] if r['kind'] == 'vat')
    again = native.wb.settle()
    assert len(again['reports']) == 3 and not any(r['recomputed'] for r in again['reports'])
    assert len(native.env['lu.vat.declaration'].rows) == 3
    assert all(r.compute_calls == 1 for r in native.env['lu.vat.declaration'].rows)


@pytest.mark.parametrize('intent', [coverage(start='2025-01-02'), coverage(end='2025-12-30'),
    coverage(start='2025-02-01', end='2025-03-31')])
def test_truncated_periods_rejected_before_any_create(native, intent):
    with pytest.raises(UserError, match='aligned'):
        ensure(native, intent)
    assert not native.env['lu.vat.declaration'].rows and not native.env[TRACKERS].rows


@pytest.mark.parametrize('intent,sources', [
    ({'kind': 'vat'}, SOURCES), (coverage(kind=[]), SOURCES),
    (coverage(start='2025-01-01', end='2026-02-01'), SOURCES),
    (coverage(start='2025-02-30'), SOURCES), (coverage(start='2025-1-01'), SOURCES),
    (coverage(start='2025-12-31', end='2025-01-01'), SOURCES),
    (coverage(), []), (coverage(), [{'reference': 'bad\nsource', 'sha256': 'a' * 64}]),
    (coverage(), [{'reference': 'x', 'sha256': 'A' * 64}]), (coverage(), SOURCES * 2),
])
def test_literal_validation_is_local_and_precedes_native_calls(intent, sources):
    with pytest.raises(ValueError):
        CONTRACT.validate_report_coverage(intent, sources)


def test_enclosing_sources_checked_by_shared_validator_without_restricting_other_methods():
    op = operation()
    assert CONTRACT.validate_operations([op]) == [op]
    op['steps'][0]['args'][1] = [{'reference': 'different-source', 'sha256': 'b' * 64}]
    with pytest.raises(ValueError, match='exactly match'):
        CONTRACT.validate_operations([op])
    op['steps'][0].update(method='another_public_native_method', args=[{'arbitrary': True}], kwargs={'other': 1})
    assert CONTRACT.validate_operations([op])


@pytest.mark.parametrize('problem', ['duplicate', 'authoritative', 'configuration', 'checkpoint'])
def test_all_targets_preflight_prevents_partial_earlier_scope_creation(native, problem):
    values = {'company_id': 1, 'period_start': '2025-10-01', 'period_end': '2025-12-31',
              'filing_frequency': 'quarterly', 'accounting_regime': 'accrual'}
    known = native.env['lu.vat.declaration'].create(values)
    if problem == 'duplicate':
        native.env['lu.vat.declaration'].create(values)
    elif problem == 'authoritative':
        known[0].state = 'expert_reviewed'
    elif problem == 'configuration':
        known[0].filing_frequency = 'monthly'
    else:
        key = native.wb._coverage_key('vat', {key: values[key] for key in values if key != 'company_id'})
        native.env[TRACKERS].create({'company_id': 1, 'key': key, 'report_model': 'lu.vat.declaration', 'report_id': 99})
    before = len(native.env['lu.vat.declaration'].rows)
    with pytest.raises(UserError):
        ensure(native)
    assert len(native.env['lu.vat.declaration'].rows) == before
    assert not any(r.period_start == date(2025, 1, 1) for r in native.env['lu.vat.declaration'].rows)


def test_native_noncalendar_and_exceptional_fiscal_bounds(native):
    native.company.compute_fiscalyear_dates = lambda day: {
        'date_from': date(day.year - 1 if day.month < 7 else day.year, 7, 1),
        'date_to': date(day.year if day.month < 7 else day.year + 1, 6, 30)}
    result = ensure(native, coverage('year_end', '2024-07-01', '2025-06-30'))
    assert result['scopes'] == [{'period_start': '2024-07-01', 'period_end': '2025-06-30'}]
    with pytest.raises(UserError, match='aligned'):
        ensure(native, coverage('year_end'))
    model = native.env['lu.annual.accounts']
    exceptional = model.create({'company_id': 1, 'period_start': '2026-01-01', 'period_end': '2026-06-30'})
    other = ensure(native, coverage('year_end', '2026-01-01', '2026-06-30'))
    assert other['record_ids'] == exceptional.ids


def test_interior_exceptional_period_overlap_is_not_missed_by_endpoint_probes(native):
    model = native.env['lu.annual.accounts']
    model.create({'company_id': 1, 'period_start': '2025-01-01', 'period_end': '2025-12-31'})
    model.create({'company_id': 1, 'period_start': '2025-03-01', 'period_end': '2025-04-30'})
    with pytest.raises(UserError, match='ambiguous'):
        ensure(native, coverage('year_end'))
    assert not native.env[TRACKERS].rows


@pytest.mark.parametrize('frequency', ['monthly', 'quarterly', 'annual_only'])
def test_annual_coverage_calendar_native_regime_and_manual_guard(native, frequency):
    native.company.l10n_lu_vat_filing_regime = frequency
    result = ensure(native, coverage('annual_vat'))
    assert result['scopes'] == [{'year': 2025, 'filing_regime': frequency, 'source_mode': 'ledger'}]
    assert native.env[result['model']].rows[0].compute_calls == 0
    with pytest.raises(UserError, match='exact_calendar_year'):
        ensure(native, coverage('annual_vat', '2024-07-01', '2025-06-30'))
    native.env[result['model']].rows[0].source_mode = 'manual'
    with pytest.raises(UserError, match='manual_draft'):
        ensure(native, coverage('annual_vat'))
    if frequency == 'annual_only':
        with pytest.raises(UserError, match='annual_only'):
            ensure(native)


def test_unknown_config_and_bound_config_change_retained_as_blocker(native):
    native.company.l10n_lu_vat_filing_regime = 'unknown'
    with pytest.raises(UserError, match='not_configured'):
        ensure(native)
    native.company.l10n_lu_vat_filing_regime = 'quarterly'
    ensure(native)
    native.company.l10n_lu_vat_filing_regime = 'monthly'
    result = native.wb.settle()
    assert not result['reports']
    assert len([b for b in result['blockers'] if b.get('checkpoint_id')]) == 4
    assert all(r.compute_calls == 0 for r in native.env['lu.vat.declaration'].rows)


def test_settle_does_not_union_untracked_old_drafts_and_preserves_blocked_readback(native):
    selected = ensure(native, coverage(end='2025-03-31'))
    model = native.env['lu.vat.declaration']
    model.rows[0].compute_error = 'precise native configuration input missing'
    model.create({'company_id': 1, 'period_start': '2024-01-01', 'period_end': '2024-03-31',
                  'filing_frequency': 'quarterly', 'accounting_regime': 'accrual'})
    result = native.wb.settle()
    assert [r['record_id'] for r in result['reports']] == selected['record_ids']
    assert result['reports'][0]['blockers'][0]['detail'] == 'precise native configuration input missing'
    binding = native.env[TRACKERS].rows[0].coverage_binding_json
    again = native.wb.settle()
    assert again['reports'][0]['reused_blocker']
    assert native.env[TRACKERS].rows[0].coverage_binding_json == binding
    assert model.rows[1].compute_calls == 0


def test_periodic_calculation_survives_filing_identifier_failure(native, monkeypatch):
    ensure(native, coverage(end='2025-03-31'))
    report = native.env['lu.vat.declaration'].rows[0]
    report.calculation_trace_json = 'old-output'
    def compute(row):
        row.compute_calls += 1
        row.calculation_trace_json = 'fresh-native-output'
    def export(row):
        row.calculation_trace_json = 'transient-export-state'
        raise UserError('declarer matricule missing')
    monkeypatch.setattr(Row, 'action_compute', compute)
    monkeypatch.setattr(Row, 'action_generate_xml', export)
    result = native.wb.settle(prepare_filings=True)
    assert report.calculation_trace_json == 'fresh-native-output'
    assert report.compute_calls == 1
    periodic = next(r for r in result['reports'] if r['kind'] == 'vat')
    assert periodic['working_calculation_succeeded']
    assert periodic['blockers'][0]['reason'] == 'declarer matricule missing'
    assert not periodic.get('version_id') and not periodic['filing_ready']


def test_current_periods_are_native_working_scopes_without_posted_activity(native):
    result = native.wb.settle(include_current=True)
    periodic = next(r for r in result['reports'] if r['kind'] == 'vat')
    assert periodic['scope']['period_start'] == '2030-01-01'
    assert periodic['scope']['period_end'] == '2030-03-31'
    assert not periodic['filing_ready']
    assert not native.env['account.move'].rows


@pytest.mark.parametrize('frequency,starts', [
    ('quarterly', ['2029-04-01', '2029-07-01', '2029-10-01', '2030-01-01']),
    ('monthly', ['2029-04-01', '2029-05-01', '2029-06-01', '2029-07-01',
                 '2029-08-01', '2029-09-01', '2029-10-01', '2029-11-01',
                 '2029-12-01', '2030-01-01'])])
def test_routine_refresh_fills_empty_periods_through_today_and_reuses_them(native, frequency, starts):
    native.company.l10n_lu_vat_filing_regime = frequency
    native.env['account.move'].create({'company_id': 1, 'state': 'posted', 'date': date(2029, 4, 18)})
    first = native.wb.settle(include_current=True)
    periodic = [r for r in first['reports'] if r['kind'] == 'vat']
    assert sorted(r['scope']['period_start'] for r in periodic) == starts
    assert all(not r['filing_ready'] and not r.get('version_id') for r in periodic)
    again = native.wb.settle(include_current=True)
    assert all(not r['recomputed'] for r in again['reports'] if r['kind'] == 'vat')
    assert len(native.env['lu.vat.declaration'].rows) == len(starts)


def test_future_posting_does_not_fill_future_intervening_periods(native):
    native.env['account.move'].create({'company_id': 1, 'state': 'posted', 'date': date(2031, 7, 1)})
    result = native.wb.settle(include_current=True)
    assert sorted(r['scope']['period_start'] for r in result['reports'] if r['kind'] == 'vat') == ['2030-01-01', '2031-07-01']


def test_explicit_filing_preparation_does_not_infer_empty_intervening_returns(native):
    native.env['account.move'].create({'company_id': 1, 'state': 'posted', 'date': date(2029, 4, 18)})
    result = native.wb.settle(include_current=True, prepare_filings=True)
    assert sorted(r['scope']['period_start'] for r in result['reports'] if r['kind'] == 'vat') == ['2029-04-01', '2030-01-01']


def test_posted_scope_union_deduplicates_explicit_scope_and_keeps_other_activity(native):
    ensure(native, coverage(end='2025-03-31'))
    native.env['account.move'].create({'company_id': 1, 'state': 'posted', 'date': date(2025, 2, 1)})
    native.env['account.move'].create({'company_id': 1, 'state': 'posted', 'date': date(2025, 7, 1)})
    result = native.wb.settle()
    periodic = [r for r in result['reports'] if r['kind'] == 'vat']
    assert [r['scope']['period_start'] for r in periodic] == ['2025-01-01', '2025-07-01']
    assert len({r['record_id'] for r in periodic}) == 2


def test_source_bound_apply_exact_native_readback_and_lost_response_reuse(native):
    op = operation(coverage(end='2025-03-31'))
    first = native.wb.apply([op])['receipts'][0]
    assert first['state'] == 'verified' and first['sources'] == SOURCES
    assert first['readbacks'][0]['records'][0]['period_start'] == '2025-01-01'
    again = native.wb.apply([op])['receipts'][0]
    assert again['reused'] and again['results'] == first['results']
    assert len(native.env['lu.vat.declaration'].rows) == len(native.env[TRACKERS].rows) == 1
    changed = deepcopy(op)
    changed['steps'][0]['args'][0]['period_end'] = '2025-06-30'
    with pytest.raises(UserError, match='key reused'):
        native.wb.apply([changed])


def test_failed_final_native_readback_rolls_back_all_scope_creates_and_keeps_receipt(native):
    op = operation()
    op['verify'][0]['expected']['filing_frequency'] = 'monthly'
    receipt = native.wb.apply([op])['receipts'][0]
    assert receipt['state'] == 'blocked' and receipt['outcome'] == 'rolled_back'
    assert not receipt['automatic_retry']
    assert not native.env['lu.vat.declaration'].rows and not native.env[TRACKERS].rows
    assert len(native.env['eisledger.accounting.operation'].rows) == 1


def test_native_create_readback_disagreement_rolls_back_before_registration(native):
    native.env['lu.vat.declaration'].distort_created_field = ('filing_frequency', 'monthly')
    receipt = native.wb.apply([operation()])['receipts'][0]
    assert receipt['state'] == 'blocked' and 'readback_mismatch' in receipt['reason']
    assert not native.env['lu.vat.declaration'].rows and not native.env[TRACKERS].rows


def test_source_order_canonical_deduplication_and_scope_memoization(native):
    sources = [SOURCES[0], {'reference': 'inbox/company.pdf', 'sha256': 'b' * 64}]
    native.company.l10n_lu_vat_filing_regime = 'monthly'
    first = ensure(native, sources=sources)
    second = ensure(native, sources=list(reversed(sources)))
    assert first == second
    assert all(len(json.loads(r.coverage_binding_json)['requests']) == 1 for r in native.env[TRACKERS].rows)
    calls = []
    original = native.wb._scopes
    native.wb._scopes = lambda company, dates, kind: (calls.append((kind, len(dates))) or original(company, dates, kind))
    native.wb.settle()
    # One activity-scope call per installed kind and one shared request validation
    # for all twelve bound monthly checkpoints, not twelve year traversals.
    assert [call for call in calls if call[0] == 'vat'] == [('vat', 0), ('vat', 12)]
    assert max(count for _, count in calls) <= 13


def test_annual_and_year_end_binding_survives_computation_outcomes(native):
    annual = ensure(native, coverage('annual_vat'))
    accounts = ensure(native, coverage('year_end'))
    first = native.wb.settle(prepare_filings=True)
    assert {r['kind'] for r in first['reports']} == {'annual_vat', 'year_end'}
    bindings = [r.coverage_binding_json for r in native.env[TRACKERS].rows]
    versions = {r['kind']: r['version_id'] for r in first['reports']}
    again = native.wb.settle(prepare_filings=True)
    assert {r['kind']: r['version_id'] for r in again['reports']} == versions
    assert not any(r['recomputed'] for r in again['reports'])
    assert [r.coverage_binding_json for r in native.env[TRACKERS].rows] == bindings
    assert annual['record_ids'] == accounts['record_ids'] == [1]
    assert all(json.loads(r.result_json).get('version_id') for r in native.env[TRACKERS].rows)


def test_mixed_authoritative_and_editable_periodic_existing_correction_behavior(native):
    values = {'company_id': 1, 'period_start': '2025-01-01', 'period_end': '2025-03-31',
              'filing_frequency': 'quarterly', 'accounting_regime': 'accrual'}
    historical = native.env['lu.vat.declaration'].create(values)[0]
    historical.state = 'expert_reviewed'
    correction = native.env['lu.vat.declaration'].create(values)
    result = ensure(native, coverage(end='2025-03-31'))
    assert result['record_ids'] == correction.ids
    assert historical.compute_calls == 0


def test_checkpoint_write_readback_error_is_atomic_and_retained(native):
    native.env[TRACKERS].distort_created_field = ('report_id', 999)
    receipt = native.wb.apply([operation()])['receipts'][0]
    assert receipt['state'] == 'blocked' and 'checkpoint_readback_mismatch' in receipt['reason']
    assert not native.env[TRACKERS].rows and not native.env['lu.vat.declaration'].rows


def test_corrupt_binding_cannot_fall_back_to_posted_scope_computation(native):
    ensure(native, coverage(end='2025-03-31'))
    native.env['account.move'].create({'company_id': 1, 'state': 'posted', 'date': date(2025, 2, 1)})
    native.env[TRACKERS].rows[0].coverage_binding_json = 'broken-json'
    result = native.wb.settle()
    assert not [r for r in result['reports'] if r['kind'] == 'vat']
    assert any(b.get('checkpoint_id') == 1 for b in result['blockers'])
    assert native.env['lu.vat.declaration'].rows[0].compute_calls == 0


def test_same_bound_request_revalidated_again_after_next_configuration_change(native):
    ensure(native)
    first = native.wb.settle()
    assert len(first['reports']) == 4
    native.company.l10n_lu_vat_filing_regime = 'monthly'
    second = native.wb.settle()
    assert not second['reports']
    assert all(r.compute_calls == 1 for r in native.env['lu.vat.declaration'].rows)


def test_changed_configuration_does_not_create_replacement_posted_scopes_in_blocked_interval(native):
    ensure(native, coverage(end='2025-03-31'))
    native.env['account.move'].create({'company_id': 1, 'state': 'posted', 'date': date(2025, 2, 1)})
    native.env['account.move'].create({'company_id': 1, 'state': 'posted', 'date': date(2025, 7, 1)})
    native.company.l10n_lu_vat_filing_regime = 'monthly'
    result = native.wb.settle()
    periodic = [r for r in result['reports'] if r['kind'] == 'vat']
    assert [r['scope']['period_start'] for r in periodic] == ['2025-07-01']
    assert any(b.get('checkpoint_id') == 1 for b in result['blockers'])
    assert native.env['lu.vat.declaration'].rows[0].compute_calls == 0
    assert not any(r.period_start == date(2025, 2, 1) for r in native.env['lu.vat.declaration'].rows)


def test_binding_hash_or_native_identity_corruption_blocks_only_affected_scope(native):
    ensure(native, coverage(end='2025-06-30'))
    tracker = native.env[TRACKERS].rows[0]
    original = json.loads(tracker.coverage_binding_json)
    original['requests'][0]['request_sha256'] = 'f' * 64
    tracker.coverage_binding_json = CONTRACT.canonical(original)
    result = native.wb.settle()
    assert [r['scope']['period_start'] for r in result['reports']] == ['2025-04-01']
    assert result['blockers'][0]['record_id'] == 1
    assert native.env['lu.vat.declaration'].rows[0].compute_calls == 0


def test_exact_checkpoint_binding_is_read_back_inside_generic_apply(native):
    op = operation(coverage(end='2025-03-31'))
    op['verify'].append({'model': TRACKERS,
        'ids': {'$ref': 'coverage', 'path': ['checkpoint_ids']},
        'fields': ['company_id', 'report_id', 'report_model', 'coverage_binding_json'],
        'expected': {'company_id': 1, 'report_model': 'lu.vat.declaration',
            'report_id': {'$ref': 'coverage', 'path': ['record_ids', 0]},
            'coverage_binding_json': {'$ref': 'coverage', 'path': ['coverage_binding_jsons', 0]}}})
    receipt = native.wb.apply([op])['receipts'][0]
    assert receipt['state'] == 'verified'
    binding = json.loads(receipt['readbacks'][1]['records'][0]['coverage_binding_json'])
    assert binding['requests'][0]['sources'] == SOURCES
    assert binding['requests'][0]['coverage']['period_end'] == '2025-03-31'


@pytest.mark.parametrize('invalid', ['[]', 'null', 'false'])
def test_invalid_empty_binding_is_not_silently_replaced(native, invalid):
    ensure(native, coverage(end='2025-03-31'))
    native.env[TRACKERS].rows[0].coverage_binding_json = invalid
    with pytest.raises(UserError, match='binding_invalid'):
        ensure(native, coverage(end='2025-03-31'))
    assert native.env[TRACKERS].rows[0].coverage_binding_json == invalid


def test_calendar_last_representable_year_does_not_overflow_scope_probe(native):
    result = ensure(native, coverage(start='9999-10-01', end='9999-12-31'))
    assert result['scopes'][0]['period_end'] == '9999-12-31'
    assert not result['computed']


def test_formation_activity_never_creates_overlapping_calendar_year(native):
    model = native.env['lu.annual.accounts']
    known = model.create({'company_id': 1, 'period_start': '2025-01-08', 'period_end': '2025-12-31'})
    with pytest.raises(UserError, match='posted_activity_outside_financial_year'):
        native.wb._scopes(native.company, [date(2025, 1, 6), date(2025, 3, 1)], 'year_end')
    assert len(model.rows) == 1 and model.rows[0].id == known[0].id
    # Settlement returns an agent-owned blocker and still prepares other kinds.
    native.env['account.move'].create({'company_id': 1, 'state': 'posted', 'date': date(2025, 1, 6)})
    result = native.wb.settle()
    assert {'owner': 'agent', 'reason': 'posted_activity_outside_financial_year',
            'model': 'lu.annual.accounts'} in result['blockers']
    assert len(model.rows) == 1
    assert any(row['kind'] == 'vat' for row in result['reports'])


def test_adjacent_years_and_repeated_days_remain_valid(native):
    model = native.env['lu.annual.accounts']
    model.create({'company_id': 1, 'period_start': '2025-01-08', 'period_end': '2025-12-31'})
    scopes = native.wb._scopes(native.company, [date(2025, 3, 1), date(2026, 1, 1), date(2026, 12, 31)], 'year_end')
    assert scopes == [{'period_start': '2025-01-08', 'period_end': '2025-12-31'},
                      {'period_start': '2026-01-01', 'period_end': '2026-12-31'}]
