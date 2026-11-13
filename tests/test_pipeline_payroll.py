"""payroll story: documents results -> Odoo payroll cases, against an in-memory Odoo."""
from __future__ import annotations

import ast
import hashlib
import json
import re
from datetime import date
from pathlib import Path
from types import SimpleNamespace as NS
from typing import Any

import pytest

from eisledger.pipeline.story import StoryContext
from eisledger.pipeline.stories import payroll

ROOT = Path(__file__).resolve().parents[1]
SETUP = ROOT / 'odoo_addons/eisledger_lu_payroll/models/payroll_setup.py'


# ---------------------------------------------------------------- fake Odoo

def _match(record: dict[str, Any], domain: list[Any]) -> bool:
    def term(item):
        field, op, value = item
        actual = record.get(field)
        if isinstance(actual, list) and actual:
            actual = actual[0]
        if op == '=':
            return (actual or False) == value if value is False else actual == value
        if op == 'in':
            return actual in value
        if op == '<=':
            return actual is not False and actual is not None and str(actual) <= str(value)
        if op == '>=':
            return actual is not False and actual is not None and str(actual) >= str(value)
        raise AssertionError(op)

    def evaluate(items):
        head, rest = items[0], items[1:]
        if head == '|':
            left, rest = evaluate(rest)
            right, rest = evaluate(rest)
            return left or right, rest
        return term(head), rest

    items, result = list(domain), True
    while items:
        value, items = evaluate(items)
        result = result and value
    return result


class FakeOdoo:
    def __init__(self):
        self.tables: dict[str, dict[int, dict[str, Any]]] = {
            'hr.employee': {}, 'hr.contract': {}, 'account.journal': {}, 'account.account': {}}
        # A company whose payroll setup is complete; tests of the setup empty it.
        self.company = {'id': 1, 'lu_payroll_journal_id': [5, 'Payroll'], 'resource_calendar_id': [2, 'Std'],
                        'lu_accident_factor': 1.0, 'lu_accident_factor_document_id': [7, 'AAA notice'],
                        'lu_mde_class': '1', 'lu_mde_class_document_id': [8, 'MDE notice'],
                        **{field: [50 + i, 'account'] for i, field in enumerate(payroll.PAYROLL_ACCOUNT_FIELDS.values())}}
        self.next_id = 100
        self.calls: list[tuple[str, str, Any, Any]] = []
        self.messages: list[tuple[int, str]] = []
        self.inputs: dict[int, dict[str, Any]] = {}
        self.issues: dict[int, list[dict[str, Any]]] = {}   # employee -> issues on prepare
        self.outcomes: dict[int, str] = {}
        self.ensure_kwargs: dict[str, Any] = {}

    def add(self, model, **values):
        self.next_id += 1
        values['id'] = self.next_id
        self.tables[model][self.next_id] = values
        return self.next_id

    def execute_kw(self, model, method, args, kwargs=None):
        kwargs = kwargs or {}
        self.calls.append((model, method, args, kwargs))
        if model == 'res.company':
            if method == 'write':
                self.company.update(args[1])
                return True
            return [dict(self.company)]
        if model == 'hr.payroll.structure':
            return [3]
        if model == 'eisledger.lu.payroll.case':
            return getattr(self, 'case_' + method)(args, kwargs)
        if model == 'eisledger.authority.document':
            return getattr(self, 'evidence_' + method)(args, kwargs)
        if method == 'fields_get':
            return {'lu_employee_reference': {}} if model == 'hr.employee' else {}
        table = self.tables[model]
        if method == 'create':
            return self.add(model, **args[0])
        if method == 'write':
            for record_id in args[0]:
                table[record_id].update(args[1])
            return True
        if method == 'read':
            return [dict(table[i]) for i in args[0] if i in table]
        if method == 'search':
            return [i for i, r in table.items() if _match(r, args[0])][:kwargs.get('limit')]
        if method == 'search_read':
            rows = [dict(r) for r in table.values() if _match(r, args[0])]
            if model == 'hr.contract':
                for row in rows:
                    row['employee_id'] = [row['employee_id'], 'x']
                rows.sort(key=lambda r: (r['employee_id'][0], r['date_start'], r['id']))
            return rows[:kwargs.get('limit')]
        if method == 'message_post':
            self.messages.append((args[0][0], kwargs['body']))
            return 1
        raise AssertionError((model, method))

    # authority evidence (eisledger_authority_evidence authority_document.py)
    def evidence_ingest_document(self, args, kwargs):
        self.ingested = args[0]
        return 77

    def evidence_record_and_apply(self, args, kwargs):
        ids, model, values, record_ids = args
        if getattr(self, 'refuse_notice', False):
            raise RuntimeError('The accident-insurance factor must be an authority-issued value')
        assert (ids, model, record_ids) == ([77], 'res.company', [1])
        self.company.update(values)
        return {'model': model, 'ids': record_ids, 'evidence_ids': ids, 'operation': 'write'}

    # the payroll case adapter (payroll_setup.py / payroll_case.py)
    def case_ensure_period_cases(self, args, kwargs):
        start, end, message_id = args
        self.ensure_kwargs = dict(kwargs, message_id=message_id)
        employees = {c['employee_id'] for c in self.tables['hr.contract'].values()
                     if c['state'] in ('open', 'close') and c['date_start'] <= end
                     and (not c.get('date_end') or c['date_end'] >= start)}
        employees |= set(kwargs.get('employee_ids') or [])
        return {'run_id': 9, 'issues': [],
                'cases': [{'case_id': 1000 + e, 'employee_id': e} for e in sorted(employees)]}

    def case_record_period_inputs(self, args, kwargs):
        self.inputs[args[0][0]] = kwargs
        return {'case_id': args[0][0], 'payslip_id': 1, 'written': [i['code'] for i in kwargs['inputs']], 'issues': []}

    def case_prepare_maximally(self, args, kwargs):
        cases = []
        for case_id in args[0]:
            employee = case_id - 1000
            issues = self.issues.get(employee, [])
            cases.append({'case_id': case_id, 'outcome': self.outcomes.get(employee, 'finalized' if not issues else 'resumed'),
                          'payslip_id': 2000 + employee, 'issues': issues})
        return {'schema_version': 1, 'cases': cases}


