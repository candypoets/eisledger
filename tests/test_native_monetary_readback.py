"""Source comparison delegates every rounding decision to native Odoo methods."""
from datetime import date
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('native_readback', ROOT / 'odoo_addons/l10n_lu_ecdf_base/services/workbench.py')
service = importlib.util.module_from_spec(spec)
spec.loader.exec_module(service)


class Currency:
    def __init__(self, identifier=126, rounding=0.01, decimal_places=2, comparison=0,
                 rounded_source=None):
        self.id = identifier
        self.rounding = rounding
        self.decimal_places = decimal_places
        self.comparison = comparison
        self.calls = []
        self.round_calls = []
        self.rounded_source = rounded_source

    def __len__(self):
        return 1

    def compare_amounts(self, actual, wanted):
        self.calls.append((actual, wanted))
        return self.comparison

    def round(self, wanted):
        self.round_calls.append(wanted)
        # Stub a native return value; no rounding formula is implemented here.
        return wanted if self.rounded_source is None else self.rounded_source


class Monetary:
    type = 'monetary'
    # Native fields may leave this None: get_currency_field owns resolution.
    currency_field = None

    def __init__(self, column_value, selector='currency_id'):
        self.column_value = column_value
        self.selector = selector
        self.calls = []

    def get_currency_field(self, record):
        assert record.singletons_checked > 0
        self.calls.append(('get_currency_field', record.id))
        return self.selector

    def convert_to_column(self, wanted, record):
        assert record.singletons_checked > 0
        self.calls.append(('convert_to_column', wanted, record.id))
        return self.column_value


class Record:
    _name = 'account.move'
    id = 33

    def __init__(self, definition, currency=None, company_currency=None):
        self._fields = {'amount': definition, 'currency_id': object(), 'company_currency_id': object()}
        self.values = {'currency_id': currency, 'company_currency_id': company_currency}
        self.singletons_checked = 0

    def ensure_one(self):
        self.singletons_checked += 1

    def __getitem__(self, field):
        return self.values[field]


@pytest.mark.parametrize('actual,wanted,column', [
    (435.90000000000003, 435.9, '435.90'),
    (72.60000000000001, 72.6, '72.60'),
    (0.0, 0, '0.00'),
    (-12.340000000000002, -12.34, '-12.34'),
])
def test_native_comparison_handles_binary_tails_with_original_readback_evidence(actual, wanted, column):
    currency, field = Currency(), Monetary(column)
    record = Record(field, currency)
    result = service.compare_readback(record, 'amount', actual, wanted)
    assert result['equal'] and result['source_precision_valid']
    assert result['actual'] == actual and result['wanted'] == wanted
    assert result['currency_id'] == 126 and result['currency_field'] == 'currency_id'
    assert result['currency_rounding'] == 0.01 and result['currency_decimal_places'] == 2
    assert currency.calls == [(actual, wanted)]
    assert currency.round_calls == [wanted]
    assert field.calls == [('get_currency_field', 33), ('convert_to_column', wanted, 33)]
    assert json.loads(service.canonical(result)) == result


def test_full_peugeot_source_discrepancy_remains_failed_even_when_native_currency_available():
    currency = Currency(comparison=1)
    result = service.compare_readback(Record(Monetary('522.86'), currency), 'amount', 523.08, 522.86)
    assert not result['equal'] and result['source_precision_valid']
    assert result['actual'] == 523.08 and result['wanted'] == 522.86
    assert result['native_comparison'] == 1
    assert result['reason'] == 'native_monetary_readback_differs_from_source'
    assert currency.calls == [(523.08, 522.86)]


def test_company_currency_selector_does_not_use_foreign_document_currency():
    document_currency = Currency(identifier=41, rounding=0.001, decimal_places=3)
    company_currency = Currency(identifier=126)
    field = Monetary('2351.60', selector='company_currency_id')
    result = service.compare_readback(Record(field, document_currency, company_currency), 'amount', 2351.6000000000004, 2351.6)
    assert result['equal'] and result['currency_id'] == 126
    assert company_currency.calls == [(2351.6000000000004, 2351.6)] and document_currency.calls == []


def test_foreign_currency_precision_is_native_and_never_replaced_by_company_precision():
    document_currency = Currency(identifier=41, rounding=0.001, decimal_places=3)
    company_currency = Currency(identifier=126, comparison=1)
    result = service.compare_readback(Record(Monetary('72.604'), document_currency, company_currency), 'amount', 72.604, 72.604)
    assert result['equal'] and result['currency_decimal_places'] == 3
    assert document_currency.calls == [(72.604, 72.604)] and company_currency.calls == []


@pytest.mark.parametrize('wanted,column', [(72.604, '72.60'), (0.006, '0.01'), (72.63, '72.65')])
def test_more_than_native_source_precision_blocks_before_any_currency_comparison(wanted, column):
    currency, field = Currency(), Monetary(column)
    result = service.compare_readback(Record(field, currency), 'amount', wanted, wanted)
    assert not result['equal'] and not result['source_precision_valid']
    assert result['reason'] == 'source_monetary_precision_requires_review'
    assert result['native_source_column_value'] == column and currency.calls == []


