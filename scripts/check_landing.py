"""Check a locally served landing: uv run --with playwright python scripts/check_landing.py URL."""
from pathlib import Path
import argparse
from urllib.parse import parse_qs, urlsplit
from playwright.sync_api import sync_playwright


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('url', help='Local nginx preview URL')
    parser.add_argument('--screenshots', type=Path)
    args = parser.parse_args()
    assert urlsplit(args.url).hostname in {'localhost', '127.0.0.1'}, 'Use an isolated local preview'
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.on('console', lambda message: errors.append(message.text) if message.type == 'error' else None)
        response = page.goto(args.url)
        assert response.status == 200
        policy = response.headers['content-security-policy']
        assert "script-src 'self'" in policy and 'unsafe-inline' not in policy
        assert page.locator('script:not([src]), [style]').count() == 0
        text = page.locator('body').inner_text()
        assert '__EISLEDGER_MAIL_ADDRESS__' not in text and 'books@eisledger.com' not in text
        assert 'Human review: not started.' in text
        assert 'Coming next in Review' in text
        assert '24/7' in text and 'Vault' not in text
        for width in (320, 390, 768, 1440):
            page.set_viewport_size({'width': width, 'height': 1000})
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), width
            if args.screenshots:
                args.screenshots.mkdir(parents=True, exist_ok=True)
                page.screenshot(path=str(args.screenshots / f'landing-{width}.png'), full_page=True)
        for key, filename in [('payroll', 'august-payroll-changes.pdf'), ('letter', 'government-letter.pdf'), ('invoice', 'supplier-invoice.pdf')]:
            button = page.locator(f'[data-example="{key}"]')
            button.focus()
            page.keyboard.press('Enter')
            assert button.get_attribute('aria-pressed') == 'true'
            assert page.locator('#example-file').inner_text() == filename
            assert page.locator('[data-example][aria-pressed="true"]').count() == 1
        total = page.locator('#price-total')
        assert total.inner_text() == '€399/year'
        page.locator('#price-tva').uncheck()
        assert total.inner_text() == '€299/year'
        page.locator('#price-employees').fill('2')
        assert total.inner_text() == '€659/year'
        page.locator('#price-tva').check()
        assert total.inner_text() == '€759/year'
        for bad in ('', '-1', '1.5', '1001'):
            page.locator('#price-employees').fill(bad)
            assert page.locator('#price-employees').get_attribute('aria-invalid') == 'true'
            assert total.inner_text() == 'Enter a whole employee count'
        page.locator('#price-employees').fill('1000')
        assert total.inner_text() == '€180,399/year'
        assert page.locator('#price-employees').get_attribute('aria-invalid') is None
        question = page.locator('.questions summary').first
        question.focus()
        page.keyboard.press('Enter')
        assert question.locator('..').get_attribute('open') is not None
        for link in page.locator('a[href^="mailto:"]').all():
            href = link.get_attribute('href')
            assert '__EISLEDGER' not in href
            fields = parse_qs(urlsplit(href).query)
            assert fields['subject'] == ['Accounting for my company']
            body = fields['body'][0]
            assert body.startswith('Hello Eisledger,\r\n\r\n')
            assert 'Company name (if already established):' in body
            assert 'What I need help with:' in body
            assert 'Any relevant deadline:' in body
            assert 'My name:' in body
        page.emulate_media(reduced_motion='reduce')
        assert page.locator('html').evaluate('(e)=>getComputedStyle(e).scrollBehavior') == 'auto'
        page.goto(args.url)
        page.keyboard.press('Tab')
        assert page.locator('.skip').evaluate('(e)=>e===document.activeElement')
        assert not errors, errors
        browser.close()
    print('Landing checks passed: four widths, examples, pricing/invalid inputs, FAQ, keyboard, reduced motion, CSP and mailbox substitution.')


if __name__ == '__main__':
    main()
