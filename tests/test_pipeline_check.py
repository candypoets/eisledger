import copy
import json

import pytest

from eisledger.pipeline import check
from eisledger.pipeline.check import check_story, page_count


def make_pdf(pages):
    """A minimal valid PDF with `pages` blank pages."""
    objects = ['<< /Type /Catalog /Pages 2 0 R >>',
               '<< /Type /Pages /Kids [' + ' '.join(f'{3 + i} 0 R' for i in range(pages)) + f'] /Count {pages} >>']
    objects += ['<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] >>'] * pages
    out, offsets = b'%PDF-1.4\n', []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f'{number} 0 obj\n{body}\nendobj\n'.encode()
    xref = len(out)
    out += f'xref\n0 {len(objects) + 1}\n0000000000 65535 f \n'.encode()
    out += b''.join(f'{o:010d} 00000 n \n'.encode() for o in offsets)
    out += f'trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n'.encode()
    return out


ATTACHMENTS = {'weber-2026-114.pdf': 1, 'bank-march.pdf': 2, 'timesheet-march.xlsx': None, 'flyer.pdf': 1}

INVOICE = {
    'attachment': 'weber-2026-114.pdf', 'kind': 'invoice',
    'work': {'direction': 'purchase', 'number': '2026-114', 'date': '2026-03-02',
             'partner': {'name': 'Garage Weber Sàrl', 'vat': 'LU12345678'}, 'currency': 'EUR', 'total': '1171.00',
             'lines': [{'description': 'Brake repair', 'pcn': '61223', 'tax_id': 23, 'amount': '1000.86',
                        'source': {'file': 'weber-2026-114.pdf', 'page': 1}}],
             'source': {'file': 'weber-2026-114.pdf', 'page': 1}},
    'observations': [{'audience': 'info', 'item': 'weber-2026-114.pdf', 'text': 'Purchase invoice of 1,171.00 EUR',
                      'source': 'weber-2026-114.pdf p.1'}],
}
BANK = {
    'attachment': 'bank-march.pdf', 'kind': 'bank_statement',
    'work': {'iban': 'LU280019400644750000', 'currency': 'EUR', 'pages': [
        {'page': 1, 'opening': '10000.00', 'closing': '12400.00',
         'lines': [{'date': '2026-03-03', 'amount': '2400.00', 'label': 'Client payment', 'nature': 'invoice_payment'}]},
        {'page': 2, 'opening': '12400.00', 'closing': '9184.20',
         'lines': [{'date': '2026-03-14', 'amount': '-1171.00', 'label': 'VIR GARAGE WEBER FACT 2026114',
                    'nature': 'invoice_payment'},
                   {'date': '2026-03-28', 'amount': '-2044.80', 'label': 'Salaries', 'nature': 'salary'}]}]},
    'observations': [],
}
PAYROLL = {
    'attachment': 'timesheet-march.xlsx', 'kind': 'payroll',
    'work': {'month': '2026-03', 'accounts': {
        'gross_salary_expense': '6211', 'employer_contribution_expense': '6231', 'net_salary_payable': '4711',
        'wage_withholding_payable': '4612', 'social_security_payable': '4621', 'benefit_clearing': '4718'},
        'people': [
        {'employee_id': 7, 'paid_hours': '160.00',
         'absences': [{'kind': 'sick', 'first_day': '2026-03-09', 'last_day': '2026-03-10',
                       'source': {'file': 'timesheet-march.xlsx', 'page': 1}}],
         'inputs': [{'code': 'LU_OVERTIME_BASE', 'hours': '10', 'source': {'file': 'mail', 'page': 1}},
                    {'code': 'LU_BENEFIT', 'amount': '50.00', 'source': {'file': 'timesheet-march.xlsx', 'page': 1}}]},
        {'new': {'name': 'Ana Silva', 'date_start': '2026-03-16', 'hours_per_month': '173.33', 'wage': '2800.00',
                 'scheme': 'standard', 'cannot': {'minimum_wage_status': 'not shown on the timesheet'}},
         'contract_change': {'date_end': '2026-09-15', 'source': {'file': 'timesheet-march.xlsx', 'page': 1}}}]},
    'observations': [],
}
OTHER = {'attachment': 'flyer.pdf', 'kind': 'other', 'work': {'reason': 'irrelevant'}, 'observations': []}
LISTS = {
    'pcn_leaves': {'year': 2026, 'leaves': ['61223', '61221', '70210', '6211', '6231', '4711', '4612', '4621', '4718', '61333', '7552']},
    'taxes': [{'id': 23, 'name': '17% purchase', 'type_tax_use': 'purchase'},
              {'id': 24, 'name': '17% sale', 'type_tax_use': 'sale'}],
    'posted': [{'number': '2026-099', 'partner': 'Garage Weber Sàrl'}, 'INV/2026/0001'],
    'contracts': [{'employee_id': 7, 'name': 'Luc Hoffmann', 'contract_id': 11, 'date_start': '2024-01-01'}],
    'input_codes': [{'code': 'LU_OVERTIME_BASE', 'time': True}, {'code': 'LU_BENEFIT'}],
}
COMPANY = {
    'facts': {
        'name': {'value': 'Example Sàrl', 'evidence': 'STATEC filing L250012345'},
        'rcs': {'value': 'B123456', 'evidence': 'STATEC filing L250012345'},
        'vat': {'value': 'LU12345678', 'evidence': 'weber-2026-114.pdf p.1'},
        'vat_regime': {'value': 'quarterly', 'evidence': {'file': 'mail', 'page': 1}},
        'managers': {'value': ['Marie Muller'], 'evidence': 'flyer.pdf p.1'},
        'company_size': {'value': 'small', 'evidence': 'STATEC filing L250012345'},
    },
    'cannot': {'fiscal_year': {'reason': 'not in any source', 'looked': ['STATEC', 'mail body', 'attachments']}},
    'conflicts': [],
}
REPLY = {'language': 'en', 'requests': [], 'left_out': [], 'subject': 'Your March accounting',
         'body': 'Hello,\n\nWe recorded the invoice from Garage Weber (1,171.00 EUR).\n\n'
                 'Please send the contract for timesheet-march.xlsx.\n\nKind regards'}


