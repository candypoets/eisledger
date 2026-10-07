"""Execute actual native candidate helpers with disposable read-only ORM state."""
import ast
import hashlib
import json
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_ecdf_generators import services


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
        if operator == '=like':
            assert wanted.endswith('%') and '%' not in wanted[:-1]
            return value.startswith(wanted[:-1])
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
    def browse(self, ids):
        assert self.name == 'account.account'
        return SimpleNamespace(_lu_annual_reporting_fields=lambda year,form: {i: [] for i in ids}, _lu_pcn_resolution=lambda year: {
            i: {'state': 'unknown', 'year': year, 'reason': 'test_native_resolver'} for i in ids})

    def __init__(self, env, name, rows, fields):
        self.env, self.name, self.rows = env, name, rows
        self._fields = dict.fromkeys(fields)
        self.active_test = True
    def with_context(self, **kwargs):
        assert set(kwargs) == {'active_test'} and type(kwargs['active_test']) is bool
        selected = object.__new__(Model)
        selected.__dict__ = {**self.__dict__, 'active_test': kwargs['active_test']}
        return selected
    def search_read(self, domain, fields, order='id', limit=None):
        assert set(fields) <= set(self._fields)
        self.env.calls.append({'model': self.name, 'method': 'search_read', 'domain': domain,
                               'fields': fields, 'limit': limit})
        def relational_row(row):
            if self.name != 'account.fiscal.position.tax' or 'account.fiscal.position' not in self.env:
                return row
            position = next((position for position in self.env['account.fiscal.position'].rows
                             if position['id'] == ident(row.get('position_id'))), {})
            return {**row, 'position_id.company_id': position.get('company_id', False)}
        rows = [row for row in self.rows if (not self.active_test or row.get('active', True))
                and domain_match(relational_row(row), domain)]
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
def native(services):
    from odoo.addons.l10n_lu_ecdf_base.services.account_context import reporting_context
    tree = ast.parse((ROOT / 'odoo_addons/l10n_lu_ecdf_base/models/accounting_workbench.py').read_text())
    original = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == 'AccountingWorkbench')
    methods = [node for node in original.body if isinstance(node, ast.FunctionDef)
               and (node.name.startswith('_candidate_') or node.name == 'inspect')]
    context_tree = ast.parse((ROOT / 'odoo_addons/l10n_lu_ecdf_base/models/workbench_context.py').read_text())
    context_cls = next(node for node in context_tree.body if isinstance(node, ast.ClassDef))
    methods += [node for node in context_cls.body if isinstance(node, ast.FunctionDef) and node.name == '_context_date']
    for method in methods:
        method.decorator_list = []
    import re
    from odoo.addons.l10n_lu_ecdf_base.services.profiles import field_labels
    namespace = {'re': re, 'field_labels': field_labels, 'reporting_context': reporting_context, 'UserError': UserError, 'canonical': lambda value: json.dumps(value, sort_keys=True, separators=(',', ':'))}
    namespace['fields'] = SimpleNamespace(Date=SimpleNamespace(to_date=date.fromisoformat, context_today=lambda record: date(2026, 10, 6)))
    namespace['digest'] = lambda value: hashlib.sha256(namespace['canonical'](value).encode()).hexdigest()
    module = ast.Module(body=[ast.ClassDef(name='Workbench', bases=[], keywords=[], body=methods, decorator_list=[])], type_ignores=[])
    exec(compile(ast.fix_missing_locations(module), '<actual-native-candidates>', 'exec'), namespace)
    workbench, env = namespace['Workbench'](), Env()
    company = SimpleNamespace(id=7, country_id=SimpleNamespace(id=133), _fields={'country_id': None})
    workbench.env, workbench._company = env, lambda: company
    workbench._bank_context = lambda company, limit, day: {'as_of': day or '2026-10-06', 'journals': []}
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
                                    'domain': [('type_tax_use', '=', 'purchase')], 'limit': 1, 'active_test': False})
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


def fiscal_data(native, positions, mappings):
    """Installed-native-shaped rows; relational company filtering is mocked above."""
    native.env.model('account.fiscal.position', [{
        'name': 'Actual native position', 'note': 'Actual native conditions',
        'country_id': [133, 'Native country'], 'country_group_id': False,
        'vat_required': False, 'auto_apply': False,
        'tax_ids': [row['id'] for row in mappings if ident(row['position_id']) == position['id']],
        **position,
    } for position in positions])
    native.env.model('account.fiscal.position.tax', mappings,
        ['id', 'position_id', 'tax_src_id', 'tax_dest_id'])


