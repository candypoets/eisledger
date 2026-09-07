from eisledger.email_template import render_agent_reply


def test_reply_escapes_untrusted_content_and_preserves_secure_link():
    html = render_agent_reply(
        subject='<img src=x>', body='Hello <script>alert(1)</script>\n\nNext step',
        company='A & B', recipient='owner@example.com',
        ledger_url='https://example.com/v/token?a=1&b=2', expiry_minutes=17,
    )
    assert '<script>' not in html
    assert '<img src=x>' not in html
    assert '&lt;script&gt;' in html
    assert 'A &amp; B' in html
    assert 'href="https://example.com/v/token?a=1&amp;b=2"' in html
    assert 'expires in 17 minutes' in html
    assert 'Open your Ledger' in html
    assert 'Marie' not in html
    assert '18 September' not in html


def test_line_breaks_survive_without_css_whitespace_support():
    html = render_agent_reply(subject='Update', body='First\r\nSecond\r\n\r\nThird',
                              company='Company', recipient='owner@example.com',
                              ledger_url='https://example.com/v/token', expiry_minutes=60)
    assert 'First<br>Second' in html
    assert 'white-space:pre-wrap' not in html
    assert '<!--[if mso]>' in html


def test_missing_or_unsafe_link_has_no_button():
    for url in (None, 'javascript:alert(1)', 'https://[invalid',
                'https://user:password@example.com/v/token',
                'https://example.com/\n/token'):
        html = render_agent_reply(subject='Update', body='Done', company='Company',
                                  recipient='owner@example.com', ledger_url=url,
                                  expiry_minutes=60)
        assert 'Open your Ledger' not in html
        assert 'href=' not in html
        assert 'unavailable in this email' in html