@pytest.fixture
def job(tmp_path):
    workspace = tmp_path / 'workspace'
    inbox = workspace / 'inbox' / 'abc'
    inbox.mkdir(parents=True)
    attachments = []
    for index, (name, pages) in enumerate(ATTACHMENTS.items(), start=1):
        stored = inbox / f'{index:02d}_{name}'
        stored.write_bytes(make_pdf(pages) if pages else b'PK\x03\x04 spreadsheet')
        attachments.append({'filename': name, 'stored_path': str(stored.relative_to(workspace)),
                            'content_type': 'application/pdf', 'size': 1, 'sha256': '0' * 64})
    job_dir = tmp_path / 'jobs' / 'j-1'
    (job_dir / 'results').mkdir(parents=True)
    (job_dir / 'lists').mkdir()
    (job_dir / 'job.json').write_text(json.dumps({
        'id': 'j-1', 'workspace': str(workspace), 'tenant': {'reply_language': 'en'},
        'message': {'body': 'Here is March.', 'attachments': attachments}}))
    for name, data in LISTS.items():
        (job_dir / 'lists' / f'{name}.json').write_text(json.dumps(data))
    for data in (INVOICE, BANK, PAYROLL, OTHER):
        write(job_dir, data['attachment'], data)
    return job_dir


def write(job_dir, name, data):
    path = job_dir / 'results' / f'{name}.json'
    path.write_text(data if isinstance(data, str) else json.dumps(data))


def edited(base, edit):
    data = copy.deepcopy(base)
    edit(data)
    return data


def problems(job_dir, story, attachment=None):
    report = check_story(story, job_dir, attachment)
    return [f['check'] for f in report.failures]


def assert_fails(job_dir, data, needle):
    write(job_dir, data['attachment'], data)
    found = problems(job_dir, 'documents', data['attachment'])
    assert any(needle in p for p in found), found


# ---- the whole story -------------------------------------------------------------

def test_every_fixture_passes(job):
    report = check_story('documents', job)
    assert report.ok, report.failures
    assert report.accepted == list(ATTACHMENTS)


def test_page_count_reads_the_pdf(tmp_path):
    path = tmp_path / 'three.pdf'
    path.write_bytes(make_pdf(3))
    assert page_count(path) == 3
    assert page_count(tmp_path / 'missing.pdf') is None
    sheet = tmp_path / 'sheet.xlsx'
    sheet.write_bytes(b'PK')
    assert page_count(sheet) == 1


def test_page_count_without_pdfinfo(tmp_path, monkeypatch):
    path = tmp_path / 'two.pdf'
    path.write_bytes(make_pdf(2))
    monkeypatch.setenv('PATH', str(tmp_path))   # no pdfinfo: the page objects are counted
    assert page_count(path) == 2


def test_unknown_story_and_code_story_are_errors(job):
    with pytest.raises(ValueError, match='not a story'):
        check_story('classify', job)
    with pytest.raises(ValueError, match='code story'):
        check_story('post', job)
    with pytest.raises(ValueError, match='not an attachment'):
        check_story('documents', job, 'nope.pdf')


# ---- every kind ----------------------------------------------------------------

def test_missing_result(job):
    (job / 'results' / 'flyer.pdf.json').unlink()
    assert problems(job, 'documents', 'flyer.pdf') == [
        'results/flyer.pdf.json is missing: every attachment needs a result with its kind']


def test_invalid_json(job):
    write(job, 'flyer.pdf', '{"kind": ')
    assert 'not valid JSON' in problems(job, 'documents', 'flyer.pdf')[0]


def test_kind_must_be_one_of_four(job):
    assert_fails(job, edited(OTHER, lambda d: d.update(kind='receipt')), "kind: 'receipt' is not one of")


def test_attachment_name_must_match(job):
    data = edited(OTHER, lambda d: d.update(attachment='other.pdf'))
    write(job, 'flyer.pdf', data)
    assert any("must be 'flyer.pdf'" in p for p in problems(job, 'documents', 'flyer.pdf'))