@pytest.mark.parametrize('selection', [None, {}, {'scope': []}, {'scope': 'guessed'},
    {'scope': 'selected_taxes'}, {'scope': 'positions'},
    {'scope': 'positions', 'position_ids': [True]},
    {'scope': 'positions', 'position_ids': [12, 12]},
    {'scope': 'positions', 'position_ids': [0]},
    {'scope': 'positions', 'position_ids': list(range(1, 22))},
    {'scope': 'all_company', 'position_ids': [12]},
    {'scope': 'all_company', 'tax_label': 'guessed'},
])
def test_invalid_mapping_selection_fails_before_all_native_reads(native, selection):
    with pytest.raises(UserError):
        native.workbench.inspect({'candidate_context': {
            'direction': 'purchase', 'mapping_selection': selection}})
    assert native.env.calls == []


@pytest.mark.parametrize('tax_id', [1007, 88421])
def test_selected_tax_maps_cross_first_position_page_both_edges_removal_and_company(native, tax_id):
    native.env['account.tax'].rows[0]['id'] = tax_id
    for row in native.env['account.tax.repartition.line'].rows:
        row['tax_id'] = [tax_id, 'Selected native tax']
    fiscal_data(native, [{'id': 11, 'company_id': 7}, {'id': 21, 'company_id': 7},
                         {'id': 99, 'company_id': 99}], [
        {'id': 401, 'position_id': [21, 'Later position'], 'tax_src_id': [tax_id, 'Selected'], 'tax_dest_id': [9001, 'Destination']},
        {'id': 402, 'position_id': [21, 'Later position'], 'tax_src_id': [9002, 'Other source'], 'tax_dest_id': [tax_id, 'Selected']},
        {'id': 403, 'position_id': [21, 'Later position'], 'tax_src_id': [tax_id, 'Selected'], 'tax_dest_id': False},
        {'id': 404, 'position_id': [21, 'Later position'], 'tax_src_id': [8000, 'Unselected'], 'tax_dest_id': [8001, 'Unselected']},
        {'id': 405, 'position_id': [99, 'Foreign company'], 'tax_src_id': [tax_id, 'Selected'], 'tax_dest_id': False},
    ])
    value = native.workbench.inspect({'candidate_context': {'direction': 'purchase', 'tax_ids': [tax_id],
        'mapping_selection': {'scope': 'selected_taxes'}}, 'limit': 1})['candidate_context']
    mappings = value['fiscal_mappings']
    assert [row['id'] for row in mappings['records']] == [401, 402, 403]
    assert mappings['records'][2]['tax_dest_id'] is False
    assert [row['id'] for row in value['fiscal_positions']['records']] == [21]
    assert mappings['uninspected_linked_tax_ids'] == [9001, 9002]
    assert mappings['coverage']['scope'] == 'selected_taxes'
    assert mappings['coverage']['state'] == 'observed'
    assert mappings['coverage']['all_company_claim'] is False
    domain = mappings['native_query']['domain']
    assert ('position_id.company_id', '=', 7) in domain
    assert ('tax_src_id', 'in', [tax_id]) in domain and ('tax_dest_id', 'in', [tax_id]) in domain
    assert value['reporting']['tag_meanings'][0]['meanings'][0]['expression_id'] == 901
    assert not any(key in mappings for key in ['treatment', 'applicable', 'selected_position'])


def test_legacy_partial_positions_cannot_prove_complete_empty_mapping_scope(native):
    fiscal_data(native, [{'id': 11, 'company_id': 7}, {'id': 21, 'company_id': 7}], [
        {'id': 401, 'position_id': [21, 'Later position'], 'tax_src_id': [1007, 'Selected'], 'tax_dest_id': False}])
    value = native.workbench.inspect({'candidate_context': {'direction': 'purchase', 'tax_ids': [1007]},
                                      'limit': 1})['candidate_context']
    assert value['fiscal_positions']['has_more'] is True
    assert value['fiscal_mappings']['records'] == []
    assert value['fiscal_mappings']['has_more'] is False
    assert value['fiscal_mappings']['coverage']['scope'] == 'returned_positions_only'
    assert value['fiscal_mappings']['coverage']['state'] == 'unknown'
    assert 'positions_coverage_unknown_or_truncated' in value['fiscal_mappings']['coverage']['limits']
    assert value['fiscal_mappings']['coverage']['all_company_claim'] is False


