from copy import deepcopy

from eisledger import vault_ui
import json
from urllib.parse import urljoin

import pytest
from fastapi.testclient import TestClient
from lxml import html

from eisledger.vault_gateway import SESSION_COOKIE, VaultGatewaySettings, create_vault_app


def summary():
    metrics = {
        key: {"value": "1234.56", "unit": "EUR", "status": "available", "reasons": [], "basis": "posted_records", "coverage": {}}
        for key, _, _ in vault_ui._FINANCIAL_METRICS
    }
    metrics['employee_count'].update(value='2', unit='employees')
    return {"schema_version": 1, "currency": "EUR", "generated_at": "2026-09-06", "periods": [
        {"key": "2025-07-01_2026-06-30", "date_from": "2025-07-01", "date_to": "2026-06-30", "as_of": "2026-06-30", "metrics": metrics}
    ]}


def test_financial_year_uses_start_year_and_never_another_period():
    payload = summary()
    context = vault_ui.resolve_year_context(None, None, None, "2025", payload)
    page = vault_ui.render_financial_summary(payload, year_context=context)
    assert '€1,234.56' in page
    assert '1 July 2025 – 30 June 2026' in page
    assert 'Figures through 30 June 2026' in page
    missing = vault_ui.resolve_year_context(None, None, None, "2023", payload)
    page = vault_ui.render_financial_summary(payload, year_context=missing)
    assert 'unavailable for 2023' in page
    assert '€' not in page


def test_null_zero_partial_and_currency_validation():
    payload = summary()
    metrics = payload['periods'][0]['metrics']
    metrics['revenue'].update(value=None)
    metrics['expenses'].update(value='0.00')
    metrics['payroll_cost'].update(value='987.65', status='partial', reasons=['incomplete_payroll_coverage'])
    metrics['opening_bank_book_balance'].update(unit='USD', value='654.32')
    page = vault_ui.render_financial_summary(payload)
    assert '€0.00' in page
    assert '€987.65' in page
    assert 'Partial figures' in page
    assert 'Incomplete payroll coverage' in page
    assert '654.32' not in page
    assert 'Unavailable' in page
    assert 'not FTE or headcount at year-end' in page
    assert 'not a bank statement balance' in page


def test_financial_summary_escapes_text_and_rejects_nonfinite_values():
    payload = summary()
    metrics = payload['periods'][0]['metrics']
    metrics['revenue'].update(value='NaN', reasons=['<script>alert(1)</script>'])
    metrics['expenses'].update(value='Infinity')
    metrics['bank_book_balance'].update(value='9999999999999999.99')
    page = vault_ui.render_financial_summary(payload)
    assert '<script>' not in page
    assert '&lt;script&gt;' in page
    assert 'NaN' not in page and 'Infinity' not in page
    assert '€9,999,999,999,999,999.99' in page
    assert vault_ui.render_financial_summary({'schema_version': 2}).count('not available yet') == 1


def test_index_uses_summary_instead_of_legacy_payroll_metric():
    page = vault_ui.render_index({'payroll': {'metric': {'employer_cost': '777.77', 'currency': 'EUR', 'year': 2026}}}, None, financial_summary=summary())
    assert 'metrics-grid' in page
    assert '€777.77' not in page
    assert 'TVA to pay' not in page
    assert 'Dividend' not in page
    assert '<script' not in page.replace('<script src="/vault/assets/year.js" defer></script>', '')


def test_contract_currency_precision_and_partial_explanations_are_visible():
    payload = summary()
    payload['currency'] = 'KWD'
    metric = payload['periods'][0]['metrics']['payroll_cost']
    metric.update(value='123.456', unit='KWD', status='partial', reasons=['expected_payroll_coverage_not_established'])
    page = vault_ui.render_financial_summary(payload)
    assert '123.456 KWD' in page
    assert '<p class="metric-qualifier">Recorded payslips are included' in page
    missing = vault_ui.render_financial_summary({'schema_version': 1, 'periods': [], 'reasons': ['financial_periods_missing']})
    assert 'financial period dates are not on file yet' in missing


def test_open_year_closing_is_explicitly_to_date_and_empty_selection_stays_empty():
    payload = summary()
    payload['periods'][0]['to_date'] = True
    assert 'Closing bank book balance · to date' in vault_ui.render_financial_summary(payload)
    page = vault_ui.render_index({}, None, financial_summary=payload, year_context={'years': ['2024', '2023'], 'selected': '2023'})
    assert 'value="2024"' in page
    assert "&amp;period=" not in page
    assert "unavailable for 2023" in page
    assert "€1,234.56" not in page

# Exercise real HTTP routing, projection reads, HTML, and links without Odoo.

def financial_period(start, end, amount):
    item = deepcopy(summary()['periods'][0])
    item.update(key=f'{start}_{end}', date_from=start, date_to=end, as_of=end)
    for metric in item['metrics'].values():
        if metric['unit'] == 'EUR':
            metric['value'] = amount
    return item