def test_citation_page_must_exist(job):
    assert_fails(job, edited(INVOICE, lambda d: d['work']['lines'][0]['source'].update(page=2)),
                 'weber-2026-114.pdf p.2 does not exist (weber-2026-114.pdf has 1 page)')


def test_pages_come_from_the_session_readable_copy(job, tmp_path):
    """A session cannot read the workspace inbox (0700, runner uid); it reads the
    runner's copy in jobs/<id>/attachments/, so check must count pages there."""
    import shutil
    workspace = tmp_path / 'workspace'
    stored = workspace / 'inbox' / 'abc' / '01_weber-2026-114.pdf'
    (job / 'attachments').mkdir()
    (job / 'attachments' / 'weber-2026-114.pdf').write_bytes(make_pdf(1))
    shutil.rmtree(workspace / 'inbox')   # as unreadable to the session as a missing file
    assert not stored.exists()
    assert check_story('documents', job, 'weber-2026-114.pdf').ok


def test_citation_file_must_be_an_attachment(job):
    assert_fails(job, edited(INVOICE, lambda d: d['work'].update(source={'file': 'other.pdf', 'page': 1})),
                 "cites 'other.pdf', which is not an attachment")


def test_citation_missing(job):
    assert_fails(job, edited(INVOICE, lambda d: d['work']['lines'][0].pop('source')), 'line 1: source must be')


def test_observation_shape(job):
    assert_fails(job, edited(INVOICE, lambda d: d['observations'][0].update(audience='staff', source='')),
                 "audience: 'staff' is not one of")


# ---- invoice -------------------------------------------------------------------

def test_invoice_pcn_heading_is_not_a_leaf(job):
    assert_fails(job, edited(INVOICE, lambda d: d['work']['lines'][0].update(pcn='6122')),
                 'line 1: pcn 6122 is not a postable leaf')


def test_invoice_pcn_unknown(job):
    assert_fails(job, edited(INVOICE, lambda d: d['work']['lines'][0].update(pcn='99999')),
                 'line 1: pcn 99999 is not a postable leaf')


def test_invoice_pcn_without_list_uses_the_years_chart(job):
    (job / 'lists' / 'pcn_leaves.json').unlink()
    assert check_story('documents', job, 'weber-2026-114.pdf').ok
    assert_fails(job, edited(INVOICE, lambda d: d['work']['lines'][0].update(pcn='612')), 'pcn 612 is not')


def test_invoice_tax_not_in_taxes(job):
    assert_fails(job, edited(INVOICE, lambda d: d['work']['lines'][0].update(tax_id=99)),
                 'line 1: tax_id 99 is not in TAXES')


def test_invoice_tax_on_the_wrong_side(job):
    assert_fails(job, edited(INVOICE, lambda d: d['work']['lines'][0].update(tax_id=24)),
                 'tax_id 24 (17% sale) is a sale tax; this invoice is a purchase')


@pytest.mark.parametrize('amount', ['1,000.86', 1000.86, '€1000', ''])
def test_invoice_amounts_are_decimal_strings(job, amount):
    assert_fails(job, edited(INVOICE, lambda d: d['work']['lines'][0].update(amount=amount)),
                 'is not a decimal string as printed')


def test_invoice_total_decimal(job):
    assert_fails(job, edited(INVOICE, lambda d: d['work'].update(total='1.171,00')), 'total:')


def test_invoice_number_already_posted(job):
    assert_fails(job, edited(INVOICE, lambda d: d['work'].update(number='2026-099')),
                 'number 2026-099 is already in POSTED')


def test_invoice_fields(job):
    data = edited(INVOICE, lambda d: d['work'].update(direction='expense', date='02.03.2026', currency='€', lines=[]))
    write(job, data['attachment'], data)
    found = problems(job, 'documents', data['attachment'])
    assert any('direction' in p for p in found) and any('date' in p for p in found)
    assert any('currency' in p for p in found) and any('lines: at least one line' in p for p in found)


# ---- bank ----------------------------------------------------------------------

def test_bank_opening_plus_lines_must_equal_closing(job, monkeypatch, capsys):
    data = edited(BANK, lambda d: d['work']['pages'][1].update(closing='9268.40'))
    data['work']['pages'][1]['lines'][1]['amount'] = '-2044.80'
    write(job, 'bank-march.pdf', data)
    assert problems(job, 'documents', 'bank-march.pdf') == [
        'page 2: opening 12,400.00\n+ lines -3,215.80\n!= closing 9,268.40 (84.20)']
    monkeypatch.setenv('EISLEDGER_JOB_DIR', str(job))
    assert check.main(['bank-march.pdf']) == 1
    assert capsys.readouterr().out == ('FAIL bank-march.pdf\n  page 2: opening 12,400.00\n'
                                       '  + lines -3,215.80\n  != closing 9,268.40 (84.20)\n')


def test_bank_page_beyond_the_document(job):
    data = edited(BANK, lambda d: d['work']['pages'].append(
        {'page': 3, 'opening': '9184.20', 'closing': '9184.20', 'lines': []}))
    assert_fails(job, data, 'page 3: bank-march.pdf has 2 pages')


