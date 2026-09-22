import pytest
from repair_retail_statement_fixture import canonical_date


def test_fixture_dates_are_normalized_before_monthly_membership_checks():
    assert canonical_date('2025-01-8') == '2025-01-08'
    assert '2025-01-01' <= canonical_date('2025-01-8') <= '2025-01-31'
    assert canonical_date('2024-2-29') == '2024-02-29'
    with pytest.raises(ValueError):
        canonical_date('2025-2-29')
    with pytest.raises(ValueError):
        canonical_date('2025-01')
