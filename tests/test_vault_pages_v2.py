import json
from lxml import html
from test_vault_summary_ui import rendered_vault  # noqa: F401


def test_native_document_filters_are_year_scoped_and_escaped(rendered_vault):
    client, root, _ = rendered_vault
    response = client.get('/vault/app/documents?year=2023&q=vat_tva&kind=vat_tva')
    tree = html.fromstring(response.text)
    text = tree.xpath('//main')[0].text_content()
    assert 'vat_tva-2023' in text and 'vat_tva-2024' not in text
    assert 'annual_accounts-2023' not in text
    assert tree.xpath('//details[@class="document-record"]')
    assert tree.xpath('//form[@class="year-picker"]/input[@name="q"][@value="vat_tva"]')
    assert tree.xpath('//form[@class="document-tools"]/input[@name="year"][@value="2023"]')
    assert "default-src 'none'" in response.headers['content-security-policy']
    assert not tree.xpath('//script[not(@src="/vault/assets/year.js")]')
    response = client.get('/vault/app/documents', params={'year': '2023', 'q': '"><script>alert(1)</script>'})
    assert 'No matching documents' in response.text
    assert not html.fromstring(response.text).xpath('//script[not(@src="/vault/assets/year.js")]')
    assert 'No matching documents' in client.get('/vault/app/documents?kind=unknown').text


def test_accounting_reads_real_period_data_and_preserves_complete_routes(rendered_vault):
    client, root, _ = rendered_vault
    page = html.fromstring(client.get('/vault/app/accounting?year=2023').text)
    text = page.xpath('//main')[0].text_content()
    assert '€111.11' in text and '€222.22' not in text
    assert 'Only-2023' in text and 'Before-fiscal' not in text
    assert 'Professional review: unavailable' in text
    assert 'Submission: unavailable' in text
    for route in ('grand-livre', 'tva', 'payroll', 'year-end'):
        link = f'/vault/app/{route}?year=2023'
        assert link in page.xpath('//a/@href')
        assert client.get(link).status_code == 200
    assert not page.xpath('//form[not(@method="get") and not(@action="/vault/logout")]')
    client.cookies.clear()
    assert client.get('/vault/app/accounting').status_code == 401


def test_correspondence_does_not_invent_explanation_deadlines_or_entry_links(rendered_vault):
    client, root, _ = rendered_vault
    doc = {'title': 'Authority request', 'category': 'correspondence', 'year': 2023,
           'handle': 'doc_' + 'e' * 24}
    (root / 'correspondence.json').write_text(json.dumps({'documents': [doc]}))
    page = html.fromstring(client.get('/vault/app/correspondence?year=2023').text)
    assert 'Explanation and next steps are not available' in page.text_content()
    assert 'Authority request' in page.text_content()
    assert page.xpath('//nav[@aria-label="Document sections"]/a[@aria-current="page"]')[0].text_content() == 'Correspondence'
    assert not page.xpath('//a[contains(@href,"/accounts/")]')


def test_accounting_missing_sources_and_company_currency_are_explicit(rendered_vault):
    client, root, _ = rendered_vault
    payload = json.loads((root / 'grand_livre.json').read_text())
    payload['entries'][0]['currency'] = 'USD'
    (root / 'grand_livre.json').write_text(json.dumps(payload))
    text = html.fromstring(client.get('/vault/app/accounting?year=2023').text).xpath('//main')[0].text_content()
    assert 'Debit €1.00' in text and 'USD' not in text
    manifest = json.loads((root / 'manifest.json').read_text())
    for key in ('summary', 'documents', 'grand_livre'):
        del manifest['views'][key]
    (root / 'manifest.json').write_text(json.dumps(manifest))
    text = html.fromstring(client.get('/vault/app/accounting?year=2023').text).xpath('//main')[0].text_content()
    assert 'Supporting document list unavailable' in text
    assert 'Posted entries are unavailable' in text
    assert '0 posted entries' not in text


def test_accounting_payroll_preparation_is_not_submission(rendered_vault):
    client, root, _ = rendered_vault
    payroll = json.loads((root / 'payroll.json').read_text())
    payroll['per_year']['2023']['months'] = [{'month': 6, 'payslips': 2, 'in_preparation': 1, 'declaration_prepared': True}]
    (root / 'payroll.json').write_text(json.dumps(payroll))
    text = html.fromstring(client.get('/vault/app/accounting?year=2023').text).xpath('//main')[0].text_content()
    assert '2 finalized payslips on file' in text
    assert '1 payslips in preparation' in text
    assert 'DECSAL export prepared; submission not established' in text


def test_year_navigation_uses_owned_external_script_without_submit_button(rendered_vault):
    client, _, _ = rendered_vault
    response = client.get('/vault/app/documents?year=2023&q=invoice')
    page = html.fromstring(response.text)
    assert page.xpath('//script[@src="/vault/assets/year.js"][@defer]')
    assert not page.xpath('//script[not(@src)] | //@onchange')
    assert not page.xpath('//form[@class="year-picker"]//button | //noscript')
    csp = response.headers['content-security-policy']
    assert "script-src 'self';" in csp
    assert "script-src-attr 'none'" in csp
    assert "script-src 'unsafe-inline'" not in csp
    asset = client.get('/vault/assets/year.js')
    assert asset.status_code == 200
    assert asset.headers['content-type'].startswith('text/javascript')
    assert asset.headers['x-content-type-options'] == 'nosniff'