def _issue(category, code, fact, request=None, details=None):
    return {'category': category, 'code': code, 'required_fact_or_document': fact,
            'client_email_request': request, 'technical_details': details or fact, 'blocks_finalization': True}


# ---------------------------------------------------------------- fixtures

@pytest.fixture
def setup(tmp_path):
    workspace = tmp_path / 'workspace'
    stored = workspace / 'inbox' / 'abc' / '01_timesheet.pdf'
    stored.parent.mkdir(parents=True)
    stored.write_bytes(b'timesheet bytes')
    digest = hashlib.sha256(b'timesheet bytes').hexdigest()
    job_dir = tmp_path / 'jobs' / 'j1'
    (job_dir / 'results').mkdir(parents=True)
    job = {'message': {'external_message_id': '<m1@test>', 'attachments': [
        {'filename': 'timesheet.pdf', 'stored_path': 'inbox/abc/01_timesheet.pdf', 'sha256': digest}]}}
    odoo = FakeOdoo()

    def context(people, month='2026-08', client=odoo, accounts=None, more=None):
        works = {'timesheet.pdf': {'month': month, 'people': people, 'accounts': accounts or {}}, **(more or {})}
        for name, work in works.items():
            (job_dir / 'results' / f'{name}.json').write_text(json.dumps(
                {'attachment': 'timesheet.pdf', 'kind': 'payroll',
                 'work': {k: v for k, v in work.items() if v is not None}, 'observations': []}))
        return StoryContext(job_dir=job_dir, workspace=workspace, job=job, client=client)

    return NS(odoo=odoo, context=context, digest=digest, job_dir=job_dir)


def _contract(odoo, employee, start='2025-01-01', end=False, name='Employment'):
    return odoo.add('hr.contract', employee_id=employee, date_start=start, date_end=end, state='open', name=name)


def _texts(outcome, audience=None):
    return [o.text for o in outcome.observations if audience in (None, o.audience)]


# ---------------------------------------------------------------- tests

def test_mock_mode_and_no_payroll_results_pass_with_nothing_to_do(setup, tmp_path):
    ctx = setup.context([], client=None)
    assert payroll.run(ctx).status == 'passes'
    empty = StoryContext(job_dir=tmp_path / 'none', workspace=tmp_path, job={}, client=setup.odoo)
    outcome = payroll.run(empty)
    assert outcome.status == 'passes' and not outcome.observations
    assert setup.odoo.calls == []


def test_known_employee_inputs_carry_path_and_sha_and_odoo_computes(setup):
    odoo = setup.odoo
    luc = odoo.add('hr.employee', name='Luc')
    _contract(odoo, luc)
    ctx = setup.context([{'employee_id': luc, 'paid_hours': '160', 'absences': [], 'inputs': [
        {'code': 'LU_OVERTIME_BASE', 'hours': '4', 'amount': '120.50',
         'source': {'file': 'timesheet.pdf', 'page': 2}}]}])

    outcome = payroll.run(ctx)

    assert outcome.status == 'passes'
    assert odoo.ensure_kwargs['message_id'] == '<m1@test>'
    sent = odoo.inputs[1000 + luc]
    assert sent['paid_hours'] == '160'
    assert sent['inputs'] == [{'code': 'LU_OVERTIME_BASE', 'name': 'LU_OVERTIME_BASE', 'amount': '120.50',
                               'hours': '4', 'evidence_reference': 'inbox/abc/01_timesheet.pdf p.2',
                               'evidence_sha256': setup.digest}]
    methods = [(m, f) for m, f, _a, _k in odoo.calls if m == payroll.CASE]
    assert methods == [(payroll.CASE, 'ensure_period_cases'), (payroll.CASE, 'record_period_inputs'),
                       (payroll.CASE, 'prepare_maximally')]
    assert any('computed and finalized in Odoo' in t for t in _texts(outcome, 'info'))
    # Nothing in the story computes pay: no amount appears that Odoo did not produce.
    assert not any(re.search(r'\d+\.\d\d', t) for t in _texts(outcome))