def test_native_column_representation_can_preserve_trailing_zeros_without_independent_rounding():
    currency = Currency()
    result = service.compare_readback(Record(Monetary('72.600'), currency), 'amount', 72.60000000000001, 72.6)
    assert result['equal'] and result['source_precision_valid']


def test_currency_quantum_source_disagreement_is_not_hidden_by_matching_sql_decimal_scale():
    # Supplied native outputs: the source would round to72.65 under0.05,
    # and column conversion formats that rounded value with two decimals.
    currency = Currency(rounding=0.05, decimal_places=2, rounded_source=72.65, comparison=0)
    field = Monetary('72.65')
    result = service.compare_readback(Record(field, currency), 'amount', 72.65, 72.63)
    assert not result['equal'] and result['reason'] == 'source_monetary_precision_requires_review'
    assert result['native_rounded_source_value'] == 72.65
    assert result['native_source_column_value'] == '72.65'
    assert currency.round_calls == [72.63] and currency.calls == []
    assert field.calls[-1] == ('convert_to_column', 72.65, 33)


def test_native_rounded_binary_tail_is_canonicalized_by_native_column_conversion():
    currency = Currency(rounded_source=72.60000000000001)
    field = Monetary('72.60')
    result = service.compare_readback(Record(field, currency), 'amount', 72.60000000000001, 72.6)
    assert result['equal'] and result['source_precision_valid']
    assert result['native_rounded_source_value'] == 72.60000000000001
    assert field.calls[-1] == ('convert_to_column', 72.60000000000001, 33)


@pytest.mark.parametrize('native_rounded_source', [float('nan'), float('inf'), True, '72.60'])
def test_invalid_native_rounding_output_blocks_before_column_conversion(native_rounded_source):
    currency = Currency(rounded_source=native_rounded_source)
    field = Monetary('72.60')
    result = service.compare_readback(Record(field, currency), 'amount', 72.6, 72.6)
    assert not result['equal'] and result['reason'] == 'native_monetary_source_rounding_invalid'
    assert field.calls == [('get_currency_field', 33)] and currency.calls == []
    service.canonical(result)


@pytest.mark.parametrize('actual,wanted', [(True, 1), (1, False), (float('nan'), 1),
    (1, float('inf')), (float('-inf'), 1), (1, '1.00'), (1, None), (10**400, 1)])
def test_invalid_boolean_nonfinite_or_untyped_amounts_fail_with_json_safe_evidence(actual, wanted):
    currency, field = Currency(), Monetary('1.00')
    result = service.compare_readback(Record(field, currency), 'amount', actual, wanted)
    assert not result['equal'] and result['reason'] == 'monetary_readback_requires_finite_numbers'
    assert currency.calls == [] and field.calls == []
    service.canonical(result)


@pytest.mark.parametrize('missing', ['selector', 'field', 'currency', 'multiple'])
def test_missing_or_ambiguous_native_currency_fails_closed_without_fallback(missing):
    field = Monetary('1.00')
    record = Record(field, Currency(), Currency(identifier=42))
    if missing == 'selector':
        field.selector = None
    elif missing == 'field':
        del record._fields['currency_id']
    elif missing == 'currency':
        record.values['currency_id'] = None
    else:
        record.values['currency_id'] = [Currency(), Currency(identifier=43)]
    result = service.compare_readback(record, 'amount', 1, 1)
    assert not result['equal'] and result['reason'].startswith('native_monetary_currency')
    assert record.values['company_currency_id'].calls == []


@pytest.mark.parametrize('rounding', [0, -0.01, float('nan')])
def test_invalid_native_precision_is_an_explicit_blocker(rounding):
    currency = Currency(rounding=rounding)
    result = service.compare_readback(Record(Monetary('1.00'), currency), 'amount', 1, 1)
    assert not result['equal'] and result['reason'] == 'native_monetary_currency_precision_invalid'
    assert currency.calls == []
    service.canonical(result)


def test_invalid_native_comparison_result_cannot_pass_as_false_equals_zero():
    currency = Currency(comparison=False)
    result = service.compare_readback(Record(Monetary('1.00'), currency), 'amount', 1, 1)
    assert not result['equal'] and result['reason'] == 'native_monetary_comparison_invalid'


@pytest.mark.parametrize('decimal_places', [None, False, -1, float('nan')])
def test_missing_or_invalid_native_decimal_metadata_is_not_guessed(decimal_places):
    currency = Currency(decimal_places=decimal_places)
    result = service.compare_readback(Record(Monetary('1.00'), currency), 'amount', 1, 1)
    assert not result['equal'] and result['reason'] == 'native_monetary_currency_precision_invalid'
    assert currency.calls == []
    service.canonical(result)


@pytest.mark.parametrize('kind,actual,wanted,equal', [
    ('float', 72.60000000000001, 72.6, False),
    ('float', 72.6, 72.6, True),
    ('char', '000123', '123', False),
    ('date', date(2026, 10, 2), '2026-10-02', True),
    ('many2one', 7, 7, True),
])
def test_nonmonetary_values_keep_exact_normalized_comparison(kind, actual, wanted, equal):
    definition = SimpleNamespace(type=kind)
    result = service.compare_readback(Record(definition), 'amount', actual, wanted)
    assert result['equal'] is equal and result['method'] == 'exact'
    assert 'currency_id' not in result