def test_bank_line_needs_sign_date_and_label(job):
    data = edited(BANK, lambda d: d['work']['pages'][0]['lines'][0].update(amount='+2400', date='', label=''))
    write(job, 'bank-march.pdf', data)
    found = problems(job, 'documents', 'bank-march.pdf')
    assert len([p for p in found if p.startswith('page 1 line 1')]) == 3


def test_bank_account_number_only_without_an_iban(job):
    assert_fails(job, edited(BANK, lambda d: d['work'].update(account_number='SIM-EUR')),
                 'account_number: only when the statement prints no IBAN')
    own = edited(BANK, lambda d: (d['work'].pop('iban'), d['work'].update(account_number='SIM-EUR')))
    write(job, 'bank-march.pdf', own)
    assert problems(job, 'documents', 'bank-march.pdf') == []


def _bank_line(data, page=1, index=1):
    return data['work']['pages'][page]['lines'][index]


def test_bank_line_needs_a_nature(job):
    assert_fails(job, edited(BANK, lambda d: _bank_line(d).pop('nature')), 'page 2 line 2: nature None is not one of')
    assert_fails(job, edited(BANK, lambda d: _bank_line(d).update(nature='fee')), "page 2 line 2: nature 'fee' is not one of")


def test_bank_fee_and_interest_need_a_postable_leaf(job):
    fee = lambda **more: edited(BANK, lambda d: _bank_line(d).update(nature='bank_fee', label='Account fee', **more))
    assert_fails(job, fee(), 'page 2 line 2: a bank_fee line needs a pcn leaf')
    assert_fails(job, fee(pcn='6133'), 'page 2 line 2: pcn 6133 is not a postable leaf')
    write(job, 'bank-march.pdf', fee(pcn='61333'))
    assert problems(job, 'documents', 'bank-march.pdf') == []
    write(job, 'bank-march.pdf', edited(BANK, lambda d: _bank_line(d, 0, 0).update(nature='interest', pcn='7552')))
    assert [p for p in problems(job, 'documents', 'bank-march.pdf') if 'bank_fee' in p] == []


def test_bank_fee_is_money_out(job):
    assert_fails(job, edited(BANK, lambda d: _bank_line(d, 0, 0).update(nature='bank_fee', pcn='61333')),
                 'page 1 line 1: a bank_fee is money out')


def test_bank_pcn_only_on_fee_and_interest(job):
    assert_fails(job, edited(BANK, lambda d: _bank_line(d).update(pcn='61333')),
                 'page 2 line 2: pcn is only for bank_fee and interest lines')


# ---- payroll -------------------------------------------------------------------

def _person(data, index=0):
    return data['work']['people'][index]


def test_payroll_code_not_in_input_codes(job):
    assert_fails(job, edited(PAYROLL, lambda d: _person(d)['inputs'][1].update(code='LU_BASIC')),
                 "employee 7 input 2: code 'LU_BASIC' is not in INPUT_CODES")


@pytest.mark.parametrize('hours', ['0', '-2'])
def test_payroll_time_code_needs_positive_hours(job, hours):
    assert_fails(job, edited(PAYROLL, lambda d: _person(d)['inputs'][0].update(hours=hours)),
                 'LU_OVERTIME_BASE is a time code; give hours > 0')


def _replace_input(index, **fields):
    def edit(data):
        data['work']['people'][0]['inputs'][index] = {'code': data['work']['people'][0]['inputs'][index]['code'],
                                                      'source': {'file': 'timesheet-march.xlsx', 'page': 1}, **fields}
    return edit


def test_payroll_time_code_falls_back_to_lu_engine_codes(job):
    (job / 'lists' / 'input_codes.json').write_text(json.dumps(['LU_OVERTIME_BASE', 'LU_BENEFIT']))
    assert_fails(job, edited(PAYROLL, _replace_input(0, amount='120.00')), 'LU_OVERTIME_BASE is a time code')


def test_payroll_amount_code_needs_amount(job):
    assert_fails(job, edited(PAYROLL, _replace_input(1, hours='2')), 'LU_BENEFIT needs an amount as printed')


def test_payroll_input_needs_hours_or_amount(job):
    assert_fails(job, edited(PAYROLL, _replace_input(1)), 'hours or an amount as printed')


def test_payroll_absence_outside_the_month(job):
    assert_fails(job, edited(PAYROLL, lambda d: _person(d)['absences'][0].update(last_day='2026-04-02')),
                 'is outside 2026-03')


def test_payroll_absence_needs_paid_hours(job):
    assert_fails(job, edited(PAYROLL, lambda d: _person(d).pop('paid_hours')),
                 'paid_hours missing; give them when there is any absence')


def test_payroll_unknown_employee(job):
    assert_fails(job, edited(PAYROLL, lambda d: _person(d).update(employee_id=8)), 'employee 8: not in CONTRACTS')


def test_payroll_new_person_missing_field(job):
    assert_fails(job, edited(PAYROLL, lambda d: _person(d, 1)['new'].pop('wage')),
                 'new Ana Silva: wage missing; give it, or cannot with the reason')