def test_issues_become_observations_by_audience(setup):
    odoo = setup.odoo
    luc = odoo.add('hr.employee', name='Luc')
    _contract(odoo, luc)
    odoo.issues[luc] = [
        _issue('client_document', 'electronic_tax_card_missing', 'Effective ACD electronic tax card',
               'Please send the current electronic tax card for this employee.'),
        _issue('agent_action', 'unsupported_partial_period', 'Official ACD daily withholding table ...'),
        _issue('agent_action', 'statutory_parameters_unconfirmed', 'Official CCSS / ACD statutory parameters'),
    ]
    outcome = payroll.run(setup.context([{'employee_id': luc, 'inputs': []}]))

    assert outcome.status == 'passes'
    assert _texts(outcome, 'client') == ['Please send the current electronic tax card for this employee.']
    review = ' '.join(_texts(outcome, 'review'))
    assert 'ACD daily withholding table' in review
    assert 'parameters' in review and 'unconfirmed' in review
    info = ' '.join(_texts(outcome, 'info'))
    assert 'daily withholding table' in info
    assert 'not confirmed yet' in info and '2026-08' in info
    assert all(o.item == 'Luc · 2026-08' for o in outcome.observations)


def test_new_employee_and_contract_are_created_with_evidence(setup):
    odoo = setup.odoo
    person = {'new': {'name': 'Ana Silva', 'date_start': '2026-08-01', 'hours_per_month': '173',
                      'wage': '3200.00', 'scheme': 'standard', 'minimum_wage_status': 'adult_qualified',
                      'ccss_matricule': '1990010112345', 'cannot': {}},
              'source': {'file': 'timesheet.pdf', 'page': 1}, 'inputs': []}

    outcome = payroll.run(setup.context([person]))
    again = payroll.run(setup.context([person]))

    employees = list(odoo.tables['hr.employee'].values())
    contracts = list(odoo.tables['hr.contract'].values())
    assert len(employees) == 1 and len(contracts) == 1   # idempotent
    employee, contract = employees[0], contracts[0]
    assert employee['lu_ccss_matricule'] == '1990010112345'
    assert employee['lu_identity_evidence_sha256'] == setup.digest
    assert contract['wage'] == '3200.00' and contract['lu_standard_monthly_hours'] == '173'
    assert contract['date_start'] == '2026-08-01' and contract['state'] == 'open'
    assert contract['lu_minimum_wage_status'] == 'adult_qualified'
    assert contract['lu_minimum_wage_status_confirmed'] is True
    assert contract['lu_payroll_evidence_reference'] == 'inbox/abc/01_timesheet.pdf p.1'
    assert contract['lu_payroll_evidence_sha256'] == setup.digest
    assert (contract['struct_id'], contract['journal_id']) == (3, 5)
    assert odoo.ensure_kwargs['employee_ids'] == [employee['id']]
    assert outcome.status == again.status == 'passes'


def test_new_person_with_a_missing_fact_is_kept_as_a_draft_and_only_the_gap_is_asked(setup):
    odoo = setup.odoo
    person = {'reference': 'EMP-C',
              'new': {'name': 'Ana Silva', 'date_start': '2026-08-01', 'hours_per_week': '40',
                      'scheme': 'standard', 'cannot': {'wage': 'not on the timesheet'}}, 'inputs': []}

    outcome = payroll.run(setup.context([person]))

    assert outcome.status == 'passes'   # an early exit for that person, not a blocked story
    (employee,), (contract,) = odoo.tables['hr.employee'].values(), odoo.tables['hr.contract'].values()
    assert employee['lu_employee_reference'] == 'EMP-C'
    assert contract['state'] == 'draft' and 'wage' not in contract   # nothing stands in for the wage
    assert contract['lu_standard_weekly_hours'] == '40' and contract['lu_employment_scheme'] == 'standard'
    assert _texts(outcome, 'client') == ['Please tell us the monthly wage of Ana Silva: the documents we have '
                                         'do not state it.']
    question = next(o for o in outcome.observations if o.audience == 'client')
    assert (question.about, question.fact) == ('Ana Silva', 'wage')
    assert not odoo.ensure_kwargs.get('employee_ids')   # a draft computes no payslip


def test_new_person_without_start_date_or_hours_is_asked_and_nothing_is_written(setup):
    odoo = setup.odoo
    person = {'new': {'name': 'Ana Silva', 'wage': '3200.00', 'scheme': 'standard', 'hours_per_month': '173',
                      'cannot': {'date_start': 'not on the timesheet'}}, 'inputs': []}

    outcome = payroll.run(setup.context([person]))

    assert outcome.status == 'passes'
    assert not odoo.tables['hr.employee'] and not odoo.tables['hr.contract']
    assert any('start date (not on the timesheet)' in t for t in _texts(outcome, 'client'))


def test_a_person_named_by_two_attachments_is_asked_once(setup):
    person = {'new': {'name': 'Ana Silva', 'date_start': '2026-08-01', 'hours_per_month': '173',
                      'scheme': 'standard', 'cannot': {'wage': 'not on the timesheet'}}, 'inputs': []}

    outcome = payroll.run(setup.context([person, dict(person)]))

    asked = [t for t in _texts(outcome, 'client') if 'monthly wage' in t]
    assert len(asked) == 1 and len(setup.odoo.tables['hr.contract']) == 1


