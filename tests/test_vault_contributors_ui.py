from eisledger.vault_ui import render_company


def contributors(rows=None, **extra):
    return {'schema_version': 1, 'contributors': rows or [], 'csrf_token': 'session-token', 'owner_email': 'owner@example.com', **extra}


def grant(state='active', **extra):
    return {'id': 'con_0123456789abcdef01234567', 'email': 'sender@example.com', 'label': 'Office', 'state': state, 'added_at': '2026-09-07T10:00:00Z', 'last_accepted_mail_at': None, **extra}


def test_contributors_hidden_without_owner_payload():
    page = render_company({}, contributors=None)
    assert 'id="contributors-title"' not in page
    assert 'action="/vault/contributors/' not in page


def test_owner_empty_state_add_form_and_example():
    page = render_company({}, contributors=contributors())
    assert 'No email contributors yet' in page
    assert 'method="post" action="/vault/contributors/add"' in page
    assert 'name="csrf_token" value="session-token"' in page
    assert 'name="email" type="email" required' in page
    assert 'name="label"' in page
    assert 'info@theoffice.example' in page and 'client@eisledger.example' in page
    assert 'eisledger@eisledger.example' in page
    assert 'Access starts immediately' in page
    assert 'Accounting replies and Ledger access stay with owner@example.com' in page
    assert 'Nothing here can be changed' not in page
    assert '<script' not in page.replace('<script src="/vault/assets/year.js" defer></script>', '')


def test_active_and_suspended_rows_have_scoped_remove_forms():
    page = render_company({}, contributors=contributors([grant(), grant('suspended', id='con_second', email='second@example.com')]))
    assert 'action="/vault/contributors/con_second/remove"' in page
    assert 'aria-label="Remove second@example.com"' in page
    assert 'Suspended' in page
    assert 'Remove and add them again' in page
    assert 'Not available' in page
    assert '7 September 2026, 10:00 UTC' in page
    assert 'work already accepted continues and its records remain' in page
    assert page.count('name="csrf_token"') == 3


def test_payload_and_form_values_are_escaped():
    page = render_company({}, contributors=contributors([grant(label='<script>alert(1)</script>')], csrf_token='x"><script>', error='invalid_input', form_values={'email': 'x" autofocus="yes', 'label':'<svg onload=alert(1)>'}))
    assert '<script>' not in page
    assert '<svg onload' not in page
    assert '&lt;script&gt;' in page
    assert 'role="alert"' in page
    assert 'autofocus="yes"' not in page


def test_limit_and_missing_csrf_do_not_offer_add():
    page = render_company({}, contributors=contributors([grant(id=f'con_{i}') for i in range(20)]))
    assert 'limit of 20' in page
    assert 'action="/vault/contributors/add"' not in page
    page = render_company({}, contributors=contributors([grant()], csrf_token=None))
    assert 'Contributor management is temporarily unavailable' in page
    assert 'action="/vault/contributors/' not in page


def test_missing_dates_are_not_presented_as_no_accepted_mail():
    page = render_company({}, contributors=contributors([grant(added_at=None, last_accepted_mail_at=None)]))
    assert page.count('Not available') == 2
    assert 'No accepted email yet' not in page


def test_contributor_dates_use_utc():
    page = render_company({}, contributors=contributors([grant(last_accepted_mail_at='2026-09-07T00:30:00+02:00')]))
    assert '6 September 2026, 22:30 UTC' in page


def test_validation_failure_preserves_current_grants_and_entered_values():
    page = render_company({}, contributors=contributors([grant()], error='contributor_limit', form_values={'email':'new@example.com','label':'New sender'}))
    assert 'sender@example.com' in page
    assert 'value="new@example.com"' in page
    assert 'value="New sender"' in page
    assert 'role="alert"' in page
    assert 'Remove one before adding another' in page
    assert 'name="csrf_token" value="session-token"' in page