@pytest.mark.parametrize('scope,expected_positions,expected_mappings', [
    ('positions', [21], [401, 402]), ('all_company', [11, 21], [401, 402]),
])
def test_explicit_position_and_broad_scopes_preserve_unselected_tax_mappings(native, scope, expected_positions, expected_mappings):
    fiscal_data(native, [{'id': 11, 'company_id': 7}, {'id': 21, 'company_id': 7}, {'id': 99, 'company_id': 99}], [
        {'id': 401, 'position_id': [21, 'Later'], 'tax_src_id': [1007, 'Source'], 'tax_dest_id': False},
        {'id': 402, 'position_id': [21, 'Later'], 'tax_src_id': [9990, 'Unselected'], 'tax_dest_id': [9991, 'Unselected']},
        {'id': 403, 'position_id': [99, 'Foreign'], 'tax_src_id': [1007, 'Source'], 'tax_dest_id': False},
    ])
    selection = {'scope': scope, **({'position_ids': [21]} if scope == 'positions' else {})}
    value = inspect(native, tax_ids=[1007], mapping_selection=selection)
    assert [row['id'] for row in value['fiscal_positions']['records']] == expected_positions
    assert [row['id'] for row in value['fiscal_mappings']['records']] == expected_mappings
    assert value['fiscal_mappings']['coverage']['all_company_claim'] is (scope == 'all_company')


def test_selected_taxes_optional_positions_intersect_only_explicit_native_ids(native):
    fiscal_data(native, [{'id': 11, 'company_id': 7}, {'id': 21, 'company_id': 7}], [
        {'id': 401, 'position_id': [11, 'First'], 'tax_src_id': [1007, 'Selected'], 'tax_dest_id': False},
        {'id': 402, 'position_id': [21, 'Later'], 'tax_src_id': [1007, 'Selected'], 'tax_dest_id': False},
    ])
    value = inspect(native, tax_ids=[1007], mapping_selection={'scope': 'selected_taxes', 'position_ids': [21]})
    assert [row['id'] for row in value['fiscal_mappings']['records']] == [402]
    assert ('position_id', 'in', [21]) in value['fiscal_mappings']['native_query']['domain']


@pytest.mark.parametrize('problem', ['position_model', 'position_company', 'mapping_model', 'mapping_destination', 'conditions'])
def test_mapping_native_metadata_absence_stays_unknown_with_supported_tax_proof(native, problem):
    fiscal_data(native, [{'id': 21, 'company_id': 7}], [
        {'id': 401, 'position_id': [21, 'Actual'], 'tax_src_id': [1007, 'Selected'], 'tax_dest_id': False}])
    if problem == 'position_model':
        del native.env['account.fiscal.position']
    elif problem == 'position_company':
        del native.env['account.fiscal.position']._fields['company_id']
    elif problem == 'mapping_model':
        del native.env['account.fiscal.position.tax']
    elif problem == 'mapping_destination':
        del native.env['account.fiscal.position.tax']._fields['tax_dest_id']
    else:
        del native.env['account.fiscal.position']._fields['country_group_id']
    value = inspect(native, tax_ids=[1007], mapping_selection={'scope': 'selected_taxes'})
    assert value['reporting']['tag_meanings'][0]['state'] == 'observed'
    if problem == 'conditions':
        assert value['fiscal_positions']['conditions_complete'] is False
        assert 'country_group_id' in value['fiscal_positions']['missing_fields']
    else:
        assert value['fiscal_mappings']['coverage']['state'] == 'unknown'
    assert 'client' not in json.dumps(value['fiscal_mappings'])
    if problem in {'position_model', 'position_company'}:
        assert not any(call['model'] == 'account.fiscal.position.tax' for call in native.env.calls)