ANA = {'name': 'Ana Silva', 'date_start': '2026-08-01', 'hours_per_month': '173', 'wage': '3200.00',
       'scheme': 'standard', 'minimum_wage_status': 'adult_qualified'}


@pytest.mark.parametrize('scheme', [None, 'full_time'])
def test_a_missing_or_unknown_scheme_is_asked_never_entered_as_standard(setup, scheme):
    new = {**ANA, 'scheme': scheme}
    outcome = payroll.run(setup.context([{'new': new, 'inputs': []}]))
    (contract,) = setup.odoo.tables['hr.contract'].values()
    assert contract['state'] == 'draft' and contract['lu_employment_scheme'] is False
    assert _texts(outcome, 'client') == ['Please tell us the employment scheme of Ana Silva: the documents we '
                                         'have do not state it.']


def test_weekly_hours_go_to_odoo_as_printed_and_the_story_converts_nothing(setup):
    new = {k: v for k, v in ANA.items() if k != 'hours_per_month'} | {'hours_per_week': '40'}
    outcome = payroll.run(setup.context([{'new': new, 'inputs': []}]))
    contract = next(iter(setup.odoo.tables['hr.contract'].values()))
    assert contract['lu_standard_weekly_hours'] == '40' and 'lu_standard_monthly_hours' not in contract
    assert not _texts(outcome, 'client')


def test_hours_printed_both_ways_that_odoo_finds_disagreeing_are_asked(setup):
    odoo = setup.odoo
    create = odoo.add
    odoo.add = lambda model, **values: create(model, **values, **(
        {'lu_hours_disagree': True} if model == 'hr.contract' else {}))
    outcome = payroll.run(setup.context([{'new': {**ANA, 'hours_per_week': '20'}, 'inputs': []}]))
    contract = next(iter(odoo.tables['hr.contract'].values()))
    assert (contract['lu_standard_weekly_hours'], contract['lu_standard_monthly_hours']) == ('20', '173')
    assert any('20 hours a week and 173 hours a month' in t for t in _texts(outcome, 'client'))


def test_a_contract_sets_up_the_person_and_opens_no_month(setup):
    odoo = setup.odoo
    outcome = payroll.run(setup.context([{'new': ANA}], month=None))
    assert outcome.status == 'passes' and outcome.detail == {'months': []}
    assert len(odoo.tables['hr.employee']) == 1 and len(odoo.tables['hr.contract']) == 1
    assert not [call for call in odoo.calls if call[0] == payroll.CASE]


def test_one_person_is_merged_across_contract_and_tax_card(setup):
    odoo = setup.odoo
    card = {'new': {'name': 'ana  SILVA', 'ccss_matricule': '1990010112345', 'tax_card': 'class 1',
                    'cannot': {'wage': 'a tax card', 'hours': 'a tax card', 'date_start': 'a tax card',
                               'scheme': 'a tax card', 'minimum_wage_status': 'a tax card'}}}
    outcome = payroll.run(setup.context([{'new': ANA}], month=None,
                                        more={'tax-card.pdf': {'people': [card], 'accounts': {}}}))
    assert len(odoo.tables['hr.employee']) == 1 and len(odoo.tables['hr.contract']) == 1
    assert next(iter(odoo.tables['hr.employee'].values()))['lu_ccss_matricule'] == '1990010112345'
    assert not _texts(outcome, 'client')


def test_the_same_figure_printed_two_ways_is_not_a_disagreement(setup):
    outcome = payroll.run(setup.context([{'new': ANA}], month=None, more={
        'copy.pdf': {'people': [{'new': {**ANA, 'wage': '3200', 'hours_per_month': '173.0'}}], 'accounts': {}}}))
    assert len(setup.odoo.tables['hr.contract']) == 1 and not _texts(outcome, 'client')


def test_two_documents_disagreeing_on_a_fact_are_asked_and_none_is_chosen(setup):
    odoo = setup.odoo
    outcome = payroll.run(setup.context([{'new': ANA}], month=None, more={
        'amendment.pdf': {'people': [{'new': {**ANA, 'wage': '3400.00'}}], 'accounts': {}}}))
    assert not odoo.tables['hr.employee'] and not odoo.tables['hr.contract']
    assert any('monthly wage 3200.00 or 3400.00' in t for t in _texts(outcome, 'client'))


# ---------------------------------------------------------------- setup: journal + six accounts

LEAVES = {'gross_salary_expense': '6211', 'employer_contribution_expense': '6231', 'net_salary_payable': '4711',
          'wage_withholding_payable': '4612', 'social_security_payable': '4621', 'benefit_clearing': '4718'}


def _empty_setup(odoo):
    odoo.company.update(lu_payroll_journal_id=False, **{f: False for f in payroll.PAYROLL_ACCOUNT_FIELDS.values()})
    for leaf, kind in [('6211', 'expense'), ('6231', 'expense'), ('4711', 'liability_current'),
                       ('4612', 'liability_current'), ('4621', 'liability_payable')]:
        odoo.add('account.account', code=leaf + '00', name=leaf, account_type=kind, deprecated=False,
                 lu_pcn_code=False, lu_default_pcn_code=False)


