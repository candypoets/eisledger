"""Execute actual native candidate helpers with disposable read-only ORM state."""
import ast
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest


ROOT = Path(__file__).resolve().parents[1]


class UserError(Exception):
    pass


def ident(value):
    return value[0] if isinstance(value, list) and value else value


def domain_match(row, domain):
    def condition(term):
        field, operator, wanted = term
        value = row.get(field, False)
        if operator == '=':
            return ident(value) == wanted
        if operator == 'in':
            return any(item in wanted for item in value) if isinstance(value, list) and field == 'company_ids' else ident(value) in wanted
        if operator == 'ilike':
            return wanted.lower() in value.lower()
        if operator == '>':
            return value > wanted
        raise AssertionError(operator)
    tokens = iter(domain)
    def consume(token):
        if token == '|':
            left, right = consume(next(tokens)), consume(next(tokens))
            return left or right
        if token == '&':
            left, right = consume(next(tokens)), consume(next(tokens))
            return left and right
        return condition(token)
    return all([consume(token) for token in tokens])


class Model:
    def __init__(self, env, name, rows, fields):
        self.env, self.name, self.rows = env, name, rows
        self._fields = dict.fromkeys(fields)
    def with_context(self, **kwargs):
        assert kwargs == {'active_test': False}
        return self
    def search_read(self, domain, fields, order='id', limit=None):
        assert set(fields) <= set(self._fields)
        self.env.calls.append({'model': self.name, 'method': 'search_read', 'domain': domain,
                               'fields': fields, 'limit': limit})
        rows = [row for row in self.rows if domain_match(row, domain)]
        for term in reversed(order.split(',')):
            key, *direction = term.split()
            rows.sort(key=lambda row: row.get(key, False), reverse=direction == ['desc'])
        return [{key: row.get(key, False) for key in ['id', *fields]} for row in rows[:limit]]


class Env(dict):
    def __init__(self):
        super().__init__()
        self.calls = []
    def model(self, name, rows, fields=None):
        self[name] = Model(self, name, rows, fields or sorted({key for row in rows for key in row}))


