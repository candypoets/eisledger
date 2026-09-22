"""Reject a false reconciliation pass even when invoice/bank totals match."""
import copy
import importlib.util
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location('event_links', Path(__file__).resolve().parents[1] / 'experiments/jev/workflows/verify_event_links.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def example():
    event = {'id': 'resolved', 'kind': 'invoice.reconciled', 'bucket': 'finalized', 'tags': {'run_id': 'current'},
             'content': {'moveId': 10, 'applied': [{'bankLineId': 20, 'reconciliation': {'item_ids': [30], 'partial': True}}]}}
    native = {'bank': [{'id': 20, 'move_id': [40, 'Bank move']}], 'journalItems': [
        {'id': 30, 'move_id': [10, 'Invoice'], 'matched_debit_ids': [], 'matched_credit_ids': [50]},
        {'id': 41, 'move_id': [40, 'Bank move'], 'matched_debit_ids': [50], 'matched_credit_ids': []}]}
    return event, native


def test_native_link_confirms_actual_counterparts_without_changing_snapshot():
    event, native = example()
    original = copy.deepcopy(native)
    result = module.verify_reconciled_outcomes([event], 'current', native)
    assert result['verifiedLinks'] == result['partialSteps'] == 1
    assert result['links'][0]['nativePartialReconcileIds'] == [50]
    assert result['unverifiedOutcomes'] == []
    assert native == original


@pytest.mark.parametrize('defect', ['different_invoice', 'different_bank_link', 'empty_selection'])
def test_wrong_native_links_never_count_as_reconciled(defect):
    event, native = example()
    if defect == 'different_invoice':
        native['journalItems'][0]['move_id'][0] = 999
    elif defect == 'different_bank_link':
        native['journalItems'][1]['matched_debit_ids'] = [999]
    else:
        event['content']['applied'][0]['reconciliation']['item_ids'] = []
    with pytest.raises(AssertionError):
        module.verify_reconciled_outcomes([event], 'current', native)


def test_prior_outcomes_are_not_rejudged_after_later_reversals():
    event, native = example()
    event['tags']['run_id'] = 'prior'
    native['journalItems'] = []
    assert module.verify_reconciled_outcomes([event], 'current', native)['verifiedLinks'] == 0


def test_unverified_outcome_is_reported_instead_of_counted_as_a_pass():
    event, native = example()
    event['content']['applied'] = []
    result = module.verify_reconciled_outcomes([event], 'current', native)
    assert result['verifiedLinks'] == 0
    assert len(result['unverifiedOutcomes']) == 1


def test_combined_payment_verifies_each_anchored_native_counterpart():
    event, native = example()
    native['bank'][0]['payment_ref'] = 'Customer batch: INV-10 and INV-11'
    native['invoices'] = [{'id': 11, 'ref': 'INV-11'}]
    native['journalItems'].append({'id': 31, 'move_id': [11, 'Second invoice'], 'matched_debit_ids': [], 'matched_credit_ids': [51]})
    native['journalItems'][1]['matched_debit_ids'].append(51)
    event['content']['applied'][0]['reconciliation']['item_ids'].append(31)
    result = module.verify_reconciled_outcomes([event], 'current', native)
    assert [row['invoiceMoveId'] for row in result['links']] == [10, 11]
    native['invoices'][0]['ref'] = 'INV-1'
    with pytest.raises(AssertionError, match='reference anchor'):
        module.verify_reconciled_outcomes([event], 'current', native)
    native['invoices'][0]['ref'] = 'INV-11'
    native['journalItems'][-1]['matched_credit_ids'] = [999]
    with pytest.raises(AssertionError, match='No native reconciliation link'):
        module.verify_reconciled_outcomes([event], 'current', native)