def test_explicit_unknown_or_foreign_position_and_tax_ids_are_retained(native):
    fiscal_data(native, [{'id': 99, 'company_id': 99}], [])
    value = inspect(native, tax_ids=[1008], mapping_selection={'scope': 'selected_taxes', 'position_ids': [99]})
    assert value['fiscal_positions']['unreturned_selected_ids'] == [99]
    assert value['taxes']['unreturned_selected_ids'] == [1008]
    assert value['fiscal_mappings']['coverage']['state'] == 'unknown'
    assert 'selected_tax_metadata_unreturned' in value['fiscal_mappings']['coverage']['limits']


def test_mapping_and_position_caps_keep_valid_ordinary_fallback_queries(native):
    fiscal_data(native, [{'id': index + 1, 'company_id': 7} for index in range(201)], [
        {'id': index + 1, 'position_id': [index + 1, 'Actual'],
         'tax_src_id': [1007, 'Selected'], 'tax_dest_id': False} for index in range(201)])
    positions, mappings = native.workbench._candidate_fiscal_mappings(native.company, {'scope': 'all_company'}, 10)
    value = {'fiscal_positions': positions, 'fiscal_mappings': mappings}
    assert value['fiscal_positions']['has_more'] is True
    assert value['fiscal_mappings']['has_more'] is True
    assert value['fiscal_mappings']['coverage']['state'] == 'unknown'
    assert value['fiscal_mappings']['coverage']['all_company_claim'] is False
    for name in ['fiscal_positions', 'fiscal_mappings']:
        observed, fallback = value[name]['native_query'], value[name]['fallback_query']
        assert observed['limit'] == 200 and fallback['limit'] == 100
        assert fallback['domain'] == observed['domain']
        assert fallback['fields'] == observed['fields'] and fallback['after'] == 0
        result = native.workbench.inspect(fallback)
        assert 'records' in result
    result = inspect(native, tax_ids=[1007], mapping_selection={'scope': 'all_company'})
    assert result['state'] == 'unknown'
    assert result['reason'] == 'candidate_context_delivery_budget_exceeded'
    assert result['fallback_queries']['fiscal_mappings']['limit'] == 100


def test_refund_and_group_children_unknown_do_not_drop_signed_native_proof(native):
    fiscal_data(native, [{'id': 21, 'company_id': 7}], [
        {'id': 401, 'position_id': [21, 'Actual'], 'tax_src_id': [1007, 'Selected'], 'tax_dest_id': False}])
    native.env['account.tax']._fields['children_tax_ids'] = None
    native.env['account.tax'].rows[0]['children_tax_ids'] = [123456]
    value = inspect(native, tax_ids=[1007], move_type='in_refund', mapping_selection={'scope': 'selected_taxes'})
    assert value['repartition_field'] == 'refund_repartition_line_ids'
    assert [row['id'] for row in value['repartitions']['records']] == [303]
    assert value['signed_tags']['records'][0]['name'] == '+456'
    assert value['reporting']['state'] == 'unknown'
    assert value['reporting']['uninspected_child_tax_ids'] == [123456]
    assert value['reporting']['tag_meanings'][0]['meanings'][0]['expression_id'] == 901


def test_budget_unknown_preserves_valid_bounded_fallbacks(native):
    native.env['account.tax'].rows[0]['description'] = 'unabridged native text ' * 8000
    value = inspect(native, tax_ids=[1007], mapping_selection={'scope': 'selected_taxes'})
    assert value['state'] == 'unknown'
    assert value['native_queries']['repartitions']['limit'] == 200
    assert value['fallback_queries']['repartitions']['limit'] == 100
    assert value['fallback_queries']['taxes']['fields'] == value['native_queries']['taxes']['fields']


def test_report_ancestry_original_queries_have_actual_id_page_fallbacks(native):
    value = inspect(native, tax_ids=[1007], mapping_selection={'scope': 'selected_taxes'})['reporting']
    assert len(value['native_queries']) == len(value['fallback_queries']) == 3
    for original, fallback in zip(value['native_queries'], value['fallback_queries']):
        assert original['model'] == fallback['model']
        assert original['fields'] == fallback['fields']
        assert original['domain'] == fallback['domain']
        assert fallback['limit'] <= 100 and fallback['after'] == 0
        assert 'records' in native.workbench.inspect(fallback)