def test_the_journal_is_created_and_the_six_accounts_filled_from_the_results(setup):
    odoo = setup.odoo
    _empty_setup(odoo)
    luc = odoo.add('hr.employee', name='Luc')
    _contract(odoo, luc)

    outcome = payroll.run(setup.context([{'employee_id': luc, 'inputs': []}], accounts=LEAVES))

    assert outcome.status == 'passes'
    journal = odoo.tables['account.journal'][odoo.company['lu_payroll_journal_id']]
    assert (journal['type'], journal['code'], journal['company_id']) == ('general', 'PAY', 1)
    by_code = {a['code']: a for a in odoo.tables['account.account'].values()}
    for kind, field in payroll.PAYROLL_ACCOUNT_FIELDS.items():
        assert odoo.tables['account.account'][odoo.company[field]]['code'].startswith(LEAVES[kind])
    # The one leaf without an account gets one, of a kind Odoo accepts for it.
    assert by_code['471800']['account_type'] == 'liability_current'
    # A second run changes nothing that is set.
    before = dict(odoo.company)
    payroll.run(setup.context([{'employee_id': luc, 'inputs': []}], accounts={**LEAVES, 'net_salary_payable': '4712'}))
    assert odoo.company == before


def test_results_naming_different_leaves_choose_none(setup):
    odoo = setup.odoo
    _empty_setup(odoo)
    outcome = payroll.run(setup.context([{'new': ANA}], month=None, accounts=LEAVES, more={
        'other.pdf': {'people': [{'new': ANA}], 'accounts': {**LEAVES, 'net_salary_payable': '4712'}}}))
    assert odoo.company['lu_net_salary_payable_account_id'] is False
    assert odoo.company['lu_salary_expense_account_id']
    assert any('different PCN leaves for the net salary payable' in t for t in _texts(outcome, 'review'))


def test_an_account_of_a_kind_odoo_refuses_is_not_set(setup):
    odoo = setup.odoo
    _empty_setup(odoo)
    odoo.add('account.account', code='621900', name='x', account_type='asset_current', deprecated=False,
             lu_pcn_code=False, lu_default_pcn_code=False)
    outcome = payroll.run(setup.context([{'new': ANA}], month=None, accounts={**LEAVES, 'gross_salary_expense': '6219'}))
    assert odoo.company['lu_salary_expense_account_id'] is False
    assert any('does not accept as the gross salary expense' in t for t in _texts(outcome, 'review'))


def test_unknown_minimum_wage_status_still_gets_a_draft_contract(setup):
    odoo = setup.odoo
    person = {'new': {'name': 'Ana', 'date_start': '2026-08-01', 'hours_per_month': '173', 'wage': '3200.00',
                      'scheme': 'standard', 'cannot': {'minimum_wage_status': 'not shown'}}, 'inputs': []}
    payroll.run(setup.context([person]))
    contract = next(iter(odoo.tables['hr.contract'].values()))
    assert contract['lu_minimum_wage_status'] == 'unknown'
    assert 'lu_minimum_wage_status_confirmed' not in contract


def test_older_overlapping_contract_is_closed_the_day_before_the_newer(setup):
    odoo = setup.odoo
    luc = odoo.add('hr.employee', name='Luc')
    old = _contract(odoo, luc, '2025-01-01', name='First contract')
    new = _contract(odoo, luc, '2026-08-01', name='Renewal')
    change = {'renewal_date': '2026-08-01', 'source': {'file': 'timesheet.pdf', 'page': 3}}

    outcome = payroll.run(setup.context([{'employee_id': luc, 'contract_change': change, 'inputs': []}]))

    assert odoo.tables['hr.contract'][old]['date_end'] == '2026-07-31'
    assert not odoo.tables['hr.contract'][new]['date_end']
    body = dict(odoo.messages)[old]
    assert 'inbox/abc/01_timesheet.pdf p.3' in body and setup.digest in body
    info = ' '.join(_texts(outcome, 'info'))
    assert 'First contract' in info and '2026-07-31' in info
    assert outcome.status == 'passes'


def test_documents_showing_parallel_jobs_keep_both_contracts(setup):
    odoo = setup.odoo
    luc = odoo.add('hr.employee', name='Luc')
    old = _contract(odoo, luc, '2025-01-01')
    _contract(odoo, luc, '2026-08-01')
    change = {'date_start': '2026-08-01', 'parallel': True, 'source': {'file': 'timesheet.pdf', 'page': 3}}

    outcome = payroll.run(setup.context([{'employee_id': luc, 'contract_change': change, 'inputs': []}]))

    assert not odoo.tables['hr.contract'][old]['date_end']
    assert any('parallel' in t for t in _texts(outcome, 'review'))


def test_documented_end_date_is_written_with_evidence(setup):
    odoo = setup.odoo
    luc = odoo.add('hr.employee', name='Luc')
    contract = _contract(odoo, luc)
    change = {'date_end': '2026-08-15', 'source': {'file': 'timesheet.pdf', 'page': 1}}
    payroll.run(setup.context([{'employee_id': luc, 'contract_change': change, 'inputs': []}]))
    assert odoo.tables['hr.contract'][contract]['date_end'] == '2026-08-15'
    assert setup.digest in dict(odoo.messages)[contract]


