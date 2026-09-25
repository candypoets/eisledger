"""Exercise native adapter guards without Odoo or a live database."""
import ast
import re
from datetime import date
from pathlib import Path
from types import SimpleNamespace as NS

ROOT = Path(__file__).resolve().parents[1] / 'odoo_addons/eisledger_bank_reconcile/models'


def function(filename, name):
    tree = ast.parse((ROOT / filename).read_text())
    node = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == name)
    node.decorator_list = []
    namespace = {'re': re}
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(ROOT / filename), 'exec'), namespace)
    return namespace[name]


def test_native_reference_spans_exclude_dates_and_preserve_source_positions():
    spans = function('reconcile_model.py', 'reference_spans')
    text = 'Virement reçu | 18 October 2023 Transaction: TRANSFER-18 Reference: INV-231098'
    result = spans(text, ['18', '2023', 'INV-231098'])
    assert list(result) == ['INV-231098']
    for span in result['INV-231098']:
        assert text.encode()[span['startByte']:span['endByte']].decode() == 'INV-231098'
    assert spans('Balance cashback | 11 July 2023 Transaction: ID-11', ['11']) == {}
    assert '11' in spans('Payment Reference: 11', ['11'])
    assert '11' in spans('Payment invoice 11', ['11'])
    assert spans('Payment INV-11-2023', ['INV-11']) == {}


class Items(list):
    @property
    def ids(self):
        return [item.id for item in self]

    def exists(self):
        return self


def test_cross_currency_requires_explicit_selection_and_native_rate_evidence():
    reconcile = function('bank_statement_line.py', 'eisledger_reconcile_selected')
    eur, usd = NS(name='EUR'), NS(name='USD')
    company = NS(id=1, currency_id=eur)
    item = NS(id=9, company_id=company, parent_state='posted', reconciled=False,
              account_id=NS(account_type='liability_payable'), currency_id=eur,
              amount_residual=-100, date=date(2023, 12, 1))
    items = Items([item])
    requests, writes = [], []
    covered = False

    def coverage(company_id, requested):
        requests.append((company_id, requested))
        return {'status': 'covered' if covered else 'missing'}

    class Env:
        def __getitem__(self, model):
            return NS(browse=lambda ids: items) if model == 'account.move.line' else NS(inspect_coverage=coverage)

    line = NS(ensure_one=lambda: None, _eisledger_lock=lambda: None,
              _eisledger_lock_items=lambda rows: None, is_reconciled=False, env=Env(),
              foreign_currency_id=False, currency_id=usd, company_id=company,
              amount=-110, date=date(2023, 12, 19),
              _eisledger_apply_match=lambda selection: writes.append(selection) or {'status': 'reconciled_native'})
    assert reconcile(line, 9)['reason'] == 'selected_item_no_longer_eligible'
    assert not writes
    assert reconcile(line, 9, allow_cross_currency=True)['reason'] == 'cross_currency_rate_coverage_missing'
    assert not writes
    covered = True
    result = reconcile(line, 9, allow_cross_currency=True)
    assert result['status'] == 'reconciled_native'
    assert writes == [{'amls': items}]
    assert requests[-1] == (1, [{'currency': 'USD', 'date_from': '2023-12-19'}])
    item.company_id = NS(id=2, currency_id=eur)
    assert reconcile(line, 9, allow_cross_currency=True)['reason'] == 'selected_item_no_longer_eligible'
    assert len(writes) == 1


def fee_fixture():
    allocate = function('bank_statement_line.py', '_eisledger_allocate_confirmed_fee')
    allocate.__globals__['UserError'] = ValueError
    company = NS(currency_id=NS(id=1, compare_amounts=lambda a, b: 0 if a == b else 1))

    class Account:
        company_id = company
        deprecated = False
        account_type = 'expense'
        def exists(self): return self
        def __len__(self): return 1
    account = Account()
    class Env:
        def __getitem__(self, model):
            assert model == 'account.account'
            return NS(browse=lambda id: account)
    calls = []
    line = NS(company_id=company, env=Env(), reconcile_data_info={'data': [
        {'kind': 'liquidity', 'amount': -101.25},
        {'kind': 'other', 'amount': 100},
        {'kind': 'suspense', 'amount': 1.25, 'reference': 'native-residual'},
    ]}, _process_manual_reconcile_from_line=lambda row: calls.append(('load', row.copy())),
       _onchange_manual_reconcile_vals=lambda: calls.append(('native-recompute',)))
    proof = {'full_settlement': True, 'entire_difference_is_fee': True,
             'evidence': [{'eventId': 'hint', 'quote': 'Invoice A fully settled; whole difference is a fee.'}],
             'currency_id': 1, 'amount': 1.25, 'account_id': 40}
    return allocate, line, proof, account, calls