def test_actual_fallback_preserves_archived_tax_read_context_without_mutating_default(native):
    value = inspect(native, tax_ids=[1007], mapping_selection={'scope': 'selected_taxes'})
    fallback = value['taxes']['fallback_query']
    assert fallback['active_test'] is False
    assert [row['id'] for row in native.workbench.inspect(fallback)['records']] == [1007]
    ordinary = {key: value for key, value in fallback.items() if key != 'active_test'}
    assert native.workbench.inspect(ordinary)['records'] == []
    assert native.env['account.tax'].active_test is True


@pytest.mark.parametrize('option', ['active_test', 'preserve_domain'])
@pytest.mark.parametrize('value', [None, 0, 'false', []])
def test_invalid_exact_fallback_read_context_never_dispatches(native, option, value):
    with pytest.raises(UserError):
        native.workbench.inspect({'model': 'account.tax', 'fields': ['id'], option: value})
    assert native.env.calls == []


def test_same_domain_fallback_retains_shared_partner_and_excludes_original_foreign_scope(native):
    native.env['res.partner'].rows += [
        {'id': 43, 'name': 'Example Vendor domestic', 'company_id': 7, 'active': False},
        {'id': 44, 'name': 'Example Vendor foreign', 'company_id': 99, 'active': True},
    ]
    native.env['res.partner']._fields['active'] = None
    value = native.workbench.inspect({'candidate_context': {'direction': 'purchase',
        'partner_name': 'Example Vendor', 'tax_ids': [1007],
        'mapping_selection': {'scope': 'selected_taxes'}}})['candidate_context']['partners']
    assert [row['id'] for row in value['records']] == [42, 43]
    fallback = value['fallback_query']
    assert fallback['preserve_domain'] is True
    assert fallback['domain'] == value['native_query']['domain']
    assert [row['id'] for row in native.workbench.inspect(fallback)['records']] == [42, 43]
    default_company = {key: value for key, value in fallback.items() if key != 'preserve_domain'}
    assert [row['id'] for row in native.workbench.inspect(default_company)['records']] == [43]
    active_only = {**fallback, 'active_test': True}
    assert [row['id'] for row in native.workbench.inspect(active_only)['records']] == [42]


def test_global_native_country_reports_remain_in_fallback_original_country_domain(native):
    model = native.env['account.report']
    model._fields['company_id'] = None
    model.rows[0]['company_id'] = False
    model.rows.append({'id': 702, 'name': 'Foreign country report',
                       'country_id': [999, 'Foreign country'], 'company_id': False})
    value = inspect(native, tax_ids=[1007], mapping_selection={'scope': 'selected_taxes'})['reporting']
    assert value['state'] == 'observed'
    fallback = value['fallback_queries'][0]
    assert [row['id'] for row in native.workbench.inspect(fallback)['records']] == [701]
    assert ('country_id', '=', 133) in fallback['domain']


def test_shared_scope_option_is_explicit_and_does_not_mutate_original_native_domain(native):
    value = inspect(native, tax_ids=[1007], mapping_selection={'scope': 'selected_taxes'})['partners']
    original = json.loads(json.dumps(value['native_query']))
    native.workbench.inspect(value['fallback_query'])
    assert json.loads(json.dumps(value['native_query'])) == original


def test_candidate_accounting_date_drives_native_resolution_year(native):
    result = inspect(native, accounting_date='2025-12-31')
    assert result['accounting_date'] == '2025-12-31'
    assert result['accounting_date_basis'] == 'selected'
    assert all(r['pcn_resolution']['year'] == 2025 for r in result['accounts']['records'])


@pytest.mark.parametrize('value', ['2026-02-30', '2026-1-1', True, 2026])
def test_bad_accounting_date_fails_before_reads(native, value):
    with pytest.raises(UserError):
        inspect(native, accounting_date=value)
    assert not native.env.calls


def test_account_section_does_not_fetch_tax_partner_history_or_bank(native):
    native.workbench._bank_context = lambda *a: pytest.fail('Unrequested bank balances')
    value = inspect(native, account_ids=[10, 20], sections=['accounts'])
    assert {r['id'] for r in value['accounts']['records']} == {10, 20}
    assert {call['model'] for call in native.env.calls} == {'account.account'}
    assert 'bank_context' not in value and 'taxes' not in value and 'partners' not in value
    assert value['not_requested_sections'] == ['bank', 'history', 'partners', 'taxes']
    assert value['accounts']['records'][0]['pcn_resolution']['year'] == 2026