def test_payroll_new_person_cannot_needs_reason(job):
    assert_fails(job, edited(PAYROLL, lambda d: _person(d, 1)['new'].update(cannot={'minimum_wage_status': ''})),
                 'minimum_wage_status missing')


def test_payroll_new_person_already_in_contracts(job):
    assert_fails(job, edited(PAYROLL, lambda d: _person(d, 1)['new'].update(name='Luc Hoffmann')),
                 'is in CONTRACTS as employee_id 7')


def test_payroll_contract_change_needs_date_and_source(job):
    data = edited(PAYROLL, lambda d: _person(d, 1).update(contract_change={}))
    write(job, data['attachment'], data)
    found = problems(job, 'documents', data['attachment'])
    assert any('needs a start, end or renewal date' in p for p in found)
    assert any('contract_change: source must be' in p for p in found)


def test_payroll_needs_a_leaf_for_each_of_the_six_accounts(job):
    assert_fails(job, edited(PAYROLL, lambda d: d['work'].pop('accounts')), 'accounts: missing')
    assert_fails(job, edited(PAYROLL, lambda d: d['work']['accounts'].pop('benefit_clearing')),
                 'accounts.benefit_clearing: None is not a PCN code')
    assert_fails(job, edited(PAYROLL, lambda d: d['work']['accounts'].update(net_salary_payable='6211')),
                 'accounts.net_salary_payable: pcn 6211 is not in class 4')
    assert_fails(job, edited(PAYROLL, lambda d: d['work']['accounts'].update(net_salary_payable='471')),
                 "accounts.net_salary_payable: pcn 471 is not a postable leaf of the year's chart (descend with pcn 471)")


def test_payroll_reuses_the_accounts_the_company_already_has(job):
    (job / 'lists' / 'payroll_accounts.json').write_text(json.dumps({'net_salary_payable': '4712'}))
    assert_fails(job, PAYROLL, 'accounts.net_salary_payable: this company already uses 4712; reuse it')
    data = edited(PAYROLL, lambda d: d['work']['accounts'].update(net_salary_payable='4712'))
    write(job, data['attachment'], data)
    assert check_story('documents', job, data['attachment']).ok   # not in the year's leaves, yet in use


def test_payroll_hours_per_week_or_per_month_as_printed(job):
    def weekly(d):
        new = _person(d, 1)['new']
        new.pop('hours_per_month')
        new['hours_per_week'] = '40'
    data = edited(PAYROLL, weekly)
    write(job, data['attachment'], data)
    assert check_story('documents', job, data['attachment']).ok
    assert_fails(job, edited(PAYROLL, lambda d: _person(d, 1)['new'].pop('hours_per_month')),
                 'new Ana Silva: hours missing; give hours_per_month or hours_per_week as printed')


def test_payroll_scheme_is_one_odoo_knows(job):
    assert_fails(job, edited(PAYROLL, lambda d: _person(d, 1)['new'].update(scheme='full_time')),
                 "new Ana Silva: scheme 'full_time' is not one of standard")


def test_payroll_a_contract_alone_states_no_month(job):
    def contract_only(d):
        d['work'].pop('month')
        d['work']['people'] = [{'new': dict(_person(d, 1)['new'])}]
    data = edited(PAYROLL, contract_only)
    write(job, data['attachment'], data)
    assert check_story('documents', job, data['attachment']).ok
    assert_fails(job, edited(PAYROLL, lambda d: d['work'].pop('month')), 'month: missing; give the month the client states')


def test_payroll_month_and_identity(job):
    data = edited(PAYROLL, lambda d: d['work'].update(month='March'))
    data['work']['people'][0]['new'] = {'name': 'x'}
    write(job, data['attachment'], data)
    found = problems(job, 'documents', data['attachment'])
    assert any("month: 'March'" in p for p in found)
    assert any('either employee_id' in p for p in found)


# ---- other ---------------------------------------------------------------------

def test_other_reason_from_the_fixed_list(job):
    assert_fails(job, edited(OTHER, lambda d: d['work'].update(reason='spam')), "reason: 'spam' is not one of")


def test_other_duplicate_names_its_posted_match(job):
    assert_fails(job, edited(OTHER, lambda d: d['work'].update(reason='duplicate')), 'a duplicate names its POSTED match')
    assert_fails(job, edited(OTHER, lambda d: d['work'].update(reason='duplicate', duplicate_of='2026-500')),
                 'duplicate_of: 2026-500 is not in POSTED')
    write(job, 'flyer.pdf', edited(OTHER, lambda d: d['work'].update(reason='duplicate', duplicate_of='inv/2026/0001')))
    assert check_story('documents', job, 'flyer.pdf').ok


# ---- company -------------------------------------------------------------------

def test_company_passes(job):
    write(job, 'company', COMPANY)
    report = check_story('company', job)
    assert report.ok, report.failures
    assert report.accepted == ['company.json']


def test_company_missing_fact(job):
    write(job, 'company', edited(COMPANY, lambda d: d['facts'].pop('rcs')))
    assert any(p.startswith('rcs: missing') for p in problems(job, 'company'))


