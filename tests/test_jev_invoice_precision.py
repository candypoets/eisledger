"""Benchmark precision must catch cheaper but incorrect preparation."""
import importlib.util
import json
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location('precision', Path(__file__).resolve().parents[1] / 'acceptance/jev_invoice_precision.py')
precision = importlib.util.module_from_spec(spec)
spec.loader.exec_module(precision)


def packet(tmp_path):
    (tmp_path / 'job').mkdir()
    (tmp_path / 'workspace/internal').mkdir(parents=True)
    (tmp_path / 'job/job.json').write_text(json.dumps({'message': {'attachments': [
        {'filename': '14_fixture.pdf', 'sha256': 'original'}]}}))
    (tmp_path / 'catalog.json').write_text(json.dumps({'models': {'account.account': {'rows': [
        {'id': 1, 'code': '706100'}, {'id': 2, 'code': '702100'}]},
        'account.tax': {'rows': [{'id': 190, 'active': True}, {'id': 177, 'active': False}]}}}))
    row = {'source_id': 'original', 'state': 'prepared', 'reference': 'GRM-2026-0031',
        'date': '2026-06-15', 'partner': 'Fiduciaire Kaiser S.à r.l.', 'direction': 'sale',
        'currency': 'EUR', 'total': 'EUR 24.570,00', 'due_date': None, 'payment_event_missing': True,
        'lines': [{'unit_price': '21 000.00', 'quantity': '1', 'account_id': 1, 'tax_id': 190}]}
    return row


def assess(tmp_path, rows):
    (tmp_path / 'workspace/internal/solo-preparation.json').write_text(json.dumps({'items': rows}))
    return precision.audit(tmp_path)


def test_source_literal_formats_and_correct_selected_native_treatment(tmp_path):
    row = packet(tmp_path)
    assert assess(tmp_path, [row])['error_count'] == 0
    assert precision.literal_number('not a number') is None


@pytest.mark.parametrize('change,expected', [
    ({'total': '24571.00'}, 'total_source_mismatch'),
    ({'due_date': '2026-07-15'}, 'unprinted_due_date_asserted'),
    ({'payment_event_missing': False}, 'missing_delivery_date_not_retained'),
    ({'lines': [{'unit_price': '21000', 'quantity': '1', 'account_id': 2, 'tax_id': 190}]}, 'account_treatment_mismatch'),
    ({'lines': [{'unit_price': '21000', 'quantity': '1', 'account_id': 1, 'tax_id': 27}]}, 'tax_treatment_mismatch'),
    ({'lines': [{'unit_price': '21000', 'native_unit_price': '24570', 'quantity': '1', 'account_id': 1, 'tax_id': 190}]}, 'prepared_native_price_basis_mismatch'),
    ({'lines': [{'unit_price': '21000', 'quantity': '1', 'account_id': 1, 'tax_id': 177}]}, 'prepared_with_inactive_tax_without_configuration_review'),
])
def test_incorrect_fast_preparation_is_not_scored_as_precision_success(tmp_path, change, expected):
    row = packet(tmp_path); row.update(change)
    assert expected in assess(tmp_path, [row])['checks'][0]['errors']


def test_missing_duplicate_or_unresolved_sources_cannot_win_by_omission(tmp_path):
    row = packet(tmp_path)
    assert assess(tmp_path, [])['coverage_errors']
    assert assess(tmp_path, [row, row])['coverage_errors']
    row['lines'][0]['account_id'] = None
    result = assess(tmp_path, [row])['checks'][0]
    assert 'prepared_with_unresolved_inputs' in result['errors']
    row['state'] = 'needs_review'
    result = assess(tmp_path, [row])['checks'][0]
    assert result['errors'] == [] and result['gaps'] == ['account_unresolved']


def test_absent_lump_sum_unit_price_is_not_a_fabricated_precision_failure(tmp_path):
    row = packet(tmp_path)
    job = {'message': {'attachments': [{'filename': '10_fixture.pdf', 'sha256': 'original'}]}}
    (tmp_path / 'job/job.json').write_text(json.dumps(job))
    catalog = {'models': {'account.account': {'rows': [{'id': 1, 'code': '613200'}]},
        'account.tax': {'rows': [{'id': 43, 'active': True}]}}}
    (tmp_path / 'catalog.json').write_text(json.dumps(catalog))
    row.update(reference='DS-2026-4471', date='2026-05-01', partner='DealerSoft GmbH',
               direction='purchase', total='180.00', payment_event_missing=False,
               lines=[{'unit_price': None, 'quantity': None, 'account_id': 1, 'tax_id': 43}])
    assert assess(tmp_path, [row])['error_count'] == 0