def test_account_code_prefix_lists_chart_candidates_with_reporting_consequences(native):
    value = native.workbench.inspect({'candidate_context': {'direction': 'purchase', 'account_code': '61',
        'sections': ['accounts']}, 'limit': 10})['candidate_context']
    assert value['accounts']['records'] == []
    native.env['account.account'].rows.append({'id': 30, 'code': '613200', 'name': 'Native IT services',
        'account_type': 'expense', 'company_ids': [7]})
    native.env.calls.clear()
    value = native.workbench.inspect({'candidate_context': {'direction': 'purchase', 'account_code': '61',
        'sections': ['accounts']}, 'limit': 10})['candidate_context']
    row, = value['accounts']['records']
    assert row['id'] == 30 and row['selection_basis'] == 'native_code_prefix'
    assert 'pcn_resolution' in row and 'effective_annual_fields' in row
    assert {call['model'] for call in native.env.calls} == {'account.account'}


@pytest.mark.parametrize('code', ['6x', '', '6' * 13, 61])
def test_account_code_prefix_must_be_chart_digits(native, code):
    with pytest.raises(UserError):
        native.workbench.inspect({'candidate_context': {'direction': 'purchase', 'account_code': code,
            'sections': ['accounts']}, 'limit': 10})
    assert not native.env.calls


def test_partner_only_does_not_fetch_history_or_accounting_configuration(native):
    native.workbench._bank_context = lambda *a: pytest.fail('Unrequested bank balances')
    value = inspect(native, sections=['partners'])
    assert value['partners']['records'][0]['id'] == 42
    assert [c['model'] for c in native.env.calls] == ['res.partner']
    assert 'history' not in value


def test_no_history_never_returns_arbitrary_chart_prefix(native):
    native.env['account.move.line'].rows.clear()
    value = inspect(native, sections=['partners', 'history', 'accounts'])
    assert value['accounts']['records'] == []
    assert value['accounts']['state'] == 'not_selected'
    assert 'account.account' not in {c['model'] for c in native.env.calls}
    assert value['history']['votes'] == []


def test_selected_tax_metadata_remains_complete_without_unrelated_queries(native):
    native.workbench._bank_context = lambda *a: pytest.fail('Unrequested bank balances')
    value = inspect(native, tax_ids=[1007], sections=['taxes'], mapping_selection={'scope': 'selected_taxes'})
    assert value['taxes']['records'][0]['id'] == 1007
    assert value['reporting']['tag_meanings'][0]['meanings']
    assert not {'res.partner', 'account.account', 'account.move.line'} & {c['model'] for c in native.env.calls}
    assert 'bank_context' not in value and 'accounts' not in value


@pytest.mark.parametrize('sections', [[], ['typo'], [False], 'accounts'])
def test_invalid_sections_make_no_native_reads(native, sections):
    with pytest.raises(UserError):
        inspect(native, sections=sections)
    assert native.env.calls == []


def test_bank_only_inspection_uses_date_without_candidate_queries(native):
    result = native.workbench.inspect({'bank_context': True, 'accounting_date': '2025-12-31'})
    assert result == {'bank_context': {'as_of': '2025-12-31', 'journals': []}}
    assert native.env.calls == []


def test_capability_discovery_is_bounded_deployed_metadata(native):
    native.env.model('ir.model', [{'id': 1, 'model': 'account.asset', 'name': 'Asset'}])
    native.env.model('ir.module.module', [
        {'id': 1, 'name': 'account_asset', 'state': 'uninstalled'},
        {'id': 2, 'name': 'account_deferred', 'state': 'installed'}])
    native.env.model('account.move', [], ['id', 'deferred_start_date', 'unrelated'])
    native.env['account.move']._fields['deferred_start_date'] = SimpleNamespace(string='Deferred start', type='date', readonly=False)
    result = native.workbench.inspect({'capabilities': ['deferred', 'asset', 'revenue'], 'limit': 1})['capabilities']
    assert result['models']['records'][0]['model'] == 'account.asset'
    assert result['modules']['records'][0]['state'] == 'uninstalled'
    assert result['modules']['has_more'] is True
    assert result['account_move_fields']['records'] == [
        {'name': 'deferred_start_date', 'type': 'date', 'string': 'Deferred start', 'readonly': False}]
    assert len(native.env.calls) == 2