def test_company_value_needs_evidence(job):
    write(job, 'company', edited(COMPANY, lambda d: d['facts']['vat'].pop('evidence')))
    assert any('vat: evidence missing' in p for p in problems(job, 'company'))


def test_company_evidence_page_must_exist(job):
    write(job, 'company', edited(COMPANY, lambda d: d['facts']['vat'].update(evidence='weber-2026-114.pdf p.4')))
    assert any('p.4 does not exist' in p for p in problems(job, 'company'))


def test_company_cannot_needs_where_looked(job):
    write(job, 'company', edited(COMPANY, lambda d: d['cannot']['fiscal_year'].pop('looked')))
    assert any('cannot fiscal_year: give the reason and where you looked' in p for p in problems(job, 'company'))


def test_company_conflict_is_listed_never_chosen(job):
    conflict = {'fact': 'vat_regime', 'values': [{'value': 'quarterly', 'evidence': 'mail p.1'},
                                                 {'value': 'monthly', 'evidence': 'flyer.pdf p.1'}]}
    write(job, 'company', edited(COMPANY, lambda d: d['conflicts'].append(conflict)))
    assert any('sources disagree; list them in conflicts and choose none' in p for p in problems(job, 'company'))
    def listed(values):
        def edit(data):
            del data['facts']['vat_regime']
            data['conflicts'].append({'fact': 'vat_regime', 'values': values})
        return edit
    write(job, 'company', edited(COMPANY, listed(conflict['values'])))
    assert check_story('company', job).ok
    write(job, 'company', edited(COMPANY, listed(conflict['values'][:1])))
    assert any('at least two' in p for p in problems(job, 'company'))


def test_company_facts_sit_under_facts(job):
    """company.md, prompt.py and company_facts.py read results/company.json["facts"]."""
    flat = edited(COMPANY, lambda d: d.update(d.pop('facts')))
    write(job, 'company', flat)
    found = problems(job, 'company')
    assert any('put each fact under "facts"' in p for p in found)
    assert any(p.startswith('rcs: missing') for p in found)


def test_company_vat_regime_and_managers_shape(job):
    write(job, 'company', edited(COMPANY, lambda d: (d['facts']['vat_regime'].update(value='yearly'),
                                                    d['facts']['managers'].update(value='Marie Muller'))))
    found = problems(job, 'company')
    assert any("vat_regime: 'yearly'" in p for p in found)
    assert any('managers: value must be a list' in p for p in found)


# ---- reply ---------------------------------------------------------------------

def _client_question(job, **more):
    (job / 'observations.json').write_text(json.dumps([dict(
        {'story': 'documents', 'audience': 'client', 'item': 'timesheet-march.xlsx', 'text': 'Contract missing',
         'source': 'timesheet-march.xlsx p.1'}, **more)]))


def test_reply_passes(job):
    _client_question(job)
    write(job, 'reply', edited(REPLY, lambda d: d.update(requests=[[1]])))
    assert check_story('reply', job).ok, problems(job, 'reply')


def test_reply_fields(job):
    write(job, 'reply', {'language': 'it', 'subject': '', 'body': ''})
    found = problems(job, 'reply')
    assert len(found) == 5 and "language: 'it'" in found[0]
    assert any(p.startswith('requests:') for p in found) and any(p.startswith('left_out:') for p in found)


def test_reply_every_question_is_behind_one_request_or_left_out(job):
    rows = [{'story': 'documents', 'audience': 'client', 'item': f'q{i}', 'text': f'Question {i}?'} for i in (1, 2, 3)]
    (job / 'observations.json').write_text(json.dumps(rows))
    write(job, 'reply', edited(REPLY, lambda d: d.update(requests=[[1, 2]], left_out=[3])))
    assert check_story('reply', job).ok, problems(job, 'reply')
    write(job, 'reply', edited(REPLY, lambda d: d.update(requests=[[1, 1], [4]], left_out=[])))
    found = problems(job, 'reply')
    assert 'question 4 does not exist; the numbered questions are 1 to 3' in found
    assert 'question 1 is given more than once; one request, or left_out' in found
    assert 'question 2 is behind no request and not in left_out' in found
    assert 'question 3 is behind no request and not in left_out' in found


def test_reply_brief_merges_one_question_asked_by_several_files(job):
    from eisledger.pipeline import brief
    same = {'story': 'documents', 'audience': 'client', 'about': 'EMP-C', 'fact': 'name'}
    rows = [dict(same, item='employee_identity', text='Who is EMP-C?', source='payroll-01.pdf p.1'),
            dict(same, item='Employee references', text='Please identify EMP-C.', source='payroll-02.pdf p.1'),
            {'story': 'company', 'audience': 'client', 'item': 'managers', 'text': 'Please send the names of the managers.',
             'source': 'results/company.json cannot'},
            {'story': 'company', 'audience': 'client', 'item': 'managers', 'text': 'Please send the names of the managers.'},
            {'story': 'post', 'audience': 'info', 'item': 'x', 'text': 'Booked.'}]
    questions = brief.build(rows)
    assert [(q['n'], q['files']) for q in questions] == [(1, ['payroll-01.pdf', 'payroll-02.pdf']),
                                                          (2, [])]
    assert brief.lines(questions) == ('1. Who is EMP-C? (payroll-01.pdf, payroll-02.pdf)\n'
                                      '2. Please send the names of the managers.')
    # what the session was given wins over a rebuild
    brief.save(job, questions[:1])
    write(job, 'reply', edited(REPLY, lambda d: d.update(requests=[[1]])))
    assert check_story('reply', job).ok, problems(job, 'reply')