def test_a_code_given_twice_is_not_entered_or_summed(setup):
    odoo = setup.odoo
    luc = odoo.add('hr.employee', name='Luc')
    _contract(odoo, luc)
    inputs = [{'code': 'LU_GRATUITY', 'amount': '100.00', 'source': {'file': 'timesheet.pdf', 'page': 1}},
              {'code': 'LU_GRATUITY', 'amount': '50.00', 'source': {'file': 'timesheet.pdf', 'page': 2}},
              {'code': 'LU_BENEFIT', 'amount': '30.00', 'source': {'file': 'timesheet.pdf', 'page': 2}}]
    outcome = payroll.run(setup.context([{'employee_id': luc, 'inputs': inputs}]))
    assert [i['code'] for i in odoo.inputs[1000 + luc]['inputs']] == ['LU_BENEFIT']
    assert any('LU_GRATUITY is given twice' in t for t in _texts(outcome, 'review'))


def test_tax_card_already_sent_is_not_asked_again(setup):
    odoo = setup.odoo
    odoo.issues = {}
    person = {'new': {'name': 'Ana', 'date_start': '2026-08-01', 'hours_per_month': '173', 'wage': '3200.00',
                      'scheme': 'standard', 'minimum_wage_status': 'adult_qualified', 'tax_card': {'class': '1'},
                      'cannot': {}}, 'inputs': []}
    original = odoo.case_prepare_maximally

    def prepare(args, kwargs):
        result = original(args, kwargs)
        for row in result['cases']:
            row['issues'] = [_issue('client_document', 'electronic_tax_card_missing', 'Effective tax card',
                                    'Please send the current electronic tax card for this employee.')]
        return result

    odoo.case_prepare_maximally = prepare
    outcome = payroll.run(setup.context([person]))
    assert not any('tax card' in t for t in _texts(outcome, 'client'))
    assert any('tax card was received' in t for t in _texts(outcome, 'review'))


def test_open_contract_without_payslip_or_issue_fails(setup):
    odoo = setup.odoo
    luc = odoo.add('hr.employee', name='Luc')
    _contract(odoo, luc)
    odoo.case_prepare_maximally = lambda args, kwargs: {'cases': [
        {'case_id': c, 'outcome': 'failed', 'payslip_id': None, 'issues': []} for c in args[0]]}
    outcome = payroll.run(setup.context([{'employee_id': luc, 'inputs': []}]))
    assert outcome.status == 'failed'
    assert 'Luc · 2026-08' in outcome.reason


def test_no_batch_blocks_with_the_setup_issue(setup):
    odoo = setup.odoo
    luc = odoo.add('hr.employee', name='Luc')
    _contract(odoo, luc)
    odoo.case_ensure_period_cases = lambda args, kwargs: {'run_id': None, 'cases': [], 'issues': [
        {'category': 'agent_action', 'code': 'payroll_journal_configuration',
         'detail': 'Configure the company payroll general journal.', 'employee_id': None}]}
    outcome = payroll.run(setup.context([{'employee_id': luc, 'inputs': []}]))
    assert outcome.status == 'blocked'
    assert any('payroll_journal_configuration' in t for t in _texts(outcome, 'review'))


# ---------------------------------------------------------------- addon: record_period_inputs

def _method(name, namespace):
    tree = ast.parse(SETUP.read_text())
    target = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'PayrollSetup')
    function = next(n for n in target.body if isinstance(n, ast.FunctionDef) and n.name == name)
    function.decorator_list = []
    exec(compile(ast.Module(body=[function], type_ignores=[]), str(SETUP), 'exec'), namespace)
    return namespace[name]


class _Lines(list):
    def filtered(self, predicate):
        return _Lines(line for line in self if predicate(line))

    def __getitem__(self, item):
        result = super().__getitem__(item)
        return _Lines(result) if isinstance(item, slice) else result

    def write(self, values):
        for line in self:
            line.write(values)


class _Line(NS):
    def write(self, values):
        self.__dict__.update(values)


