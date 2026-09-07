import pytest
from lxml import html
from eisledger import vault_ui


def context(**overrides):
    return {'selected': '2024', 'years': ['2024'], 'period_status': 'available',
            'date_from': '2024-07-01', 'date_to': '2025-06-30', **overrides}


@pytest.mark.parametrize('renderer', [
    lambda c: vault_ui.render_index({}, None, year_context=c),
    lambda c: vault_ui.render_documents({}, year_context=c),
    lambda c: vault_ui.render_ledger({}, year_context=c),
    lambda c: vault_ui.render_account({}, year_context=c),
    lambda c: vault_ui.render_payroll({}, year_context=c),
    lambda c: vault_ui.render_company({}, year_context=c),
    lambda c: vault_ui.render_document_section('tva', {}, year_context=c),
])
def test_exact_period_is_heading_metadata_not_shell_banner(renderer):
    page = html.fromstring(renderer(context()))
    notice = page.xpath('//p[@class="year-period"]')
    assert len(notice) == 1
    assert notice[0].text_content() == '1 July 2024 – 30 June 2025'
    assert notice[0].getprevious().get('id') == 'page-title'
    assert notice[0].xpath('ancestor::main')
    assert not page.xpath('/html/body/p[contains(@class,"year-period")]')


@pytest.mark.parametrize('status, wording', [
    ('ambiguous', 'Multiple financial periods are on file'),
    ('unavailable', 'Exact financial period dates are unavailable'),
])
def test_unresolved_period_warning_stays_visible_beside_heading(status, wording):
    page = html.fromstring(vault_ui.render_documents({}, year_context=context(
        period_status=status, date_from=None, date_to=None)))
    notice = page.xpath('//p[contains(@class,"year-period-warning")]')[0]
    assert wording in notice.text_content()
    assert 'Year 2024' in notice.text_content()
    assert notice.getprevious().get('id') == 'page-title'
    assert notice.get('role') == 'note'


def test_ambiguous_status_cannot_be_hidden_by_present_dates():
    notice = vault_ui._year_notice(context(period_status='ambiguous'))
    assert 'Multiple financial periods' in notice
