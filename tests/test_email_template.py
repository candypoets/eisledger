from eisledger.email_template import render_agent_reply


def test_all_outbound_kinds_use_brand_without_changing_address(tmp_path):
    from email import policy
    from email.parser import BytesParser

    from eisledger.workspace import WorkspaceManager

    workspace = WorkspaceManager(tmp_path, tmp_path)
    common = dict(
        outbound_id="mail_brand", sender="eisledger@eisledger.example",
        recipient="owner@example.com", subject="Update", body="Done",
        external_message_id="<brand@example.com>",
    )
    verification = workspace.write_verification_outbound(
        **common, in_reply_to="<source@example.com>"
    )
    vault = workspace.write_vault_outbound(**common)
    # Only the tenant outbox is needed for this isolated serialization test.
    tenant = workspace.workspace("tnt_brand")
    (tenant / "outbox").mkdir(parents=True)
    reply = workspace.write_outbound(
        **common, tenant_id="tnt_brand", in_reply_to="<source@example.com>",
        references=(), html_body="<p>Done</p>",
    )
    for raw in (
        workspace.read_control_mail(verification),
        workspace.read_control_mail(vault),
        workspace.read_outbound("tnt_brand", reply),
    ):
        message = BytesParser(policy=policy.default).parsebytes(raw)
        assert str(message["From"]) == "Eisledger <eisledger@eisledger.example>"
        assert message["From"].addresses[0].addr_spec == common["sender"]
        assert str(message["To"]) == common["recipient"]
        assert message["Reply-To"] is None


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


def test_internal_tenant_placeholder_never_appears_in_reply_html():
    internal = 'Eisledger tenant tnt_2ed6d998614f1cc1d121'
    html = render_agent_reply(subject='Update', body='Received your documents.',
                              company=internal, recipient='owner@example.com',
                              ledger_url=None, expiry_minutes=60)
    assert internal not in html
    assert '$company' not in html
    assert 'Received your documents.' in html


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