@pytest.fixture
def native():
    tree = ast.parse((ROOT / 'odoo_addons/l10n_lu_ecdf_base/models/accounting_workbench.py').read_text())
    original = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == 'AccountingWorkbench')
    methods = [node for node in original.body if isinstance(node, ast.FunctionDef)
               and (node.name.startswith('_candidate_') or node.name == 'inspect')]
    for method in methods:
        method.decorator_list = []
    namespace = {'UserError': UserError, 'canonical': lambda value: json.dumps(value, sort_keys=True, separators=(',', ':'))}
    namespace['digest'] = lambda value: hashlib.sha256(namespace['canonical'](value).encode()).hexdigest()
    module = ast.Module(body=[ast.ClassDef(name='Workbench', bases=[], keywords=[], body=methods, decorator_list=[])], type_ignores=[])
    exec(compile(ast.fix_missing_locations(module), '<actual-native-candidates>', 'exec'), namespace)
    workbench, env = namespace['Workbench'](), Env()
    company = SimpleNamespace(id=7, country_id=SimpleNamespace(id=133), _fields={'country_id': None})
    workbench.env, workbench._company = env, lambda: company
    env.model('res.partner', [{'id': 42, 'name': 'Example Vendor', 'vat': False, 'company_id': False, 'country_id': [133, 'Native country']}])
    env.model('account.account', [
        {'id': 10, 'code': 'EX1', 'name': 'Native expense', 'account_type': 'expense', 'company_ids': [7]},
        {'id': 20, 'code': 'AS1', 'name': 'Native asset', 'account_type': 'asset_fixed', 'company_ids': [7]},
        {'id': 70, 'code': 'RE1', 'name': 'Native revenue', 'account_type': 'income', 'company_ids': [7]},
        {'id': 80, 'code': 'NO1', 'name': 'Foreign expense', 'account_type': 'expense', 'company_ids': [99]}])
    env.model('account.move.line', [
        {'id': 1, 'move_id': [501, 'Invoice'], 'move_id.state': 'posted', 'move_id.move_type': 'in_invoice', 'partner_id': [42, 'Vendor'], 'account_id': [10, 'Expense'], 'tax_ids': [1007], 'company_id': 7, 'date': '2026-07-01', 'display_type': 'product'},
        {'id': 2, 'move_id': [501, 'Invoice'], 'move_id.state': 'posted', 'move_id.move_type': 'in_invoice', 'partner_id': [42, 'Vendor'], 'account_id': [10, 'Expense'], 'tax_ids': [1007], 'company_id': 7, 'date': '2026-07-01', 'display_type': 'product'},
        {'id': 3, 'move_id': [502, 'Invoice'], 'move_id.state': 'posted', 'move_id.move_type': 'in_refund', 'partner_id': [42, 'Vendor'], 'account_id': [20, 'Asset'], 'tax_ids': [1007], 'company_id': 7, 'date': '2026-07-02', 'display_type': 'product'},
        {'id': 4, 'move_id': [503, 'Sale'], 'move_id.state': 'posted', 'move_id.move_type': 'out_invoice', 'partner_id': [42, 'Vendor'], 'account_id': [70, 'Revenue'], 'tax_ids': [1008], 'company_id': 7, 'date': '2026-07-03', 'display_type': 'product'},
        {'id': 5, 'move_id': [504, 'Draft'], 'move_id.state': 'draft', 'move_id.move_type': 'in_invoice', 'partner_id': [42, 'Vendor'], 'account_id': [10, 'Expense'], 'tax_ids': [1007], 'company_id': 7, 'date': '2026-07-04', 'display_type': 'product'}])
    tax = {'id': 1007, 'name': 'Ambiguous abbreviated native tax', 'type_tax_use': 'purchase', 'company_id': [7, 'Tenant'],
           'amount': 17, 'amount_type': 'percent', 'active': False, 'description': False,
           'invoice_repartition_line_ids': [301, 302], 'refund_repartition_line_ids': [303], 'price_include': False}
    env.model('account.tax', [tax, {**tax, 'id': 1008, 'name': 'Same rate sales configuration', 'type_tax_use': 'sale'},
                                {**tax, 'id': 1009, 'company_id': [99, 'Foreign company']}])
    env.model('account.tax.repartition.line', [
        {'id': 301, 'tax_id': [1007, 'Native'], 'factor_percent': -100, 'repartition_type': 'tax', 'account_id': [91, 'Native due'], 'tag_ids': [601], 'document_type': 'invoice'},
        {'id': 302, 'tax_id': [1007, 'Native'], 'factor_percent': 100, 'repartition_type': 'tax', 'account_id': [92, 'Native input'], 'tag_ids': [602], 'document_type': 'invoice'},
        {'id': 303, 'tax_id': [1007, 'Native'], 'factor_percent': 100, 'repartition_type': 'base', 'account_id': False, 'tag_ids': [602], 'document_type': 'refund'}])
    env.model('account.account.tag', [{'id': 601, 'name': '-456', 'applicability': 'taxes', 'country_id': [133, 'Native']},
                                     {'id': 602, 'name': '+456', 'applicability': 'taxes', 'country_id': [133, 'Native']}])
    env.model('account.report', [{'id': 701, 'name': 'Installed country return', 'country_id': [133, 'Native']}])
    env.model('account.report.line', [{'id': 801, 'name': 'Native parent', 'parent_id': False, 'report_id': [701, 'Return']},
                                    {'id': 802, 'name': 'Native actual box', 'parent_id': [801, 'Parent'], 'report_id': [701, 'Return']}])
    env.model('account.report.expression', [{'id': 901, 'engine': 'tax_tags', 'formula': '456', 'report_line_id': [802, 'Box']}])
    env.model('account.fiscal.position', [], ['id', 'name', 'tax_ids', 'company_id'])
    env.model('account.fiscal.position.tax', [], ['id', 'position_id', 'tax_src_id', 'tax_dest_id'])
    return SimpleNamespace(workbench=workbench, env=env, company=company)


def inspect(native, **selection):
    return native.workbench.inspect({'candidate_context': {'direction': 'purchase', 'partner_ids': [42], **selection}, 'limit': 10})['candidate_context']


@pytest.mark.parametrize('selection', [{}, {'direction': 'unknown'}, {'direction': 'purchase', 'move_type': 'out_invoice'},
    {'direction': 'sale', 'partner_ids': [True]}, {'direction': 'sale', 'tax_ids': [{}]},
    {'direction': 'purchase', 'partner_name': 'x' * 161}, {'direction': 'purchase', 'account_ids': [1, 1]}])
def test_invalid_operator_selection_stops_before_native_reads(native, selection):
    with pytest.raises(UserError):
        native.workbench.inspect({'candidate_context': selection})
    assert native.env.calls == []