def test_record_period_inputs_writes_lines_and_returns_unwritable_ones():
    from decimal import Decimal, InvalidOperation
    namespace = {'Decimal': Decimal, 'InvalidOperation': InvalidOperation,
                 'UserError': RuntimeError, 'ValidationError': ValueError,
                 'Command': NS(create=lambda values: ('create', values)),
                 '_lu_input_rules': lambda: ({'LU_GRATUITY': (), 'LU_OVERTIME_BASE': (), 'LU_NET': ()},
                                             {'LU_NET': ()}, re.compile(r'^[a-f0-9]{64}$'))}
    record = _method('record_period_inputs', namespace)
    decimal = _method('_period_input_decimal', {'Decimal': Decimal, 'InvalidOperation': InvalidOperation})
    existing = _Line(code='LU_GRATUITY', amount=1.0)
    writes = []
    slip = NS(id=7, contract_id=NS(id=3), input_line_ids=_Lines([existing]),
              write=lambda values: writes.append(values))
    case = NS(id=1, ensure_one=lambda: None, _period_inputs_payslip=lambda: slip,
              _period_input_decimal=lambda value: decimal(None, value))
    digest = 'a' * 64

    result = record(case, paid_hours='160.5', inputs=[
        {'code': 'LU_GRATUITY', 'amount': '250.00', 'evidence_reference': 'f p.1', 'evidence_sha256': digest},
        {'code': 'LU_OVERTIME_BASE', 'amount': '80', 'hours': '4', 'evidence_reference': 'f p.2',
         'evidence_sha256': digest},
        {'code': 'LU_NET', 'amount': '1'},
        {'code': 'LU_OVERTIME_BASE', 'amount': '1'},
        {'code': 'LU_GRATUITY', 'amount': 'abc'},
    ])

    assert result['written'] == ['LU_GRATUITY', 'LU_OVERTIME_BASE']
    assert result['paid_hours'] == '160.5'
    assert [i['code'] for i in result['issues']] == ['input_code_unsupported', 'input_code_duplicate',
                                                      'input_code_duplicate']
    assert existing.amount == 250.0 and existing.lu_evidence_sha256 == digest
    assert writes[0] == {'lu_paid_hours': 160.5}
    created = writes[1]['input_line_ids'][0][1]
    assert created['code'] == 'LU_OVERTIME_BASE' and created['contract_id'] == 3
    assert created['lu_component_hours'] == 4.0 and created['lu_evidence_reference'] == 'f p.2'


def test_record_period_inputs_reports_a_finalized_payslip_instead_of_writing():
    namespace = {'UserError': RuntimeError, 'ValidationError': ValueError,
                 '_lu_input_rules': lambda: ({}, {}, re.compile('x'))}
    record = _method('record_period_inputs', namespace)

    def finalized():
        raise ValueError('The payslip is finalized; month inputs change only through a correction.')

    case = NS(id=1, ensure_one=lambda: None, _period_inputs_payslip=finalized)
    result = record(case, paid_hours='1', inputs=[{'code': 'LU_GRATUITY'}])
    assert result['payslip_id'] is None and result['written'] == []
    assert 'finalized' in result['issues'][0]['detail']


def test_engine_flags_unconfirmed_parameters_and_checks_true_overlap_only():
    engine = (ROOT / 'odoo_addons/eisledger_lu_payroll/models/lu_engine.py').read_text()
    assert '"statutory_parameters_unconfirmed"' in engine
    assert 'if not parameters_confirmed(self.date_to):' in engine
    assert 'overlap_from = max(self.date_from, self.contract_id.date_start)' in engine
    case = (ROOT / 'odoo_addons/eisledger_lu_payroll/models/payroll_case.py').read_text()
    assert 'Official ACD daily withholding table' in case


# ---------------------------------------------------------------- reply findings (map: "reply findings fixed")

def _notices_missing(odoo, *kinds):
    for kind in kinds or ('lu_accident_factor', 'lu_mde_class'):
        odoo.company.update({kind: False, f'{kind}_document_id': False})


def test_missing_employer_notices_are_asked_once_and_no_payslip_is_attempted(setup):
    odoo = setup.odoo
    luc = odoo.add('hr.employee', name='Luc')
    _contract(odoo, luc)
    _notices_missing(odoo)
    more = {'timesheet-2.pdf': {'month': '2026-09', 'people': [{'employee_id': luc}], 'accounts': {}}}

    outcome = payroll.run(setup.context([{'employee_id': luc, 'inputs': []}], more=more))

    assert outcome.status == 'passes'
    client = [o for o in outcome.observations if o.audience == 'client']
    assert len(client) == 1 and (client[0].item, client[0].about, client[0].fact) == ('payroll setup', 'company', 'document')
    assert 'Accident Insurance Association (AAA)' in client[0].text and 'Mutualité des employeurs' in client[0].text
    assert client[0].text.endswith('Please send both.')
    assert not _texts(outcome, 'review')
    assert sorted(_texts(outcome, 'info')) == [
        'The payslips for 2026-08 are not computed yet: they wait for these notices.',
        'The payslips for 2026-09 are not computed yet: they wait for these notices.']
    assert not any(call[0] == 'eisledger.lu.payroll.case' for call in odoo.calls)
    assert outcome.detail['months'][0] == {'month': '2026-08', 'cases': [],
                                           'waiting': ['accident_factor', 'mde_class']}


def test_a_notice_in_the_mail_is_recorded_with_its_value_and_payslips_compute(setup):
    odoo = setup.odoo
    luc = odoo.add('hr.employee', name='Luc')
    _contract(odoo, luc)
    _notices_missing(odoo, 'lu_accident_factor')
    notice = {'people': [], 'employer_notice': {'authority': 'aaa', 'accident_factor': '1.10',
                                                'source': {'file': 'timesheet.pdf', 'page': 1}}}

    outcome = payroll.run(setup.context([{'employee_id': luc, 'inputs': []}], more={'notice.pdf': notice}))

    assert outcome.status == 'passes' and not _texts(outcome, 'client')
    assert odoo.company['lu_accident_factor'] == '1.10' and odoo.company['lu_accident_factor_document_id'] == 77
    assert odoo.ingested['authority'] == 'aaa' and odoo.ingested['document_type'] == 'accident_factor_notice'
    assert odoo.ingested['source_sha256'] == setup.digest and odoo.ingested['source_message_id'] == '<m1@test>'
    assert odoo.ingested['archive_path'] == 'archive/payroll_social/undated/timesheet.pdf'
    archived = setup.job_dir.parents[1] / 'workspace' / odoo.ingested['archive_path']
    assert hashlib.sha256(archived.read_bytes()).hexdigest() == setup.digest
    assert odoo.ingested['facts'] == [{'fact_key': 'accident_factor', 'value_type': 'decimal',
                                       'value_decimal': '1.10', 'source_locator': 'p.1'}]
    assert any('computed and finalized' in t for t in _texts(outcome, 'info'))


