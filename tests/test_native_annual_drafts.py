"""Native provisional calculation/export with blocked filing; no live Odoo."""
import ast
import base64
import hashlib
import importlib
import json
from pathlib import Path
import re
from types import SimpleNamespace

import pytest

from test_ecdf_generators import services, transport
from test_report_refresh import native_working_draft

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = [{'reference': 'synthetic-source.pdf', 'sha256': 'a' * 64}]
BASE_FIELDS = {'002': '21000.00', '701': '21000.00', '702': '3570.00', '771': '18500.00'}


class UserError(Exception):
    pass


@pytest.fixture
def declaration(services):
    annual = importlib.import_module('odoo.addons.l10n_lu_ecdf.services.annual_tva')
    tree = ast.parse((ROOT / 'odoo_addons/l10n_lu_ecdf/models/annual_vat.py').read_text())
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef))
    methods = [n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name in
               {'_annual_field_inputs', 'working_draft_values', 'action_prepare'}]
    namespace = {'json': json, 'hashlib': hashlib, 're': re, 'UserError': UserError,
                 **{name: getattr(annual, name) for name in ('annual_numeric_fields', 'simplified_numeric_fields',
                    'build_annual_tva_xml', 'build_simplified_tva_xml')}}
    nodes = [ast.ClassDef(name='Declaration', bases=[], keywords=[], body=methods, decorator_list=[])]
    exec(compile(ast.fix_missing_locations(ast.Module(body=nodes, type_ignores=[])), '<native-annual>', 'exec'), namespace)
    report = namespace['Declaration']()
    company = SimpleNamespace(name='Évidenced SARL', currency_id=SimpleNamespace(name='EUR'),
                              l10n_lu_ecdf_matricule='', company_registry='B123456', vat=False)
    def allocator(*args):
        raise UserError('Configure the internal shared eCDF allocator and tenant credential')
    company._lu_reference_for = allocator
    report.__dict__.update(id=3, company_id=company, env=SimpleNamespace(company=company),
        year=2026, form_type='TVA_DECA', source_mode='ledger', filing_regime='quarterly',
        field_values_json=json.dumps(BASE_FIELDS), adjustment_fields_json='{"077":3145,"081":714}',
        source_evidence_json=json.dumps(EVIDENCE), ledger_snapshot_json='{"native":"fresh ledger"}',
        exceptions_json='[]', text_fields_json='{}', choice_fields_json='{}', expense_rows_json='[]',
        periodic_version_ids=[], periodic_snapshots_json='[]', version_id=False, preparation_state='draft')
    report.ensure_one = lambda: None
    report.action_compute = lambda: True
    report.write = lambda values: report.__dict__.update(values)
    return report


def test_allocator_failure_preserves_populated_provisional_draft_and_deduction_inputs(declaration):
    with pytest.raises(UserError, match='shared eCDF allocator'):
        declaration.action_prepare()
    outcome, tracker, attachments, repeat = native_working_draft(
        kind='annual_vat', calculated=False, annual_report=declaration)
    snapshot = json.loads(base64.b64decode(attachments.rows[0].datas))
    rows = {r['code']: r['current'] for r in snapshot['rows']}
    assert rows['002'] == '21000.00' and rows['771'] == '18500.00'
    assert rows['077'] == '3145.00' and rows['081'] == '714.00'
    assert {'103', '104', '105'} <= rows.keys()
    assert snapshot['native_calculation']['source_evidence'] == EVIDENCE
    assert snapshot['native_calculation']['ledger_sha256'] == hashlib.sha256(declaration.ledger_snapshot_json.encode()).hexdigest()
    assert snapshot['native_calculation']['choices'] == {}
    assert snapshot['blockers'] and not snapshot['filing_ready']
    assert outcome['working_calculation_succeeded'] and not outcome.get('version_id')
    assert len(attachments.rows) == 2 and '3145.00' not in tracker.result_json
    repeat(); assert len(attachments.rows) == 2
    # Evidence-backed adjustments are applied once for each independent view.
    assert declaration.working_draft_values()['fields']['077'] == '3145.00'
    assert json.loads(declaration.field_values_json) == BASE_FIELDS


def test_failed_calculation_does_not_export_previous_annual_fields(declaration):
    declaration.ledger_snapshot_json = False
    outcome, _, attachments, _ = native_working_draft(kind='annual_vat', calculated=False, annual_report=declaration)
    snapshot = json.loads(base64.b64decode(attachments.rows[0].datas))
    assert snapshot['rows'] == [] and not outcome['working_calculation_succeeded']