def test_confirmed_fee_uses_native_manual_line_path_without_new_amount_calculation():
    allocate, line, proof, account, calls = fee_fixture()
    allocate(line, proof)
    assert line.manual_reference == 'native-residual'
    assert line.manual_account_id is account
    assert calls == [('load', {'kind': 'suspense', 'amount': 1.25, 'reference': 'native-residual'}), ('native-recompute',)]


def test_fee_refuses_stale_amount_currency_missing_evidence_and_partial_confirmation():
    import pytest
    for patch in [{'amount': 2}, {'currency_id': 2}, {'evidence': []},
                  {'full_settlement': False}, {'entire_difference_is_fee': False}]:
        allocate, line, proof, account, calls = fee_fixture()
        with pytest.raises(ValueError): allocate(line, {**proof, **patch})
        assert not calls
    for attribute, value in [('company_id', NS(id=2)), ('deprecated', True), ('account_type', 'income')]:
        allocate, line, proof, account, calls = fee_fixture()
        setattr(account, attribute, value)
        with pytest.raises(ValueError): allocate(line, proof)
        assert not calls


def test_mixed_allocation_checks_native_remainder_and_distinct_accounts():
    import math
    import pytest
    allocate = function('bank_statement_line.py', '_eisledger_allocate_mixed')
    allocate.__globals__.update(math=math, UserError=ValueError, SettlementBreakdownMismatch=RuntimeError)
    currency = NS(id=1, name='EUR', active=True, _convert=lambda amount, *args: amount,
                  compare_amounts=lambda a, b: 0 if a == b else 1)
    company = NS(id=1, currency_id=currency)
    class Account:
        company_id = company
        deprecated = False
        account_type = 'expense'
        def __init__(self, id): self.id = id
        def exists(self): return self
        def __len__(self): return 1
    accounts = {40: Account(40), 41: Account(41)}
    class Env:
        def __getitem__(self, model):
            if model == 'account.account': return NS(browse=lambda id: accounts[id])
            return NS(with_context=lambda **kw: NS(search=lambda *a, **kw: currency))
    source = 'Fully paid: fee 0.50 EUR, FX loss 0.75 EUR.'
    proof = {'full_settlement': True, 'evidence': [{'eventId': 'h', 'quote': source}],
             'fee': {'amount': .50, 'amount_literal': '0.50', 'currency': 'EUR', 'quote': source, 'hint_id': 'h', 'account_id': 40},
             'fx': {'amount': .75, 'amount_literal': '0.75', 'currency': 'EUR', 'quote': source, 'hint_id': 'h', 'account_id': 41, 'direction': 'loss'}}
    def fixture(remainder):
        calls = []
        line = NS(company_id=company, env=Env(), date=date(2023, 12, 19), manual_in_currency_id=currency,
                  reconcile_data_info={'data': [{'kind': 'suspense', 'amount': 1.25, 'reference': 'native'}]},
                  _process_manual_reconcile_from_line=lambda row: None)
        def recompute():
            calls.append(line.manual_account_id.id)
            line.reconcile_data_info = ({'data': [{'kind': 'suspense', 'amount': remainder, 'reference': 'remainder'}]}
                                        if len(calls) == 1 else {'data': [], 'can_reconcile': True})
        line._onchange_manual_reconcile_vals = recompute
        return line, calls
    line, calls = fixture(.75)
    result = allocate(line, proof)
    assert calls == [40, 41]
    assert result['components'][1]['amount'] == .75
    line, calls = fixture(.80)
    with pytest.raises(RuntimeError, match='disagrees'): allocate(line, proof)
    assert calls == [40]  # Caller savepoint rolls back this transient plan edit.
    line, calls = fixture(.75)
    with pytest.raises(ValueError, match='distinct'):
        allocate(line, {**proof, 'fx': {**proof['fx'], 'account_id': 40}})
    assert not calls