@pytest.mark.parametrize('terms', [[], [''], ['x' * 65], [1], 'asset'])
def test_invalid_capability_terms_make_no_native_reads(native, terms):
    with pytest.raises(UserError):
        native.workbench.inspect({'capabilities': terms})
    assert native.env.calls == []


def test_reporting_labels_use_actual_year_without_a_declaration_query(native):
    result = inspect(native, accounting_date='2025-03-31', account_ids=[10], sections=['accounts'], reporting_search='services')
    context = result['accounts']['reporting_context']
    assert context['year'] == context['field_context']['year'] == 2025
    assert any(row['field'] == '004' for row in context['field_context']['fields'])
    assert context['accounts'][0]['annual_mapping_review']
    assert {call['model'] for call in native.env.calls} == {'account.account'}
    assert context['read_only'] and context['classification_owner'] == 'operator'


def test_reporting_unknown_year_never_substitutes_current_profile(native):
    context = inspect(native, accounting_date='2027-03-31', account_ids=[10], sections=['accounts'])['accounts']['reporting_context']
    assert context['state'] == 'unknown' and context['year'] == 2027
    assert 'field_context' not in context


def test_reporting_lookup_requires_actual_date_before_native_reads(native):
    with pytest.raises(UserError): inspect(native, reporting_search='services')
    assert native.env.calls == []


def chart(native, prefix, **extra):
    return native.workbench.inspect({'candidate_context': {'direction': 'purchase', 'chart_prefix': prefix,
        'sections': ['accounts'], **extra}, 'limit': 10})['candidate_context']


def test_chart_level_lists_nodes_without_account_rows_or_history(native):
    calls = []
    def navigate(year, prefix, company, limit):
        calls.append((year, prefix, company.id, limit))
        return {'state': 'resolved', 'requested_prefix': prefix, 'children': [{'code': '61', 'tenant_accounts': 4}],
                'account_ids': [], 'next_step': 'Select a child code to narrow'}
    native.env['account.account']._lu_pcn_navigation = navigate
    value = chart(native, '6', accounting_date='2025-06-30')
    assert calls == [(2025, '6', 7, 10)]
    assert value['chart']['children'] == [{'code': '61', 'tenant_accounts': 4}]
    assert value['accounts']['state'] == 'not_listed' and value['accounts']['records'] == []
    assert not [call for call in native.env.calls if call['model'] == 'account.move.line']


def test_chart_leaf_lists_its_accounts_with_full_candidate_detail(native):
    native.env['account.account']._lu_pcn_navigation = lambda *a: {
        'state': 'resolved', 'requested_prefix': '6132', 'children': [], 'account_ids': [10]}
    value = chart(native, '6132')
    row, = value['accounts']['records']
    assert row['id'] == 10 and row['selection_basis'] == 'chart_node'
    assert 'pcn_resolution' in row and 'effective_annual_fields' in row and 'direction_compatible' in row
    assert value['chart']['account_ids'] == [10]


@pytest.mark.parametrize('extra', [{'chart_prefix': '6x'}, {'chart_prefix': 6}, {'chart_prefix': '6' * 13},
                                   {'chart_prefix': '6', 'account_code': '61'}, {'chart_prefix': '6', 'account_ids': [10]},
                                   {'chart_prefix': '6', 'sections': ['partners']}])
def test_chart_navigation_rejects_ambiguous_or_invalid_requests(native, extra):
    native.env['account.account']._lu_pcn_navigation = lambda *a: pytest.fail('No navigation for invalid input')
    request = {'direction': 'purchase', 'partner_ids': [42], 'sections': ['accounts'], **extra}
    with pytest.raises(UserError):
        native.workbench.inspect({'candidate_context': request, 'limit': 10})


def test_root_chart_is_an_empty_prefix(native):
    seen = []
    native.env['account.account']._lu_pcn_navigation = lambda year, prefix, company, limit: seen.append(prefix) or {
        'state': 'resolved', 'children': [], 'account_ids': []}
    chart(native, '')
    assert seen == ['']
