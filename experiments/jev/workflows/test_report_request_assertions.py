from report_request_assertions import missing_requested_reports


def test_explicit_vat_request_cannot_disappear_behind_successful_annual_scope():
    events = [{'kind': 'vault.scope_requested', 'content': {'request': {'kind': 'year_end'}}}]
    assert missing_requested_reports(events, ['vat', 'year_end']) == ['vat']
    events.append({'kind': 'vault.scope_requested', 'content': {'request': {'kind': 'vat'}}})
    assert missing_requested_reports(events, ['vat', 'year_end']) == []