@pytest.fixture
def rendered_vault(tmp_path):
    subject = 'vsub_' + 'a' * 20
    tenant = 'tnt_' + 'b' * 20
    root = tmp_path / 'subjects' / subject / 'current'
    root.mkdir(parents=True)
    account = 'acc_' + 'c' * 24
    documents = [
        {'year': year, 'category': category, 'filename': f'{category}-{year}.pdf',
         'title': f'{category}-{year}', 'handle': 'doc_' + str(index) * 24}
        for index, (year, category) in enumerate(
            [(year, category) for year in (2023, 2024) for category in ('vat_tva', 'annual_accounts', 'payroll_social')], 1)
    ]
    documents.append({'year': None, 'category': 'vat_tva', 'filename': 'unassigned.pdf', 'title': 'Unassigned evidence'})
    entries = [{'date': day, 'label': label, 'account': account, 'debit': 1, 'credit': 0, 'balance': 1, 'currency': 'EUR'}
               for day, label in [('2023-06-01', 'Only-2023'), ('2024-02-01', 'Before-fiscal'),
                                  ('2024-07-01', 'Fiscal-start'), ('2025-06-30', 'Fiscal-end'), ('2025-07-01', 'After-fiscal')]]
    payloads = {
        'index': {'company': 'Year fixture', 'sections': {'tva': 'available', 'year_end': 'available', 'payroll': 'available', 'needs_review': 'available'}},
        'documents': {'documents': documents},
        'grand_livre': {'entries': entries},
        'account': {'account': {'code': '700'}, 'entries': entries},
        'company': {'company': {'legal_name': 'Year fixture'}},
        'payroll': {'currency': 'EUR', 'years': ['2024', '2023'], 'current_year': 2026,
                    'per_year': {str(year): {'totals': {'gross': str(year * 10), 'net': str(year)}, 'months': []}
                                 for year in (2023, 2024)}},
        'summary': {'schema_version': 1, 'currency': 'EUR', 'periods': [
            financial_period('2023-01-01', '2023-12-31', '111.11'),
            financial_period('2024-01-01', '2024-12-31', '222.22'),
            financial_period('2027-01-01', '2027-12-31', '777.77')]},
    }
    for name, category in [('tva', 'vat_tva'), ('year_end', 'annual_accounts'), ('correspondence', 'correspondence'), ('needs_review', 'needs_review')]:
        payloads[name] = {'status': 'available', 'documents': [d for d in documents if d['category'] == category]}
    for name, payload in payloads.items():
        (root / f'{name}.json').write_text(json.dumps(payload))
    (root / 'manifest.json').write_text(json.dumps({
        'version': 6, 'mode': 'workspace', 'subject': subject, 'publication': 'vpub_' + 'd' * 20,
        'views': {name: {'source': 'public', 'path': f'{name}.json'} for name in payloads},
        'accounts': {account: {'source': 'public', 'path': 'account.json'}},
    }))

    class Control:
        def call(self, operation, **values):
            return {'ok': values.get('session') == 'valid', 'subject_id': subject, 'tenant_id': tenant}

    with TestClient(create_vault_app(VaultGatewaySettings(tmp_path, tmp_path / 'unused.sock'), Control()),
                    base_url='https://vault.example.com') as client:
        client.cookies.set(SESSION_COOKIE, 'valid')
        yield client, root, account


def visible(client, url):
    response = client.get(url)
    assert response.status_code == 200
    return html.fromstring(response.text)


@pytest.mark.parametrize('period', ['2024-01-01_2024-12-31', '', 'unknown', '2027-01-01_2027-12-31'])
def test_rendered_year_switch_discards_conflicting_period(rendered_vault, period):
    client, _, _ = rendered_vault
    tree = visible(client, f'/vault/app?year=2023&period={period}')
    text = tree.xpath('//main')[0].text_content()
    assert '€111.11' in text and '€222.22' not in text and '€777.77' not in text
    assert not tree.xpath('//select[@name="period"]')
    assert tree.xpath('//select[@name="year"]/option[@value="2024"]')
    target = '?year=2024'
    switched = visible(client, urljoin('https://vault.example.com/vault/app?year=2023', target))
    assert '€222.22' in switched.text_content() and '€111.11' not in switched.text_content()
    assert all('period=' not in href for href in switched.xpath('//a/@href'))


def test_rendered_navigation_preserves_one_year_across_every_view(rendered_vault):
    client, _, account = rendered_vault
    tree = visible(client, '/vault/app?year=2023')
    for route in ['documents', 'grand-livre', 'tva', 'payroll', 'year-end', 'company', 'correspondence', 'needs-review']:
        href = f'/vault/app/{route}?year=2023'
        assert href in tree.xpath('//a/@href') or href in visible(client, '/vault/app/accounting?year=2023').xpath('//a/@href') or href in visible(client, '/vault/app/documents?year=2023').xpath('//a/@href')
        page = visible(client, href)
        assert page.xpath('//select[@name="year"]/option[@value="2023"][@selected]')
        assert '/vault/app?year=2023' in page.xpath('//a/@href')
        text = page.xpath('//main')[0].text_content()
        assert 'vat_tva-2024' not in text and 'annual_accounts-2024' not in text
        if route == 'payroll':
            assert '€20,230' in text and '€20,240' not in text
        if route == 'grand-livre':
            assert 'Only-2023' in text and 'Before-fiscal' not in text
            account_href = f'/vault/app/accounts/{account}?year=2023'
            assert account_href in page.xpath('//a/@href')
            account_page = visible(client, account_href)
            assert 'Only-2023' in account_page.text_content() and 'Before-fiscal' not in account_page.text_content()
            assert '/vault/app/grand-livre?year=2023' in account_page.xpath('//a/@href')