def test_missing_annual_draft_method_is_a_precise_gap_not_an_export_crash(declaration):
    declaration.working_draft_values = None
    outcome, _, attachments, _ = native_working_draft(kind='annual_vat', calculated=False, annual_report=declaration)
    snapshot = json.loads(base64.b64decode(attachments.rows[0].datas))
    assert snapshot['rows'] == [] and not outcome['working_calculation_succeeded']
    assert 'update the annual TVA addon' in snapshot['blockers'][-1]['reason']


@pytest.mark.parametrize('change,reason', [
    ('no_adjustment_source', 'external source evidence'), ('bad_adjustment', 'Unknown annual fields'),
    ('missing_tax', 'tax amount 702 required'), ('wrong_company', 'Select the declaration company'),
    ('bad_expense', 'Expense table rows'), ('bad_evidence', 'SHA-256 digests'),
])
def test_draft_preserves_input_controls_without_filing_credentials(declaration, change, reason):
    if change == 'no_adjustment_source': declaration.source_evidence_json = '[]'
    elif change == 'bad_adjustment': declaration.adjustment_fields_json = '{"9999":1}'
    elif change == 'missing_tax': declaration.field_values_json = '{"701":100}'
    elif change == 'wrong_company': declaration.env.company = object()
    elif change == 'bad_expense': declaration.expense_rows_json = '[{"411":"missing amounts"}]'
    elif change == 'bad_evidence': declaration.source_evidence_json = '[{"reference":"source","sha256":"invalid"}]'
    with pytest.raises((UserError, ValueError), match=reason): declaration.working_draft_values()


def test_partial_native_mapping_gaps_are_disclosed_with_supported_figures(declaration):
    declaration.exceptions_json = '[{"kind":"unmapped_account","line_id":42}]'
    result = declaration.working_draft_values()
    assert result['fields']['702'] == '3570.00'
    assert result['issues'][0]['line_id'] == 42
    assert result['completeness'] == 'unassessed' and not result['filing_ready']


@pytest.mark.parametrize('form', ['TVA_DECA', 'TVA_DECAS'])
def test_open_year_draft_uses_same_native_arithmetic_as_closed_year_filing(declaration, services, transport, form):
    annual = importlib.import_module('odoo.addons.l10n_lu_ecdf.services.annual_tva')
    declaration.form_type = form
    declaration.filing_regime = 'annual_only'
    if form == 'TVA_DECAS':
        declaration.field_values_json = '{"751":"100.00","752":"17.00"}'
        declaration.adjustment_fields_json = '{}'
    raw, _, _ = declaration._annual_field_inputs()
    if form == 'TVA_DECA':
        _, filing = annual.build_annual_tva_xml(**transport, year=2026, fields=raw,
            regime='annual_only', choices={'999':1}, as_of='2027-01-01')
    else:
        _, filing = annual.build_simplified_tva_xml(**transport, year=2026, fields=raw, as_of='2027-01-01')
    draft = declaration.working_draft_values()
    assert draft['fields'] and all(filing['fields'][key] == value for key, value in draft['fields'].items())
    assert draft['profile_sha256'] == filing['profile_sha256']
    assert draft['choices'] == {} and not draft['filing_ready']
    # Filing retains its closed-period/actual deposit-status controls.
    with pytest.raises(ValueError):
        if form == 'TVA_DECA':
            annual.build_annual_tva_xml(**transport, year=2026, fields=raw, regime='annual_only', as_of='2026-10-03')
        else:
            annual.build_simplified_tva_xml(**transport, year=2026, fields=raw, as_of='2026-10-03')


def test_expense_annex_arithmetic_and_descriptions_survive_in_provisional_metadata(declaration):
    declaration.expense_rows_json = '[{"411":"Source expense","412":"30.00","413":"5.09"}]'
    result = declaration.working_draft_values()
    assert result['expense_rows'] == [{'411':'Source expense','412':'30.00','413':'5.09'}]
    assert result['fields']['414'] == '30.00' and result['fields']['415'] == '5.09'


@pytest.mark.parametrize('periods', ['explicit_versions', 'snapshots'])
def test_simplified_draft_retains_separate_periodic_contract(declaration, periods):
    declaration.form_type = 'TVA_DECAS'
    declaration.filing_regime = 'annual_only'
    if periods == 'explicit_versions': declaration.periodic_version_ids = [object()]
    else: declaration.periodic_snapshots_json = '[{"period":1}]'
    with pytest.raises(ValueError, match='no standard annex/periodic'):
        declaration.working_draft_values()