def test_reply_language_is_the_clients(job):
    write(job, 'reply', edited(REPLY, lambda d: d.update(language='fr')))
    assert any('the client writes en' in p for p in problems(job, 'reply'))


@pytest.mark.parametrize('figure', ['1,234.56', '€ 99', '250 EUR', '17%', '12,5'])
def test_reply_figure_not_in_info_lines(job, figure):
    write(job, 'reply', edited(REPLY, lambda d: d.update(body=d['body'] + f' Also {figure} due on 14.03.2026.')))
    assert any('is not in the info lines' in p for p in problems(job, 'reply'))


def test_reply_figure_from_observations_json(job):
    (job / 'observations.json').write_text(json.dumps(
        [{'story': 'payroll', 'audience': 'info', 'item': 'March payslips', 'text': 'Net pay total 4,512.30 EUR'}]))
    write(job, 'reply', edited(REPLY, lambda d: d.update(body=d['body'] + ' Payroll: 4512.30 EUR net.')))
    assert check_story('reply', job).ok, problems(job, 'reply')


def test_reply_may_quote_a_client_questions_amount(job):
    """A client question names its exact item, amount included (reconcile writes Odoo's
    float, -468.0); the reply quoting it as 468.00 EUR is that figure, not a new one."""
    item = 'bank-march.pdf p.1 line 1'
    (job / 'observations.json').write_text(json.dumps([{
        'story': 'reconcile', 'audience': 'client', 'item': item,
        'text': 'Your bank statement shows a movement on 2026-03-20 of -468.0 EUR. Which invoice does it pay?'}]))
    body = f'Hello,\n\n{item}: the payment of 468.00 EUR on 20 March - which invoice does it pay?\n\nKind regards'
    write(job, 'reply', edited(REPLY, lambda d: d.update(body=body, requests=[[1]])))
    assert check_story('reply', job).ok, problems(job, 'reply')
    write(job, 'reply', edited(REPLY, lambda d: d.update(body=body.replace('468.00', '486.00'), requests=[[1]])))
    assert any("'486.00 EUR' is not in the info lines" in p for p in problems(job, 'reply'))


@pytest.mark.parametrize('figure, value', [('-468.0', '468'), ('468,00 €', '468'), ('1,171.00', '1171'),
                                           ('1.171,00 EUR', '1171'), ("1'171.50", '1171.5'), ('1,171', '1171'),
                                           ('12,5', '12.5'), ('17%', '17')])
def test_figure_values(figure, value):
    from decimal import Decimal
    assert check._value(figure) == Decimal(value)


@pytest.mark.parametrize('name', ['Luna', 'sol', 'Codex', 'JEV', 'prd.json', 'the documents story'])
def test_reply_names_no_model_or_story(job, name):
    write(job, 'reply', edited(REPLY, lambda d: d.update(subject=f'Done by {name}')))
    assert any('no model, story, tool or internal code' in p for p in problems(job, 'reply'))


def test_reply_names_no_tool(job):
    write(job, 'reply', edited(REPLY, lambda d: d.update(body='Hello, your invoices are booked in Odoo.')))
    assert any("names 'odoo'" in p for p in problems(job, 'reply'))


def test_reply_need_not_name_the_item_of_a_question(job):
    _client_question(job)
    write(job, 'reply', edited(REPLY, lambda d: d.update(body='Hello, please send the contract.', requests=[[1]])))
    assert check_story('reply', job).ok, problems(job, 'reply')


def test_reply_need_not_quote_an_internal_label(job):
    """Bench run 3, mail 5: documents titled a question missing_contract_details. The
    prompt forbids internal codes, so the reply must pass without quoting the label."""
    (job / 'observations.json').write_text(json.dumps([{
        'story': 'documents', 'audience': 'client', 'item': 'missing_contract_details',
        'text': 'Lea Schmit is not in the supplied contracts.'}]))
    write(job, 'reply', edited(REPLY, lambda d: d.update(
        body='Hello, please send the employment contract of Lea Schmit. Kind regards', requests=[[1]])))
    assert check_story('reply', job).ok, problems(job, 'reply')
    write(job, 'reply', edited(REPLY, lambda d: d.update(
        body='Hello, about missing_contract_details: please send the contract.', requests=[[1]])))
    assert "label 'missing_contract_details': an internal label; say it in plain words" in problems(job, 'reply')


# ---- CLI -----------------------------------------------------------------------

def test_cli_ok_and_story_listing(job, monkeypatch, capsys):
    monkeypatch.setenv('EISLEDGER_JOB_DIR', str(job))
    assert check.main(['weber-2026-114.pdf']) == 0
    assert capsys.readouterr().out == 'ok weber-2026-114.pdf\n'
    assert check.main(['documents']) == 0
    assert capsys.readouterr().out.splitlines() == [f'ok {name}' for name in ATTACHMENTS]