def test_rendered_missing_and_summary_only_years_stay_selected(rendered_vault):
    client, _, _ = rendered_vault
    for route in ['', '/documents', '/grand-livre', '/tva', '/payroll', '/year-end']:
        page = visible(client, '/vault/app' + route + '?year=2022&period=2024-01-01_2024-12-31')
        assert page.xpath('//select[@name="year"]/option[@value="2022"][@selected]')
        assert '€111.11' not in page.text_content() and '€222.22' not in page.text_content()
        if not route:
            assert 'Financial figures are unavailable for 2022' in page.text_content()
        # 2027 is represented only by financial summary and is available everywhere.
        assert '/vault/app?year=2022' in page.xpath('//a/@href')
        assert page.xpath('//select[@name="year"]/option[@value="2027"]')
    page = visible(client, '/vault/app?year=2027')
    assert '€777.77' in page.text_content()
    assert '€777.77' in visible(client, '/vault/app?period=2023-01-01_2023-12-31').text_content()


@pytest.mark.parametrize('start,end', [('2024-07-01', '2025-06-30'), ('2024-07-01', '2024-12-31'), ('2024-07-01', '2025-12-31')])
def test_rendered_noncalendar_short_and_extended_periods(rendered_vault, start, end):
    client, root, account = rendered_vault
    payload = {'schema_version': 1, 'currency': 'EUR', 'periods': [financial_period(start, end, '333.33')]}
    (root / 'summary.json').write_text(json.dumps(payload))
    page = visible(client, '/vault/app?year=2024&period=2024-01-01_2024-12-31')
    assert '€333.33' in page.text_content()
    assert f'{vault_ui._day(start)} – {vault_ui._day(end)}' in page.text_content()
    for route in ['/grand-livre', f'/accounts/{account}']:
        page = visible(client, '/vault/app' + route + '?year=2024')
        assert 'Fiscal-start' in page.text_content() and 'Before-fiscal' not in page.text_content()
        assert ('Fiscal-end' in page.text_content()) == (end >= '2025-06-30')
        assert ('After-fiscal' in page.text_content()) == (end >= '2025-07-01')
    payroll = visible(client, '/vault/app/payroll?year=2024')
    assert 'Payroll figures are unavailable for this financial year' in payroll.text_content()
    assert '€20,240' not in payroll.text_content()
    assert 'payroll_social-2024' in payroll.text_content()
    assert 'payroll_social-2023' not in payroll.text_content()
    missing = visible(client, '/vault/app/grand-livre?year=2025')
    assert 'Exact financial period dates are unavailable' in missing.text_content()
    assert 'Fiscal-end' not in missing.text_content()


@pytest.mark.parametrize('bounds', [
    [('2024-01-01', '2024-06-30'), ('2024-07-01', '2025-06-30')],
    [('2024-07-01', '2025-06-30'), ('2025-01-01', '2025-12-31')],
    [('2024-07-01', '2025-06-30'), ('2024-07-01', '2025-06-30')],
])
def test_rendered_ambiguous_periods_do_not_choose_a_winner(rendered_vault, bounds):
    client, root, _ = rendered_vault
    payload = {'schema_version': 1, 'currency': 'EUR', 'periods': [
        financial_period(*bounds[0], '444.44'),
        financial_period(*bounds[1], '555.55')]}
    (root / 'summary.json').write_text(json.dumps(payload))
    for route in ['', '/grand-livre', '/payroll']:
        page = visible(client, '/vault/app' + route + '?year=2024&period=2024-07-01_2025-06-30')
        assert 'Multiple financial periods' in page.text_content()
        assert '€444.44' not in page.text_content() and '€555.55' not in page.text_content()
        assert 'Before-fiscal' not in page.text_content() and '€20,240' not in page.text_content()
    page = visible(client, '/vault/app?year=2024')
    for start, end in bounds:
        assert f'{vault_ui._day(start)} – {vault_ui._day(end)}' in page.text_content()


def test_rendered_unassigned_documents_are_separate(rendered_vault):
    client, _, _ = rendered_vault
    for route in ['', '/documents', '/tva']:
        page = visible(client, '/vault/app' + route + '?year=2023')
        group = page.xpath('//section[@aria-label="Documents without an assigned year"]')[0]
        assert 'unassigned.pdf' in group.text_content()
        assert 'vat_tva-2023' not in group.text_content()
        assert 'vat_tva-2023' in page.text_content() and 'vat_tva-2024' not in page.text_content()
