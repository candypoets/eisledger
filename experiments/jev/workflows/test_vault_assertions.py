import pytest
from vault_assertions import verify_generated_downloads, verify_ledger_projection


def test_generated_artifacts_require_matching_path_and_bytes():
    events = [{'kind': 'vault.artifact_published', 'bucket': 'finalized',
               'content': {'artifacts': [{'path': 'reports/a.pdf', 'sha256': 'digest'}]}}]
    assert verify_generated_downloads(events, [{'path': 'reports/a.pdf', 'sha256': 'digest'}]) == 1
    with pytest.raises(AssertionError):
        verify_generated_downloads(events, [{'path': 'reports/other.pdf', 'sha256': 'digest'}])


def test_equal_row_counts_do_not_hide_stale_ledger_values_or_duplicates():
    account = {'id': 1, 'code': '100', 'name': 'Account'}
    native = dict(date='2025-01-01', move_name='M/1', account_id=[1, 'Account'],
                  partner_id=False, name='Entry', debit=10.0, credit=0.0,
                  balance=10.0, currency_id=[1, 'EUR'])
    public = dict(date='2025-01-01', move='M/1', account_code='100', account_name='Account',
                  partner='', label='Entry', debit=10.0, credit=0.0, balance=10.0, currency='EUR')
    assert verify_ledger_projection([public], [native], [account]) == 1
    with pytest.raises(AssertionError):
        verify_ledger_projection([{**public, 'debit': 9.0}], [native], [account])
    with pytest.raises(AssertionError):
        verify_ledger_projection([public, public], [native, {**native, 'move_name': 'M/2'}], [account])
