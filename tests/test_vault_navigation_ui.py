from lxml import html
from eisledger import vault_ui


def test_navigation_names_and_existing_routes():
    page = html.fromstring(vault_ui.render_index({}, None))
    title = page.xpath('//title')[0].text_content()
    assert 'Ledger' in title
    assert 'vault' not in title.lower()
    nav = page.xpath('//nav[@aria-label="Ledger sections"]')[0]
    links = {a.text_content(): a.get('href') for a in nav.xpath('./a')}
    assert links['Overview'] == '/vault/app'
    assert links['Accounting'] == '/vault/app/accounting'
    assert links['Review'] == '/vault/app/needs-review'
    assert list(links) == ['Overview', 'Documents', 'Accounting', 'Review', 'Settings', 'Subscription · €99/year']
    assert 'The vault' not in links and 'The ledger' not in links
    assert nav.xpath('./a[@aria-current="page"]')[0].text_content() == 'Overview'


def test_review_uses_published_documents_and_has_no_future_actions():
    handle = 'doc_0123456789abcdef01234567'
    page = html.fromstring(vault_ui.render_document_section('needs_review', {
        'status': 'available', 'documents': [{'title': 'Unreadable receipt', 'handle': handle}]
    }))
    assert page.xpath('//h1')[0].text_content() == 'Review'
    assert page.xpath('//nav/a[@aria-current="page"]')[0].text_content() == 'Review'
    assert 'Unreadable receipt' in page.text_content()
    assert page.xpath(f'//a[@href="/vault/downloads/{handle}"]')
    assert not page.xpath('//form[not(@action="/vault/logout")]')
    for text in ('Request review and submission', 'Pay now', 'Sign mandate', '€150'):
        assert text not in page.text_content()


def test_accounts_and_correspondence_keep_their_own_active_navigation():
    for label, content in [('Books', vault_ui.render_ledger({})), ('Correspondence', vault_ui.render_document_section('correspondence', {}))]:
        page = html.fromstring(content)
        assert page.xpath('//h1')[0].text_content() == label
        assert page.xpath('//nav[@class="shell secondary-nav"]/a[@aria-current="page"]')[0].text_content() == label