def test_invoice_votes_deduplicate_lines_and_keep_native_direction_company_source(native):
    value = inspect(native)
    assert {(row['account_id'], row['invoice_votes']) for row in value['history']['votes']} == {(10, 1), (20, 1)}
    assert {row['latest_source_record'] for row in value['history']['votes']} == {501, 502}
    query = value['history']['native_query']
    assert ('move_id.move_type', 'in', ['in_invoice', 'in_refund']) in query['domain']
    assert ('company_id', '=', 7) in query['domain']
    assert {row['id'] for row in value['accounts']['records']} == {10, 20}
    assert [row['id'] for row in value['taxes']['records']] == [1007]
    assert value['taxes']['records'][0]['active'] is False
    assert set(row['method'] for row in native.env.calls) == {'search_read'}
    assert len(value['observation_sha256']) == 64


def test_sales_history_and_tax_candidates_keep_correct_direction(native):
    value = inspect(native, direction='sale')
    assert [row['account_id'] for row in value['history']['votes']] == [70]
    assert [row['id'] for row in value['taxes']['records']] == [1008]
    assert value['taxes']['records'][0]['type_tax_use'] == 'sale'


def test_signed_native_tags_repartition_and_report_ancestry_are_configuration_only(native):
    value = inspect(native)
    assert [row['factor_percent'] for row in value['repartitions']['records']] == [-100, 100]
    meanings = value['reporting']['tag_meanings']
    assert [row['signed_name'] for row in meanings] == ['-456', '+456']
    assert meanings[0]['meanings'] == meanings[1]['meanings']
    assert [row['name'] for row in meanings[0]['meanings'][0]['path']] == ['Native parent', 'Native actual box']
    assert meanings[0]['meanings'][0]['expression_id'] == 901
    assert not any('treatment' in row or 'templateMeaning' in row for row in value['taxes']['records'])


def test_refund_selects_refund_native_repartition_without_calculation(native):
    value = inspect(native, move_type='in_refund')
    assert value['repartition_field'] == 'refund_repartition_line_ids'
    assert [row['id'] for row in value['repartitions']['records']] == [303]


def test_native_tag_formula_removes_exactly_one_sign_and_keeps_missing_name_unknown(native):
    native.env['account.account.tag'].rows[0]['name'] = '+-456'
    native.env['account.account.tag'].rows[1]['name'] = False
    meanings = inspect(native)['reporting']['tag_meanings']
    assert all(row['state'] == 'unknown' and row['meanings'] == [] for row in meanings)
    assert meanings[1]['limits'] == ['native_tag_name_unavailable']
    native.env['account.report.expression'].rows[0]['formula'] = '-456'
    meanings = inspect(native)['reporting']['tag_meanings']
    assert meanings[0]['state'] == 'observed'
    assert meanings[0]['meanings'][0]['formula'] == '-456'


@pytest.mark.parametrize('problem', ['missing_models', 'cycle', 'foreign', 'missing_parent', 'truncated_lines', 'truncated_expressions', 'foreign_tag', 'non_tax_tag'])
def test_unknown_report_metadata_never_invents_meaning_or_client_question(native, problem):
    if problem == 'missing_models':
        del native.env['account.report.expression']
    elif problem == 'cycle':
        native.env['account.report.line'].rows[0]['parent_id'] = [802, 'Cycle']
    elif problem == 'foreign':
        native.env['account.report.line'].rows[0]['report_id'] = [799, 'Foreign']
    elif problem == 'missing_parent':
        native.env['account.report.line'].rows[1]['parent_id'] = [888, 'Missing']
    elif problem == 'truncated_lines':
        native.env['account.report.line'].rows = [{**native.env['account.report.line'].rows[0], 'id': i + 1} for i in range(1001)]
    elif problem == 'truncated_expressions':
        native.env['account.report.expression'].rows = [{**native.env['account.report.expression'].rows[0], 'id': i + 1} for i in range(1001)]
    elif problem == 'foreign_tag':
        native.env['account.account.tag'].rows[0]['country_id'] = [999, 'Foreign']
    else:
        native.env['account.account.tag'].rows[0]['applicability'] = 'accounts'
    value = inspect(native)['reporting']
    assert value['state'] == 'unknown' or any(row['state'] == 'unknown' for row in value['tag_meanings'])
    assert all(not row.get('meanings') for row in value.get('tag_meanings', []) if row['state'] == 'unknown')
    assert 'client' not in json.dumps(value)


def test_missing_native_tax_repartition_field_is_unknown_not_empty(native):
    del native.env['account.tax']._fields['invoice_repartition_line_ids']
    value = inspect(native)
    assert value['reporting']['state'] == 'unknown'
    assert 'invoice_repartition_line_ids' in value['taxes']['missing_fields']