def test_cli_story_fail_lists_every_file(job, monkeypatch, capsys):
    monkeypatch.setenv('EISLEDGER_JOB_DIR', str(job))
    write(job, 'flyer.pdf', edited(OTHER, lambda d: d['work'].update(reason='spam')))
    assert check.main(['documents']) == 1
    out = capsys.readouterr().out.splitlines()
    assert out[:3] == ['ok weber-2026-114.pdf', 'ok bank-march.pdf', 'ok timesheet-march.xlsx']
    assert out[3] == 'FAIL flyer.pdf' and out[4].startswith("  reason: 'spam'")


def test_cli_errors(job, monkeypatch, capsys):
    monkeypatch.setenv('EISLEDGER_JOB_DIR', str(job))
    assert check.main([]) == 2
    assert check.main(['nope.pdf']) == 2
    assert check.main(['post']) == 2
    assert 'code story' in capsys.readouterr().err
    assert check.main(['company']) == 1
    assert capsys.readouterr().out.splitlines() == ['FAIL company.json', '  results/company.json is missing']


# ---- reply findings on the documents story (map: "Documents story · proposal · reply findings") ----

def _with_contracts(job, rows):
    (job / 'lists' / 'contracts.json').write_text(json.dumps(rows))


def test_payroll_a_printed_reference_names_a_known_person(job):
    _with_contracts(job, [{'employee_id': 7, 'name': 'Luc Hoffmann', 'reference': 'EMP-A', 'contract_id': 11,
                           'date_start': '2024-01-01', 'status': 'open'}])
    def by_reference(d):
        d['work']['people'][1] = {'reference': 'emp-a', 'new': {'cannot': {
            name: 'only the reference is printed' for name in ('name', 'date_start', 'hours', 'wage', 'scheme',
                                                                 'minimum_wage_status')}}}
    assert_fails(job, edited(PAYROLL, by_reference),
                 'reference emp-a is in CONTRACTS as employee_id 7; give that employee_id')
    data = edited(PAYROLL, lambda d: (d['work']['people'].pop(1), _person(d).update(reference='EMP-A')))
    write(job, data['attachment'], data)
    assert check_story('documents', job, data['attachment']).ok


def test_client_observation_names_its_subject_and_fact(job):
    question = {'audience': 'client', 'item': 'EMP-C', 'text': 'Which employee is EMP-C?',
                'source': {'file': 'timesheet-march.xlsx', 'page': 1}}
    assert_fails(job, edited(PAYROLL, lambda d: d['observations'].append(dict(question))), 'about: missing')
    assert_fails(job, edited(PAYROLL, lambda d: d['observations'].append(dict(question, about='EMP-C', fact='who'))),
                 "fact: 'who' is not one of name")
    data = edited(PAYROLL, lambda d: d['observations'].append(dict(question, about='EMP-C', fact='name')))
    write(job, data['attachment'], data)
    assert check_story('documents', job, data['attachment']).ok
    # info and review lines need neither
    data = edited(PAYROLL, lambda d: d['observations'].append(dict(question, audience='info')))
    write(job, data['attachment'], data)
    assert check_story('documents', job, data['attachment']).ok


def test_payroll_a_later_month_is_announced(job):
    source = {'file': 'timesheet-march.xlsx', 'page': 1}
    data = edited(PAYROLL, lambda d: d['work'].update(announced=[
        {'about': 'Luc Hoffmann', 'when': 'August', 'what': '10 days of paid leave', 'source': source}]))
    write(job, data['attachment'], data)
    assert check_story('documents', job, data['attachment']).ok
    assert_fails(job, edited(PAYROLL, lambda d: d['work'].update(announced=[{'about': 'Luc Hoffmann', 'source': source}])),
                 'announced 1: when: missing')


def test_payroll_a_draft_person_is_completed_not_new(job):
    _with_contracts(job, [{'employee_id': 7, 'name': 'Luc Hoffmann', 'contract_id': 11, 'date_start': '2024-01-01',
                           'status': 'open'},
                          {'employee_id': 9, 'name': 'Lea Schmit', 'reference': 'EMP-C', 'contract_id': 12,
                           'date_start': '2026-03-01', 'status': 'draft', 'missing': ['scheme', 'minimum_wage_status']}])
    source = {'file': 'timesheet-march.xlsx', 'page': 1}
    def completes(d):
        d['work'].pop('month')
        d['work']['people'] = [{'employee_id': 9, 'reference': 'EMP-C',
                                'facts': {'scheme': 'standard', 'tax_card': {'tax_class': '1'}, 'source': source}}]
    data = edited(PAYROLL, completes)
    write(job, data['attachment'], data)
    assert check_story('documents', job, data['attachment']).ok
    assert_fails(job, edited(data, lambda d: d['work']['people'][0]['facts'].update(scheme='full_time')),
                 "facts.scheme 'full_time' is not one of standard")
    assert_fails(job, edited(data, lambda d: d['work']['people'][0].update(employee_id=7)),
                 'employee 7: facts are only for a person whose contract in CONTRACTS is a draft')