def test_a_notice_value_odoo_refuses_is_not_written_and_the_notice_is_still_asked(setup):
    odoo = setup.odoo
    luc = odoo.add('hr.employee', name='Luc')
    _contract(odoo, luc)
    _notices_missing(odoo, 'lu_accident_factor')
    odoo.refuse_notice = True
    notice = {'people': [], 'employer_notice': {'authority': 'aaa', 'accident_factor': '1.20',
                                                'source': {'file': 'timesheet.pdf', 'page': 1}}}

    outcome = payroll.run(setup.context([{'employee_id': luc, 'inputs': []}], more={'notice.pdf': notice}))

    assert not odoo.company['lu_accident_factor']
    assert any('Odoo did not accept the accident-insurance factor 1.20' in t for t in _texts(outcome, 'review'))
    (question,) = _texts(outcome, 'client')
    assert question.endswith('bonus-malus factor. Please send it.')


def test_the_engine_issue_for_a_missing_notice_reaches_the_client_once(setup):
    odoo = setup.odoo
    luc = odoo.add('hr.employee', name='Luc')
    ana = odoo.add('hr.employee', name='Ana')
    _contract(odoo, luc), _contract(odoo, ana)
    issue = _issue('client_document', 'employer_notice_missing', 'notices', 'To compute your payslips we need …')
    odoo.issues = {luc: [issue], ana: [issue]}

    outcome = payroll.run(setup.context([{'employee_id': luc}, {'employee_id': ana}]))

    assert [(o.item, o.text) for o in outcome.observations if o.audience == 'client'] == [
        ('payroll setup', 'To compute your payslips we need …')]


def test_a_register_naming_people_by_reference_finds_them_by_code(setup):
    odoo = setup.odoo
    alice = odoo.add('hr.employee', name='Alice Weber', lu_employee_reference='EMP-A')
    _contract(odoo, alice)

    outcome = payroll.run(setup.context([{'reference': 'EMP-A', 'paid_hours': '160'}]))

    assert outcome.status == 'passes' and not _texts(outcome, 'client')
    assert odoo.inputs[1000 + alice]['paid_hours'] == '160'


def test_an_unknown_reference_is_asked_once_per_mail_and_nothing_is_entered(setup):
    odoo = setup.odoo
    alice = odoo.add('hr.employee', name='Alice Weber', lu_employee_reference='EMP-A')
    _contract(odoo, alice)
    more = {'timesheet-2.pdf': {'month': '2026-09', 'people': [{'reference': 'EMP-C'}], 'accounts': {}}}

    outcome = payroll.run(setup.context([{'reference': 'EMP-C'}, {'employee_id': alice}], more=more))

    assert _texts(outcome, 'client') == ['Which employee is EMP-C? We have Alice Weber (EMP-A) on file.']
    assert len(odoo.tables['hr.employee']) == 1


def test_the_reference_a_contract_prints_is_kept_on_the_employee(setup):
    odoo = setup.odoo
    person = {'reference': 'EMP-B', 'new': dict(ANA)}
    more = {'timesheet-2.pdf': {'month': '2026-09', 'people': [{'reference': 'EMP-B', 'paid_hours': '100'}],
                                'accounts': {}}}

    outcome = payroll.run(setup.context([person], more=more))

    (employee,) = odoo.tables['hr.employee'].values()
    assert employee['lu_employee_reference'] == 'EMP-B'
    assert odoo.inputs[1000 + employee['id']]['paid_hours'] == '100' and not _texts(outcome, 'client')


def test_a_later_document_completes_the_draft_and_opens_it(setup):
    odoo = setup.odoo
    first = payroll.run(setup.context([{'new': {**ANA, 'scheme': None}}], month=None))
    (contract,) = odoo.tables['hr.contract'].values()
    employee = contract['employee_id']
    assert contract['state'] == 'draft'

    # a mail that states nothing new: the same one question
    again = payroll.run(setup.context([{'employee_id': employee, 'facts': {'tax_card': {'class': '1'}}}], month=None))
    assert _texts(again, 'client') == _texts(first, 'client') == [
        'Please tell us the employment scheme of Ana Silva: the documents we have do not state it.']
    assert contract['state'] == 'draft'

    done = payroll.run(setup.context([{'employee_id': employee, 'facts': {'scheme': 'standard'}}], month=None))
    assert not _texts(done, 'client')
    assert (contract['state'], contract['lu_employment_scheme']) == ('open', 'standard')
    assert any('is now complete and runs' in t for t in _texts(done, 'info'))