def test_direction_incompatible_requested_account_is_explicit_not_silently_relabelled(native):
    value = inspect(native, account_ids=[70], tax_ids=[1008])
    assert value['accounts']['records'][0]['direction_compatible'] is False
    assert value['taxes']['unreturned_selected_ids'] == [1008]
    assert value['taxes']['records'] == []


def test_history_truncation_preserves_vote_limits_and_exact_native_query(native):
    original = native.env['account.move.line'].rows[0]
    native.env['account.move.line'].rows = [{**original, 'id': index + 1} for index in range(1001)]
    value = inspect(native)
    assert value['history']['has_more'] is True
    assert value['history']['votes'][0]['invoice_votes'] == 1
    assert value['history']['native_query']['model'] == 'account.move.line'
    assert 'records' not in value['history']
    assert value['history']['next_after'] is None
    assert 'from after=0' in value['history']['continuation']


def test_foreign_or_missing_selected_partner_retains_unknown_selector(native):
    value = inspect(native, partner_ids=[99])
    assert value['partners']['unreturned_selected_ids'] == [99]
    assert value['history']['state'] == 'not_requested'


def test_existing_exact_model_inspection_fallback_keeps_native_fields_and_domain(native):
    value = native.workbench.inspect({'model': 'account.tax', 'fields': ['name', 'type_tax_use'],
                                    'domain': [('type_tax_use', '=', 'purchase')], 'limit': 1})
    assert value['has_more'] is False
    assert [row['id'] for row in value['records']] == [1007]


def test_large_native_text_falls_back_without_truncating_literal_fact(native):
    native.env['account.tax'].rows[0]['description'] = 'exact native text ' * 8000
    value = inspect(native)
    assert value['state'] == 'unknown'
    assert value['reason'] == 'candidate_context_delivery_budget_exceeded'
    assert value['native_queries']['taxes']['fields'].count('description') == 1
    assert len(json.dumps(value).encode()) < 8000


def test_same_invoice_different_tax_combinations_do_not_inflate_account_or_tax_vote(native):
    original = native.env['account.move.line'].rows[0]
    native.env['account.move.line'].rows.append({**original, 'id': 9, 'tax_ids': [1007, 1010]})
    value = inspect(native)
    assert next(row for row in value['history']['account_votes'] if row['id'] == 10)['invoice_votes'] == 1
    assert next(row for row in value['history']['tax_votes'] if row['id'] == 1007)['invoice_votes'] == 2
    assert value['history']['account_votes_has_more'] is False


def test_missing_linked_repartition_or_tag_is_unknown_not_successful_empty_semantics(native):
    native.env['account.tax.repartition.line'].rows = native.env['account.tax.repartition.line'].rows[:1]
    value = inspect(native)
    assert value['repartitions']['unreturned_selected_ids'] == [302]
    assert value['reporting']['state'] == 'unknown'
    native.env['account.account.tag'].rows = []
    value = inspect(native)
    assert value['signed_tags']['unreturned_selected_ids'] == [601]
    assert value['reporting']['state'] == 'unknown'


def test_genuine_native_read_failure_propagates_for_receipt_review(native):
    def failed(*args, **kwargs):
        raise RuntimeError('Native read transport failed')
    native.env['account.tax'].search_read = failed
    with pytest.raises(RuntimeError, match='Native read transport failed'):
        inspect(native)


def test_missing_native_account_model_keeps_supported_tax_metadata(native):
    del native.env['account.account']
    value = inspect(native)
    assert value['accounts']['state'] == 'unknown'
    assert [row['id'] for row in value['taxes']['records']] == [1007]
    assert value['reporting']['tag_meanings'][0]['state'] == 'observed'


def test_fiscal_positions_mapping_and_country_conditions_remain_native_facts(native):
    native.env.model('account.fiscal.position', [{'id': 11, 'name': 'Native position', 'note': 'Actual conditions',
        'company_id': 7, 'country_id': [133, 'Native'], 'country_group_id': False, 'vat_required': True,
        'auto_apply': False, 'tax_ids': [21]}])
    native.env.model('account.fiscal.position.tax', [{'id': 21, 'position_id': [11, 'Native position'],
        'tax_src_id': [1007, 'Native source'], 'tax_dest_id': [1011, 'Native destination']}])
    value = inspect(native)
    assert value['fiscal_positions']['records'][0]['vat_required'] is True
    assert value['fiscal_mappings']['records'][0]['tax_dest_id'] == [1011, 'Native destination']
    assert 'treatment' not in value['fiscal_mappings']['records'][0]
