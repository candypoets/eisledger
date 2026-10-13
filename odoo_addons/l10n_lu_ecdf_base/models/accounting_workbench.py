"""Compact orchestration in the tenant ledger, under ordinary operator permissions.

Sol chooses facts/treatment. Native methods own calculations. No credentials,
external authority, event scheduler, independent accounting engine or sudo.
"""
import calendar
import re
import base64
import hashlib
from datetime import date, timedelta
import json

from odoo import api, fields, models
from odoo.api import call_kw
from odoo.exceptions import UserError, ValidationError
from ..services.account_context import reporting_context
from ..services.profiles import field_labels
from ..services.workbench import canonical, compare_readback, digest, resolve, validate_operations, validate_report_coverage, source_coverage


AUTHORITATIVE = {'expert_reviewed', 'authority_platform_validated', 'externally_submitted'}
REPORTS = {'vat': 'lu.vat.declaration', 'year_end': 'lu.annual.accounts',
           'annual_vat': 'lu.annual.vat.declaration'}
REPORT_INPUTS = ('period_start', 'period_end', 'previous_period_start', 'previous_period_end',
    'filing_frequency', 'accounting_regime', 'source_mode', 'language', 'agent_matricule',
    'agent_rcs', 'agent_vat', 'small_entity_confirmed', 'average_staff',
    'average_staff_confirmed', 'pcn_account_mapping_json', 'xml_source_evidence_json',
    'earnings_evidence_json', 'closing_move_ids', 'current_snapshot_csv', 'previous_snapshot_csv')
ANNUAL_VAT_INPUTS = ('year', 'filing_regime', 'form_type', 'source_mode',
    'adjustment_fields_json', 'text_fields_json', 'expense_rows_json', 'source_evidence_json',
    'periodic_version_ids', 'reconciliation_notes_json', 'choice_fields_json')


class AccountingOperation(models.Model):
    _name = 'eisledger.accounting.operation'
    _description = 'Source-bound accounting operation receipt'
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    key = fields.Char(required=True, index=True)
    request_sha256 = fields.Char(required=True)
    sources_json = fields.Text(required=True)
    request_json = fields.Text(required=True, default='{"legacy_request_unavailable":true}')
    state = fields.Selection([('verified', 'Verified'), ('blocked', 'Blocked')], required=True)
    receipt_json = fields.Text(required=True)
    _sql_constraints = [('company_key', 'unique(company_id,key)', 'Operation key already exists')]

    def write(self, values):
        raise UserError('Accounting receipts are immutable; inspect and retain the recorded outcome')

    def unlink(self):
        raise UserError('Accounting receipts are durable evidence')



class AccountingDraft(models.Model):
    _name = 'eisledger.accounting.draft'
    _description = 'Native draft settlement checkpoint'
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    key = fields.Char(required=True, index=True)
    report_model = fields.Char(required=True)
    report_id = fields.Integer(required=True)
    fingerprint = fields.Char()
    result_json = fields.Text(default='{}')
    coverage_binding_json = fields.Text(default='{}', help='Explicit source-bound coverage intent, separate from computed settlement outcomes')
    _sql_constraints = [('company_key', 'unique(company_id,key)', 'Draft scope already exists')]

    def _working_snapshot(self):
        self.ensure_one()
        if self.company_id != self.env.company:
            raise UserError('Select the draft company before rendering')
        draft = json.loads(self.result_json)['working_draft']
        attachment = self.env['ir.attachment'].browse(draft['snapshot_attachment_id'])
        if attachment.res_model != self._name or attachment.res_id != self.id:
            raise UserError('Working snapshot attachment does not belong to this draft')
        raw = base64.b64decode(attachment.datas, validate=True)
        if hashlib.sha256(raw).hexdigest() != draft['snapshot_sha256']:
            raise UserError('Working snapshot attachment changed')
        return json.loads(raw)


class AccountingWorkbench(models.AbstractModel):
    _name = 'eisledger.accounting.workbench'
    _description = 'Tenant accounting workbench'

    def _company(self):
        companies = self.env['res.company'].search([])
        if len(companies) != 1 or companies != self.env.company:
            raise UserError('Workbench requires exactly one assigned tenant company')
        return companies

    def _lock(self):
        # Serialize native workbench transactions, including lost-response retries.
        company = self._company()
        # A company-row lock blocks PDF asset attachments' foreign-key checks.
        # Advisory serialization excludes only other workbench transactions.
        self.env.cr.execute('SELECT pg_advisory_xact_lock(%s,%s)', [1936024680, company.id])
        return company

    @api.model
    def apply(self, operations):
        validate_operations(operations)  # Whole-envelope validation before mutation.
        company = self._lock()
        receipts = self.env['eisledger.accounting.operation']
        result = []
        for op in operations:
            prior = receipts.search([('company_id', '=', company.id), ('key', '=', op['key'])], limit=1)
            if prior and prior.request_sha256 != digest(op):
                raise UserError('Operation key reused with different source-bound inputs')
        for op in operations:
            identity = digest(op)
            prior = receipts.search([('company_id', '=', company.id), ('key', '=', op['key'])], limit=1)
            if prior:
                if prior.request_sha256 != identity:
                    raise UserError('Operation key reused with different source-bound inputs')
                result.append({**json.loads(prior.receipt_json), 'operation_id': prior.id, 'reused': True})
                continue
            values = {}
            readbacks = []
            monetary_comparisons = []
            field_comparisons = []
            coverage = []
            try:
                # Each source operation is atomic; failures retain unaffected operations.
                with self.env.cr.savepoint():
                    for step in op['steps']:
                        args, kwargs = resolve([step['args'], step['kwargs']], values)
                        target = self.env[step['model']].with_company(company)
                        output = call_kw(target, step['method'], args, kwargs)
                        values[step['id']] = output.ids if isinstance(output, models.BaseModel) else output
                    for check in op['verify']:
                        ids = resolve(check['ids'], values)
                        if not isinstance(ids, list) or not ids or any(type(i) is not int or i <= 0 for i in ids) or len(set(ids)) != len(ids):
                            raise ValidationError('Readback requires distinct native record IDs')
                        target = self.env[check['model']].browse(ids).exists()
                        if set(target.ids) != set(ids):
                            raise ValidationError('Native readback did not return every record')
                        if 'company_id' in target._fields and any(r.company_id and r.company_id != company for r in target):
                            raise ValidationError('Readback company disagrees with assigned tenant')
                        rows = target.read(check['fields'])
                        expected = resolve(check['expected'], values)
                        for row in rows:
                            for field, wanted in expected.items():
                                actual = row[field]
                                if isinstance(actual, (list, tuple)) and target._fields[field].type == 'many2one':
                                    actual = actual[0] if actual else False
                                if target._fields[field].type in {'monetary', 'html'}:
                                    comparison = compare_readback(target.browse(row['id']), field, actual, wanted)
                                    canonical(comparison)
                                    (monetary_comparisons if target._fields[field].type == 'monetary' else field_comparisons).append(comparison)
                                    agrees = comparison['equal']
                                else:
                                    agrees = json.loads(canonical(actual)) == wanted
                                if not agrees:
                                    detail = ' (' + comparison.get('reason', 'native_currency_comparison_failed') + ')' if target._fields[field].type == 'monetary' else ''
                                    raise ValidationError('Native readback differs from source-bound expected field: ' + field + detail)
                        readbacks.append({'model': check['model'], 'records': rows})
                        if check['model'] == 'res.partner':
                            coverage.extend(source_coverage(check, rows, expected))
                    canonical([values, readbacks])  # Verify RPC transport is serializable before commit.
                receipt = {'key': op['key'], 'state': 'verified', 'request_sha256': identity,
                           'sources': op['sources'], 'results': values, 'readbacks': readbacks}
                if coverage:
                    receipt['source_coverage'] = coverage
                if monetary_comparisons:
                    receipt['monetary_comparisons'] = monetary_comparisons
                if field_comparisons:
                    receipt['field_comparisons'] = field_comparisons
            except Exception as exc:
                receipt = {'key': op['key'], 'state': 'blocked', 'request_sha256': identity,
                           'sources': op['sources'], 'owner': 'review', 'reason': str(exc)[:1500],
                           'error_type': type(exc).__name__,
                           'outcome': 'rolled_back', 'automatic_retry': False}
                if monetary_comparisons or field_comparisons:
                    receipt['verification_observations_before_rollback'] = {
                        'persisted_record_claim': False, 'comparisons': monetary_comparisons + field_comparisons,
                        'meaning': 'Observed before the source operation rolled back; use current native readback for persisted state.'}
            operation_record = receipts.create({'company_id': company.id, 'key': op['key'], 'request_sha256': identity,
                'sources_json': canonical(op['sources']), 'request_json': canonical(op), 'state': receipt['state'], 'receipt_json': canonical(receipt)})
            result.append({**receipt, 'operation_id': operation_record.id})
        return {'receipts': result}

    @api.model
    def status(self, keys=None, limit=40, after=0):
        company = self._company()
        if type(limit) is not int or not 1 <= limit <= 100 or type(after) is not int or after < 0:
            raise UserError('Use limit 1..100 and nonnegative after')
        domain = [('company_id', '=', company.id), ('id', '>', after)]
        if keys is not None:
            domain.append(('key', 'in', keys))
        rows = self.env['eisledger.accounting.operation'].search(domain, order='id', limit=limit + 1)
        operations = [{'id': r.id, 'key': r.key, 'state': r.state, 'request_sha256': r.request_sha256,
                       **({'receipt': {**json.loads(r.receipt_json), 'operation_id': r.id}} if keys is not None else {})}
                      for r in rows[:limit]]
        drafts = self.env['eisledger.accounting.draft'].search([('company_id', '=', company.id)], order='id', limit=101)
        return {'operations': operations, 'has_more': len(rows) > limit,
            'next_after': operations[-1]['id'] if operations else after,
            'drafts': [{'id': r.id, 'model': r.report_model, 'record_id': r.report_id,
                       'fingerprint': r.fingerprint, **json.loads(r.result_json)} for r in drafts[:100]],
            'drafts_has_more': len(drafts) > 100}

    @api.model
    def contract(self):
        from ..services.workbench import contract
        self._company()
        return contract()

    def _candidate_read(self, name, names, domain, limit, required=(), order='id'):
        """Read native metadata once; absence/truncation never proves no capability."""
        try:
            model = self.env[name]
        except KeyError:
            return {'state': 'unknown', 'reason': 'native_model_unavailable', 'model': name,
                    'records': [], 'has_more': None, 'missing_fields': list(required)}
        available = [field for field in names if field in model._fields]
        missing = [field for field in names if field not in model._fields]
        result = {'model': name, 'fields': available, 'missing_fields': missing,
                  'native_query': {'model': name, 'fields': available, 'domain': domain,
                                   'limit': limit, 'order': order},
                  'fallback_query': {'model': name, 'fields': available, 'domain': domain,
                                     'limit': min(limit, 100), 'after': 0, 'active_test': False,
                                     'preserve_domain': True}}
        if any(field not in model._fields for field in required):
            return dict(result, state='unknown', reason='required_native_fields_unavailable',
                        records=[], has_more=None)
        rows = model.with_context(active_test=False).search_read(domain, available,
                                                                 order=order, limit=limit + 1)
        result.update(state='observed', records=rows[:limit], has_more=len(rows) > limit,
                      next_after=rows[min(limit, len(rows)) - 1]['id'] if rows and order == 'id' else None,
                      continuation='Ordinary inspect uses id order from after=0; it observes current native state, not continuation of a date-ranked snapshot.'
                                   if order != 'id' else 'Continue exact native model/fields/domain with next_after.')
        for term in domain:
            if isinstance(term, (list, tuple)) and len(term) == 3 and tuple(term[:2]) == ('id', 'in'):
                result['unreturned_selected_ids'] = sorted(set(term[2]) - {row['id'] for row in rows[:limit]})
        return result

    def _candidate_fiscal_mappings(self, company, selection, limit):
        """Observe an explicit mapping scope; never infer a position's application."""
        position_fields = ['id', 'name', 'company_id', 'note', 'country_id',
                           'country_group_id', 'vat_required', 'auto_apply', 'tax_ids']
        mapping_fields = ['id', 'position_id', 'tax_src_id', 'tax_dest_id']
        scope = selection.get('scope') if selection is not None else 'returned_positions_only'
        position_ids = selection.get('position_ids', []) if selection is not None else []
        required_positions = ('name', 'tax_ids', 'company_id')
        if selection is None:
            positions = self._candidate_read('account.fiscal.position', position_fields,
                [('company_id', '=', company.id)], limit, required_positions)
            mapping_ids = sorted({value for row in positions['records'] for value in row.get('tax_ids', [])})
            mappings = self._candidate_read('account.fiscal.position.tax', mapping_fields,
                [('id', 'in', mapping_ids)], 200, ('position_id', 'tax_src_id', 'tax_dest_id'))
        else:
            # The relational company scope must exist before querying mappings;
            # metadata absence is unknown, never a guessed/foreign company scope.
            try:
                scoped_model = self.env['account.fiscal.position']
            except KeyError:
                scoped_model = None
            if scoped_model is None or 'company_id' not in scoped_model._fields:
                positions = self._candidate_read('account.fiscal.position', position_fields,
                    [('company_id', '=', company.id)], 200, required_positions)
                mappings = {'state': 'unknown', 'reason': 'native_position_company_scope_unavailable',
                    'model': 'account.fiscal.position.tax', 'records': [], 'has_more': None,
                    'missing_fields': ['position_id.company_id']}
            else:
                domain = [('position_id.company_id', '=', company.id)]
                if scope == 'selected_taxes':
                    domain += ['|', ('tax_src_id', 'in', selection['tax_ids']),
                               ('tax_dest_id', 'in', selection['tax_ids'])]
                if position_ids:
                    domain.append(('position_id', 'in', position_ids))
                mappings = self._candidate_read('account.fiscal.position.tax', mapping_fields,
                    domain, 200, ('position_id', 'tax_src_id', 'tax_dest_id'))
                linked_ids = sorted({row['position_id'][0] if isinstance(row['position_id'], (list, tuple))
                                     and row['position_id'] else row['position_id']
                                     for row in mappings['records'] if row['position_id']})
                position_domain = [('company_id', '=', company.id)]
                # all_company includes positions with no mapping rows. Narrow
                # scopes retain each linked and explicitly selected position.
                if scope != 'all_company':
                    position_domain.append(('id', 'in', sorted(set(linked_ids) | set(position_ids))))
                positions = self._candidate_read('account.fiscal.position', position_fields,
                    position_domain, 200, required_positions)
        issues = []
        for name, value in (('positions', positions), ('mappings', mappings)):
            if value['state'] != 'observed':
                issues.append(name + '_unavailable')
            if value['has_more'] is not False:
                issues.append(name + '_coverage_unknown_or_truncated')
            if value.get('unreturned_selected_ids'):
                issues.append(name + '_selected_ids_unreturned')
        mappings['coverage'] = {'scope': scope,
            'position_ids': position_ids,
            'tax_ids': selection.get('tax_ids', []) if selection is not None else [],
            'state': 'unknown' if issues else 'observed', 'limits': issues,
            'all_company_claim': selection is not None and scope == 'all_company' and not issues,
            'meaning': 'Native mapping selection only; no position applicability, tax treatment or current configuration freshness inferred.'}
        positions['conditions_complete'] = positions['state'] == 'observed' and not positions.get('missing_fields')
        return positions, mappings

    def _candidate_tax_reporting(self, tags, company):
        """Bind signed tags to installed country report formulas and safe ancestry.

        Based on JEV describeTaxTags: never decode a numeric box/name into a rule.
        """
        result = {'state': 'unknown', 'reason': None, 'tag_meanings': [], 'native_queries': [], 'fallback_queries': []}
        country = company.country_id.id if 'country_id' in company._fields else None
        if not country:
            result['reason'] = 'native_company_country_unavailable'
            return result
        reports = self._candidate_read('account.report', ['id', 'name', 'country_id'],
                    [('country_id', '=', country)], 50, ('name', 'country_id'))
        result['native_queries'].append(reports.get('native_query', {'model': reports['model']}))
        if reports.get('fallback_query'):
            result['fallback_queries'].append(reports['fallback_query'])
        if reports['state'] != 'observed' or reports['has_more']:
            result['reason'] = 'country_reports_unavailable_or_truncated'
            return result
        rid = lambda value: value[0] if isinstance(value, (list, tuple)) and value else value
        if not reports['records'] or any(rid(row['country_id']) != country for row in reports['records']):
            result['reason'] = 'installed_country_report_missing_or_foreign'
            return result
        report_ids = [row['id'] for row in reports['records']]
        lines = self._candidate_read('account.report.line', ['id', 'name', 'parent_id', 'report_id'],
                    [('report_id', 'in', report_ids)], 1000, ('name', 'parent_id', 'report_id'))
        result['native_queries'].append(lines.get('native_query', {'model': lines['model']}))
        if lines.get('fallback_query'):
            result['fallback_queries'].append(lines['fallback_query'])
        if lines['state'] != 'observed' or lines['has_more']:
            result['reason'] = 'report_lines_unavailable_or_truncated'
            return result
        # Native tax tags carry one sign prefix. Retain any additional literal
        # prefix in the formula; stripping every sign can bind a different box.
        formula_of = lambda name: name[1:] if name.startswith(('+', '-')) else name
        formulas = sorted({formula_of(tag['name']) for tag in tags if isinstance(tag.get('name'), str)})
        expressions = self._candidate_read('account.report.expression', ['id', 'formula', 'report_line_id', 'engine'],
                    [('report_line_id', 'in', [row['id'] for row in lines['records']]),
                     ('engine', '=', 'tax_tags'), ('formula', 'in', formulas)], 1000,
                    ('formula', 'report_line_id', 'engine'))
        result['native_queries'].append(expressions.get('native_query', {'model': expressions['model']}))
        if expressions.get('fallback_query'):
            result['fallback_queries'].append(expressions['fallback_query'])
        if expressions['state'] != 'observed' or expressions['has_more']:
            result['reason'] = 'report_expressions_unavailable_or_truncated'
            return result
        by_line = {row['id']: row for row in lines['records']}
        by_report = {row['id']: row for row in reports['records']}
        for tag in tags:
            meanings, errors = [], []
            tag_country = rid(tag.get('country_id'))
            if not isinstance(tag.get('name'), str):
                result['tag_meanings'].append({'tag_id': tag['id'], 'signed_name': tag.get('name'),
                    'state': 'unknown', 'meanings': [], 'limits': ['native_tag_name_unavailable']})
                continue
            if tag.get('applicability') != 'taxes' or (tag_country and tag_country != country):
                result['tag_meanings'].append({'tag_id': tag['id'], 'signed_name': tag.get('name'),
                    'state': 'unknown', 'meanings': [], 'limits': ['foreign_or_non_tax_tag']})
                continue
            for expression in expressions['records']:
                if expression['formula'] != formula_of(tag['name']):
                    continue
                path, seen, report_id = [], set(), None
                line_id = rid(expression['report_line_id'])
                while line_id:
                    line = by_line.get(line_id)
                    if line is None or line_id in seen or len(seen) >= 20:
                        errors.append('missing_cyclic_or_deep_report_ancestry')
                        break
                    current_report = rid(line['report_id'])
                    if current_report not in by_report or (report_id and current_report != report_id):
                        errors.append('foreign_report_ancestry')
                        break
                    report_id = current_report
                    seen.add(line_id)
                    path.insert(0, {'id': line_id, 'name': line['name']})
                    line_id = rid(line['parent_id'])
                else:
                    if path and expression.get('engine') == 'tax_tags':
                        meanings.append({'expression_id': expression['id'], 'formula': expression['formula'],
                                         'report': by_report[report_id], 'path': path})
            result['tag_meanings'].append({'tag_id': tag['id'], 'signed_name': tag.get('name'),
                'state': 'observed' if meanings and not errors else 'unknown',
                'meanings': meanings, 'limits': errors or ([] if meanings else ['no_matching_native_expression'])})
        result.update(state='observed', reason=None,
                      meaning='Native reporting configuration only; not invoice treatment or eligibility.')
        return result

    def _candidate_context(self, company, request, limit):
        """Operator-selected context, not a classifier or automatic treatment lane."""
        if not isinstance(request, dict) or set(request) - {
                'direction', 'move_type', 'partner_ids', 'partner_name', 'account_ids', 'account_name', 'account_code', 'chart_prefix', 'account_menu', 'tax_menu', 'tax_ids', 'mapping_selection', 'accounting_date', 'sections', 'reporting_search', 'reporting_form', 'reporting_after'}:
            raise UserError('candidate_context requires the documented native selectors')
        if 'account_code' in request and (not isinstance(request['account_code'], str)
                or not re.fullmatch(r'[0-9]{1,12}', request['account_code'])):
            raise UserError('candidate_context account_code requires a 1..12 digit chart code prefix')
        if 'chart_prefix' in request:
            if not isinstance(request['chart_prefix'], str) or not re.fullmatch(r'[0-9]{0,12}', request['chart_prefix']):
                raise UserError('candidate_context chart_prefix requires an empty root or a 1..12 digit PCN code')
            if any(key in request for key in ('account_ids', 'account_name', 'account_code')):
                raise UserError('chart_prefix navigates the official chart; select accounts by IDs, name or code separately')
        if any(k in request for k in ('reporting_search', 'reporting_form', 'reporting_after')) and not request.get('accounting_date'):
            raise UserError('Reporting metadata selection requires the actual accounting_date')
        if request.get('reporting_form', 'TVA_DECA') not in {'TVA_DECA', 'TVA_DECAS'}:
            raise UserError('Select an installed annual TVA form')
        direction = request.get('direction')
        accounting_day = self._context_date(request.get('accounting_date'))
        if direction not in {'purchase', 'sale'} or limit > 20:
            raise UserError('candidate_context requires purchase/sale direction and limit 1..20')
        move_types = ['in_invoice', 'in_refund'] if direction == 'purchase' else ['out_invoice', 'out_refund']
        move_type = request.get('move_type', move_types[0])
        if move_type not in move_types:
            raise UserError('candidate_context move_type contradicts direction')
        for key in ('partner_ids', 'account_ids', 'tax_ids'):
            values = request.get(key, [])
            if (not isinstance(values, list) or len(values) > 20
                    or any(type(value) is not int or value <= 0 for value in values)
                    or len(set(values)) != len(values)):
                raise UserError('candidate_context requires at most 20 distinct positive native IDs: ' + key)
        for key in ('partner_name', 'account_name'):
            if key in request and (not isinstance(request[key], str) or not request[key].strip()
                                   or len(request[key]) > 160):
                raise UserError('candidate_context native name selection must be bounded nonblank text')
        mapping_selection = None
        if 'mapping_selection' in request:
            selected = request['mapping_selection']
            if (not isinstance(selected, dict) or set(selected) - {'scope', 'position_ids'}
                    or not isinstance(selected.get('scope'), str)
                    or selected.get('scope') not in {'selected_taxes', 'positions', 'all_company'}):
                raise UserError('mapping_selection requires selected_taxes, positions or all_company scope')
            position_ids = selected.get('position_ids', [])
            if (not isinstance(position_ids, list) or len(position_ids) > 20
                    or any(type(value) is not int or value <= 0 for value in position_ids)
                    or len(set(position_ids)) != len(position_ids)):
                raise UserError('mapping_selection requires at most 20 distinct positive native position IDs')
            if selected['scope'] == 'positions' and not position_ids:
                raise UserError('positions mapping scope requires explicit native position IDs')
            if selected['scope'] == 'all_company' and position_ids:
                raise UserError('all_company mapping scope cannot restrict positions')
            if selected['scope'] == 'selected_taxes' and not request.get('tax_ids'):
                raise UserError('selected_taxes mapping scope requires explicit native tax_ids')
            mapping_selection = dict(selected, position_ids=position_ids)
            if selected['scope'] == 'selected_taxes':
                mapping_selection['tax_ids'] = request['tax_ids']
        sections = request.get('sections', ['partners', 'history', 'accounts', 'taxes', 'bank'])
        available = {'partners', 'history', 'accounts', 'taxes', 'bank'}
        if (not isinstance(sections, list) or not sections
                or any(not isinstance(s, str) or s not in available for s in sections)):
            raise UserError('Candidate sections require partners, history, accounts, taxes or bank')
        if mapping_selection is not None and 'taxes' not in sections:
            raise UserError('Fiscal mapping selection requires the taxes section')
        rid = lambda value: value[0] if isinstance(value, (list, tuple)) and value else value
        # History is a dependency only when requested or needed to find candidates.
        need_history = ('history' in sections
                        or 'accounts' in sections and not (request.get('account_ids') or request.get('account_name') or request.get('account_code') or 'chart_prefix' in request)
                        or 'taxes' in sections and not request.get('tax_ids'))
        if 'chart_prefix' in request and 'accounts' not in sections:
            raise UserError('chart_prefix navigation requires the accounts section')
        if request.get('account_menu') is not None:
            if request['account_menu'] is not True or set(request) - {'direction', 'account_menu', 'accounting_date', 'sections'}:
                raise UserError('account_menu is a standalone true selector with an optional accounting_date')
            menu = self.env['account.account']._lu_account_menu(accounting_day.year, company)
            if menu.get('state') == 'resolved':
                # One direction per call: purchases (classes 2/3/6) or sales (class 7).
                menu = {key: value for key, value in menu.items() if key not in ({'purchase', 'sale'} - {direction})}
            return {'company_id': company.id, 'direction': direction, 'accounting_date': str(accounting_day),
                    'account_menu': menu}
        if request.get('tax_menu') is not None:
            if set(request) - {'direction', 'move_type', 'tax_menu', 'account_ids', 'accounting_date', 'sections'}:
                raise UserError('tax_menu combines only with direction, move_type and the chosen account_ids')
            return {'company_id': company.id, 'direction': direction, 'move_type': move_type,
                    'tax_menu': self._candidate_tax_menu(company, direction, move_type, request['tax_menu'],
                                                         request.get('account_ids', []), limit)}
        chart = None
        partners = {'state': 'not_requested', 'records': [], 'has_more': None}
        if ('partners' in sections or need_history) and (request.get('partner_ids') or request.get('partner_name')):
            domain = ['|', ('company_id', '=', False), ('company_id', '=', company.id)]
            if request.get('partner_ids'):
                domain.append(('id', 'in', request['partner_ids']))
            if request.get('partner_name'):
                domain.append(('name', 'ilike', request['partner_name']))
            partners = self._candidate_read('res.partner', ['id', 'name', 'vat', 'country_id', 'company_id'],
                        domain, limit, ('name', 'company_id'))
            missing = sorted(set(request.get('partner_ids', [])) - {row['id'] for row in partners['records']})
            if missing:
                partners['unreturned_selected_ids'] = missing
            partners['meaning'] = 'Name matches/history do not establish counterparty identity or legal relevance.'
        partner_ids = [row['id'] for row in partners['records']]
        history = {'state': 'not_requested', 'records': [], 'has_more': None, 'votes': [],
                   'meaning': 'One posted invoice vote per partner/account/tax combination; candidates, not decisions.'}
        if partner_ids and need_history:
            history = self._candidate_read('account.move.line',
                ['id', 'move_id', 'partner_id', 'account_id', 'tax_ids', 'date', 'display_type', 'name', 'product_id'],
                [('company_id', '=', company.id), ('move_id.state', '=', 'posted'),
                 ('move_id.move_type', 'in', move_types), ('partner_id', 'in', partner_ids),
                 ('display_type', '=', 'product')], 1000,
                ('move_id', 'partner_id', 'account_id', 'tax_ids', 'date', 'display_type'), 'date desc,id desc')
            votes, seen, account_seen, tax_seen = {}, set(), set(), set()
            for row in history['records']:
                key = (rid(row['partner_id']), rid(row['account_id']), tuple(sorted(row['tax_ids'])))
                invoice = rid(row['move_id'])
                account_seen.add((invoice, key[1]))
                tax_seen.update((invoice, tax) for tax in key[2])
                if (invoice, key) in seen:
                    continue
                seen.add((invoice, key))
                entry = votes.setdefault(key, {'partner_id': key[0], 'account_id': key[1], 'tax_ids': list(key[2]),
                    'invoice_votes': 0, 'latest_source_record': invoice,
                    'latest_source_line': row['id'], 'latest_date': row['date'],
                    'latest_line_description': row.get('name'), 'latest_product': row.get('product_id')})
                entry['invoice_votes'] += 1
            history['votes'] = sorted(votes.values(), key=lambda row: (-row['invoice_votes'], row['account_id']))[:limit]
            history['votes_has_more'] = len(votes) > limit
            for name, observed in (('account_votes', account_seen), ('tax_votes', tax_seen)):
                counts = {}
                for invoice, native_id in observed:
                    counts[native_id] = counts.get(native_id, 0) + 1
                history[name] = [{'id': native_id, 'invoice_votes': count} for native_id, count in
                                 sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:limit]]
                history[name + '_has_more'] = len(counts) > limit
            history['meaning'] = 'One vote per posted invoice/combination in this bounded direction/company selection; no treatment inferred.'
            # Exact source records remain available via the unchanged native query.
            history.pop('records')
        if 'accounts' in sections:
            try:
                account_fields = self.env['account.account']._fields
            except KeyError:
                account_fields = {}
            if 'company_ids' in account_fields:
                account_domain = [('company_ids', 'in', [company.id])]
            elif 'company_id' in account_fields:
                account_domain = [('company_id', '=', company.id)]
            else:
                account_domain = None
            account_ids = request.get('account_ids') or [row['account_id'] for row in history['votes']]
            if 'chart_prefix' in request:
                chart = self.env['account.account']._lu_pcn_navigation(
                    accounting_day.year, request['chart_prefix'], company, limit)
                account_ids = chart.get('account_ids') or []
            if 'chart_prefix' in request and not account_ids:
                accounts = {'state': 'not_listed', 'records': [], 'has_more': None,
                            'reason': 'chart_level_lists_nodes_only' if chart.get('state') == 'resolved' else chart.get('reason'),
                            'next_action': 'Narrow with a child chart code; accounts appear at a leaf or when few remain.'}
            elif not account_ids and not request.get('account_name') and not request.get('account_code'):
                accounts = {'state': 'not_selected', 'reason': 'no_selected_accounts_or_posted_history',
                            'records': [], 'has_more': None,
                            'next_action': 'Select actual account IDs, an account name or a chart code prefix; a listed account is a candidate, not a treatment.'}
            elif account_domain is None:
                accounts = {'state': 'unknown', 'reason': 'native_account_model_or_company_scope_unavailable',
                            'records': [], 'has_more': None}
            else:
                if account_ids:
                    account_domain.append(('id', 'in', account_ids))
                if request.get('account_name'):
                    account_domain.append(('name', 'ilike', request['account_name']))
                if request.get('account_code'):
                    account_domain.append(('code', '=like', request['account_code'] + '%'))
                accounts = self._candidate_read('account.account',
                    ['id', 'code', 'name', 'account_type', 'deprecated', 'reconcile', 'group_id', 'company_id', 'company_ids', 'tax_ids',
                     'lu_vat_purchase_category', 'lu_annual_vat_fields', 'lu_pcn_code', 'lu_default_pcn_code',
                     'lu_default_annual_vat_fields', 'lu_default_purchase_category',
                     'lu_annual_vat_override_set', 'lu_purchase_category_override_set',
                     'lu_reporting_reason', 'lu_reporting_evidence_json', 'lu_reporting_review_required'],
                    account_domain, limit, ('code', 'name', 'account_type'))
                forbidden = {'income', 'income_other'} if direction == 'purchase' else {'expense', 'expense_direct_cost', 'expense_depreciation'}
                resolutions = self.env['account.account'].browse([r['id'] for r in accounts['records']])._lu_pcn_resolution(accounting_day.year)
                effective = self.env['account.account'].browse([r['id'] for r in accounts['records']])._lu_annual_reporting_fields(accounting_day.year, request.get('reporting_form', 'TVA_DECA'))
                try:
                    annual_labels = field_labels(request.get('reporting_form', 'TVA_DECA'), accounting_day.year,
                                                 sorted({f for fields in effective.values() for f in fields}))
                except (ValueError, KeyError, OSError):
                    annual_labels = {}
                for row in accounts['records']:
                    row['effective_annual_fields'] = effective[row['id']]
                    # Same official-label treatment as chart and tax rows: code next to its meaning.
                    row['annual_vat_fields'] = [{'field': field, 'label': annual_labels.get(field)}
                                                for field in effective[row['id']]]
                    row['direction_compatible'] = row['account_type'] not in forbidden
                    row['pcn_resolution'] = resolutions[row['id']]
                    row['selection_basis'] = ('chart_node' if 'chart_prefix' in request else
                        'explicit_id' if request.get('account_ids') else
                        'native_name_match' if request.get('account_name') else
                        'native_code_prefix' if request.get('account_code') else 'posted_partner_history')
                    row['posted_history'] = [vote for vote in history['votes'] if vote['account_id'] == row['id']]
                    row['purpose'] = {'native_name': row['name'], 'native_type': row['account_type'],
                        'evidenced_reason': row.get('lu_reporting_reason') or None}
                    row['reporting_basis'] = {'annual': 'explicit_override' if row.get('lu_annual_vat_override_set') else 'native_default',
                        'purchase_category': 'explicit_override' if row.get('lu_purchase_category_override_set') else 'native_default',
                        'year': accounting_day.year, 'form': request.get('reporting_form', 'TVA_DECA')}
                    row['tax_scope'] = 'Account tax_ids are native defaults only. Actual VAT consequences require selected transaction taxes, fiscal position and source treatment.'
                accounts['reporting_context'] = reporting_context(accounting_day.year, accounts['records'],
                    form=request.get('reporting_form', 'TVA_DECA'), search=request.get('reporting_search'),
                    limit=limit, after=request.get('reporting_after', 0))
                accounts['meaning'] = 'Actual chart fields; contrary-direction accounts require a supported exception, not label matching.'
        if 'taxes' in sections:
            history_tax_ids = sorted({tax for row in history['votes'] for tax in row['tax_ids']})
            tax_ids = request.get('tax_ids') or history_tax_ids[:20]
            history['tax_selection_has_more'] = not request.get('tax_ids') and len(history_tax_ids) > 20
            tax_domain = [('company_id', '=', company.id), ('type_tax_use', '=', direction)]
            if tax_ids:
                tax_domain.append(('id', 'in', tax_ids))
            taxes = self._candidate_read('account.tax',
                ['id', 'name', 'description', 'invoice_label', 'amount', 'amount_type', 'type_tax_use', 'tax_scope',
                 'company_id', 'active', 'price_include', 'tax_group_id', 'children_tax_ids',
                 'invoice_repartition_line_ids', 'refund_repartition_line_ids', 'tax_exigibility', 'country_id'],
                tax_domain, limit, ('name', 'type_tax_use', 'company_id'))
            if tax_ids:
                taxes['unreturned_selected_ids'] = sorted(set(tax_ids) - {row['id'] for row in taxes['records']})
            repartition_field = 'refund_repartition_line_ids' if move_type.endswith('_refund') else 'invoice_repartition_line_ids'
            lines = sorted({value for row in taxes['records'] for value in row.get(repartition_field, [])})
            repartitions = self._candidate_read('account.tax.repartition.line',
                ['id', 'tax_id', 'factor_percent', 'repartition_type', 'account_id', 'tag_ids', 'document_type'],
                [('id', 'in', lines)], 200, ('factor_percent', 'repartition_type', 'account_id', 'tag_ids', 'document_type'))
            tags = self._candidate_read('account.account.tag', ['id', 'name', 'applicability', 'country_id'],
                [('id', 'in', sorted({tag for row in repartitions['records'] for tag in row['tag_ids']}))],
                200, ('name', 'applicability'))
            reporting = (self._candidate_tax_reporting(tags['records'], company)
                if taxes['state'] == repartitions['state'] == tags['state'] == 'observed'
                and not any(row['has_more'] or row.get('unreturned_selected_ids') for row in (taxes, repartitions, tags))
                and repartition_field not in taxes['missing_fields'] else
                {'state': 'unknown', 'reason': 'tax_repartition_or_tag_inputs_unavailable_or_truncated'})
            inspected_tax_ids = {row['id'] for row in taxes['records']}
            uninspected_children = sorted({child for row in taxes['records']
                                          for child in row.get('children_tax_ids', [])
                                          if child not in inspected_tax_ids})
            if uninspected_children:
                reporting.update(state='unknown', reason='native_group_tax_children_not_inspected',
                                 uninspected_child_tax_ids=uninspected_children)
            positions, mappings = self._candidate_fiscal_mappings(company, mapping_selection, limit)
            rid = lambda value: value[0] if isinstance(value, (list, tuple)) and value else value
            mappings['uninspected_linked_tax_ids'] = sorted({rid(row[field]) for row in mappings['records']
                for field in ('tax_src_id', 'tax_dest_id') if row[field] and rid(row[field]) not in inspected_tax_ids})
            if mapping_selection is not None and mapping_selection['scope'] == 'selected_taxes' and taxes.get('unreturned_selected_ids'):
                mappings['coverage']['state'] = 'unknown'
                mappings['coverage']['limits'].append('selected_tax_metadata_unreturned')
        result = {'company_id': company.id, 'direction': direction, 'move_type': move_type, 'selection': request,
                  'requested_sections': list(dict.fromkeys(sections)),
                  'not_requested_sections': sorted(available - set(sections)),
                  'meaning': 'Read-only native candidates/configuration. No amounts calculated, identity/treatment selected or permission granted.',
                  'fallback': 'Use ordinary inspect exact model/fields/domain for unknown, missing or truncated selections.'}
        if 'partners' in sections: result['partners'] = partners
        if 'history' in sections: result['history'] = history
        if 'accounts' in sections: result['accounts'] = accounts
        if 'accounts' in sections and chart is not None: result['chart'] = chart
        if 'taxes' in sections:
            result.update(taxes=taxes, repartition_field=repartition_field, repartitions=repartitions,
                          signed_tags=tags, reporting=reporting, fiscal_positions=positions, fiscal_mappings=mappings)
        if 'accounts' in sections or 'bank' in sections:
            result['accounting_date'] = str(accounting_day)
            result['accounting_date_basis'] = 'selected' if request.get('accounting_date') else 'current_native_date'
        if 'bank' in sections:
            result['bank_context'] = self._bank_context(company, limit, request.get('accounting_date'))
        result['observation_sha256'] = digest(result)
        if len(canonical(result).encode()) > 64 * 1024:
            return {'state': 'unknown', 'reason': 'candidate_context_delivery_budget_exceeded',
                    'company_id': company.id, 'direction': direction, 'move_type': move_type,
                    'observation_sha256': result['observation_sha256'],
                    'native_queries': {key: value.get('native_query') for key, value in result.items()
                                       if isinstance(value, dict) and value.get('native_query')},
                    'fallback_queries': {key: value.get('fallback_query') for key, value in result.items()
                                         if isinstance(value, dict) and value.get('fallback_query')},
                    'fallback': 'Inspect exact native fields/domains; observation hash is not a retained artifact or treatment.'}
        return result

    def _candidate_tax_menu(self, company, direction, move_type, selection, account_ids, limit):
        """Installed taxes grouped by their native VAT-return effect, for one transaction.

        A family is the set of VAT-return boxes a tax's base and tax lines feed, with
        rates and box numbers removed: taxes that differ only by rate share a family;
        business and non-business, goods and services, domestic, intra-Community,
        import and reverse-charge effects stay apart. Names are not interpreted.
        The account's and company's default taxes are marked, never preferred.
        """
        if not isinstance(selection, dict) or set(selection) - {'family', 'rate', 'include_archived'}:
            raise UserError('tax_menu accepts family, rate and include_archived')
        family_wanted, rate = selection.get('family'), selection.get('rate')
        if family_wanted is not None and (not isinstance(family_wanted, str) or not re.fullmatch(r'[0-9a-f]{8}', family_wanted)):
            raise UserError('tax_menu family is an 8-character key returned by the family list')
        if rate is not None and (type(rate) not in (int, float) or not 0 <= rate <= 100):
            raise UserError('tax_menu rate is the evidenced percentage, 0..100')
        Tax = self.env['account.tax'].with_context(active_test=False)
        taxes = Tax.search([('company_id', '=', company.id), ('type_tax_use', '=', direction)], order='sequence, id')
        if len(taxes) > 400:
            return {'state': 'unknown', 'reason': 'tax_catalog_exceeds_bound', 'count': len(taxes)}
        refund = move_type.endswith('_refund')
        lines = taxes.mapped('refund_repartition_line_ids' if refund else 'invoice_repartition_line_ids')
        tags = lines.mapped('tag_ids')
        reporting = self._candidate_tax_reporting([{'id': t.id, 'name': t.name, 'applicability': t.applicability,
            'country_id': [t.country_id.id, t.country_id.name] if t.country_id else False} for t in tags], company)
        paths = {row['tag_id']: [[part['name'] for part in meaning['path']] for meaning in row['meanings']]
                 for row in reporting.get('tag_meanings', [])}

        def neutral(name):
            # "713 - base 14%" -> "base": drop box numbers and rates, keep the meaning.
            name = re.sub(r'^\s*[0-9]{3}\s*-\s*', '', name or '')
            return ' '.join(re.sub(r'\b[0-9]+(?:[.,][0-9]+)?\s*%', '', name).split()).strip(' :-')

        def effects(tax):
            rows = []
            for line in (tax.refund_repartition_line_ids if refund else tax.invoice_repartition_line_ids):
                for tag in line.tag_ids:
                    for path in paths.get(tag.id) or [[]]:
                        rows.append({'kind': line.repartition_type, 'sign': (tag.name or ' ')[0] if (tag.name or '')[:1] in '+-' else '',
                                     'box': ' > '.join(path[-2:]) if path else (tag.name or ''),
                                     'meaning': ' > '.join(neutral(part) for part in path[-2:]) if path else 'unresolved tag ' + (tag.name or '')})
            return rows

        # Native provenance and downstream effect, shown as data: the localization
        # template a tax was created from and the fiscal positions that map it.
        templates = {row['res_id']: row['module'] + '.' + row['name'] for row in self.env['ir.model.data'].search_read(
            [('model', '=', 'account.tax'), ('res_id', 'in', taxes.ids)], ['module', 'name', 'res_id'])}
        mapped = {}
        for mapping in self.env['account.fiscal.position.tax'].search([('position_id.company_id', '=', company.id),
                ('tax_src_id', 'in', taxes.ids)]):
            mapped.setdefault(mapping.tax_src_id.id, []).append(
                mapping.position_id.name + ': ' + (mapping.tax_dest_id.name if mapping.tax_dest_id else 'no tax'))
        defaults = {}
        accounts = self.env['account.account'].browse([i for i in account_ids if isinstance(i, int)]).exists()
        for account in accounts:
            for tax in account.tax_ids:
                defaults.setdefault(tax.id, []).append('account ' + (account.code or str(account.id)))
        company_default = company['account_purchase_tax_id' if direction == 'purchase' else 'account_sale_tax_id'] \
            if ('account_purchase_tax_id' if direction == 'purchase' else 'account_sale_tax_id') in company._fields else False
        if company_default:
            defaults.setdefault(company_default.id, []).append('company default')
        families = {}
        for tax in taxes:
            rows = effects(tax)
            signature = sorted({(row['kind'], row['sign'], row['meaning']) for row in rows})
            key = hashlib.sha256(json.dumps(signature).encode()).hexdigest()[:8]
            family = families.setdefault(key, {'family': key, 'vat_return_effect': [
                f"{kind} {sign}{meaning}".strip() for kind, sign, meaning in signature] or ['no VAT-return line'],
                'taxes': [], 'active': 0, 'archived': 0})
            family['active' if tax.active else 'archived'] += 1
            family['taxes'].append((tax, rows))
        def row(tax, rows):
            return {'id': tax.id, 'name': tax.name, 'rate': tax.amount, 'amount_type': tax.amount_type,
                    'price_include': tax.price_include, 'active': tax.active,
                    'label': tax.invoice_label or tax.description or None, 'defaults': defaults.get(tax.id, []),
                    'template': templates.get(tax.id), 'fiscal_position_mappings': mapped.get(tax.id, [])[:6],
                    'vat_return': [f"{r['kind']} {r['sign']}{r['box']}" for r in rows]}
        def keep(tax):
            return ((rate is None or tax.amount == rate)
                    and (tax.active or selection.get('include_archived') or rate is not None or tax.id in defaults))
        result = {'state': 'observed' if reporting.get('state') == 'observed' else 'partial',
                  'direction': direction, 'document_type': 'refund' if refund else 'invoice',
                  'filters': {'family': family_wanted, 'rate': rate, 'include_archived': bool(selection.get('include_archived'))},
                  'defaults': [{**row(tax, effects(tax)), 'family': next(k for k, f in families.items() if any(t == tax for t, _ in f['taxes']))}
                               for tax in Tax.browse(sorted(defaults)) if tax.exists() and tax.type_tax_use == direction],
                  'reporting_state': reporting.get('state'), 'reporting_limits': reporting.get('reason')}
        if family_wanted:
            family = families.get(family_wanted)
            if family is None:
                raise UserError('Unknown tax family for this company, direction and document type')
            listed = [row(tax, rows) for tax, rows in family['taxes'] if keep(tax)]
            result['family'] = {'family': family_wanted, 'vat_return_effect': family['vat_return_effect'],
                                'taxes': listed[:60], 'has_more': len(listed) > 60,
                                'not_listed_archived': sum(1 for tax, _ in family['taxes'] if not keep(tax))}
            return result
        summary, hidden = [], 0
        for key, family in families.items():
            kept = [tax for tax, _ in family['taxes'] if keep(tax)]
            if not kept:
                hidden += 1
                continue
            summary.append({'family': key, 'vat_return_effect': family['vat_return_effect'],
                            'active': family['active'], 'archived': family['archived'],
                            'rates': sorted({tax.amount for tax in kept}),
                            'taxes': [[tax.id, tax.name, tax.amount] for tax in kept][:8],
                            'has_more': len(kept) > 8})
        result['families'] = summary
        result['families_not_listed'] = {'count': hidden, 'reason': 'Only archived taxes, or none at the selected rate; '
            'add --include-archived-taxes or the evidenced --tax-rate to list them (archived rates may apply to earlier dates).'}
        result['next'] = ('Choose the family whose VAT-return effect matches the evidenced treatment; list it with '
                          '--tax-family KEY (add --tax-rate R for the printed rate). Defaults are configuration, not evidence.')
        return result

    def _candidate_capabilities(self, terms, limit):
        """Inspect deployed metadata together; presence does not prove calculation support."""
        if (not isinstance(terms, list) or not 1 <= len(terms) <= 5
                or any(not isinstance(term, str) or not term.strip() or len(term) > 64 for term in terms)):
            raise UserError('Capabilities require 1..5 nonblank search terms of at most 64 characters')
        terms = list(dict.fromkeys(terms))
        def domain(names):
            predicates = [(name, 'ilike', term) for name in names for term in terms]
            return ['|'] * (len(predicates) - 1) + predicates
        result = {'terms': terms,
                  'models': self._candidate_read('ir.model', ['model', 'name'], domain(['model', 'name']), limit, ('model', 'name')),
                  'modules': self._candidate_read('ir.module.module', ['name', 'state'], domain(['name']), limit, ('name', 'state')),
                  'meaning': 'Native metadata only. Module state and field presence are not proof that a requested calculation or workflow is supported. Missing/truncated metadata stays unknown.'}
        try:
            fields_by_name = self.env['account.move']._fields
        except KeyError:
            fields_by_name = None
        matches = []
        for name, field in sorted((fields_by_name or {}).items()):
            label = getattr(field, 'string', '') or ''
            if any(term.casefold() in (name + ' ' + label).casefold() for term in terms):
                matches.append({'name': name, 'type': getattr(field, 'type', None),
                                'string': label, 'readonly': getattr(field, 'readonly', None)})
        result['account_move_fields'] = {'state': 'observed' if fields_by_name is not None else 'unknown',
            'records': matches[:limit], 'has_more': len(matches) > limit,
            'next_action': 'Use fields account.move FIELD for an exact contract, or knowledge for the installed operation.'}
        return result

    @api.model
    def inspect(self, query=None):
        query = query or {}
        company = self._company()
        limit = query.get('limit', 20)
        if type(limit) is not int or not 1 <= limit <= 100:
            raise UserError('Use limit 1..100')
        if sum(key in query for key in ('model', 'candidate_context', 'bank_context', 'capabilities')) > 1:
            raise UserError('Select one native model, candidate, bank or capability query')
        if 'bank_context' in query:
            if query['bank_context'] is not True:
                raise UserError('bank_context requires true')
            return {'bank_context': self._bank_context(company, limit, query.get('accounting_date'))}
        if 'capabilities' in query:
            return {'capabilities': self._candidate_capabilities(query['capabilities'], limit)}
        if 'candidate_context' in query:
            if query.get('model'):
                raise UserError('Select candidate_context or an exact model query, not both')
            return {'candidate_context': self._candidate_context(company, query['candidate_context'], limit)}
        if query.get('model'):
            for option in ('active_test', 'preserve_domain'):
                if option in query and type(query[option]) is not bool:
                    raise UserError('Exact native inspection ' + option + ' must be a boolean')
            model = self.env[query['model']]
            if 'active_test' in query:
                model = model.with_context(active_test=query['active_test'])
            names = query.get('fields')
            if not isinstance(names, list) or not names:
                raise UserError('Exact selected fields required')
            domain = list(query.get('domain', [])) + [('id', '>', query.get('after', 0))]
            if 'company_id' in model._fields and not query.get('preserve_domain', False):
                domain.append(('company_id', '=', company.id))
            rows = model.search_read(domain, names, order='id', limit=limit + 1)
            return {'records': rows[:limit], 'has_more': len(rows) > limit,
                    'next_after': rows[min(limit, len(rows)) - 1]['id'] if rows else query.get('after', 0)}
        partner_ids = query.get('partner_ids', [])
        history = self.env['account.move.line'].search([
            ('company_id', '=', company.id), ('parent_state', '=', 'posted'),
            ('partner_id', 'in', partner_ids), ('display_type', '=', 'product')], order='date desc,id desc', limit=1000)
        # Rank by native historical occurrences; amount/rate arithmetic is absent.
        candidates = {}
        for row in history:
            key = (row.partner_id.id, row.account_id.id, tuple(row.tax_ids.ids))
            if key not in candidates:
                candidates[key] = {'partner_id': key[0], 'account_id': key[1], 'tax_ids': list(key[2]),
                    'occurrences': 0, 'latest_source_record': row.move_id.id, 'latest_date': str(row.date)}
            candidates[key]['occurrences'] += 1
        ranked = sorted(candidates.values(), key=lambda r: (-r['occurrences'], r['account_id'], r['partner_id']))[:limit]
        partners = self.env['res.partner'].search_read([('name', 'ilike', query.get('partner_name', ''))],
            ['name', 'vat', 'company_id'], order='id', limit=limit + 1) if query.get('partner_name') else []
        moves = self.env['account.move'].search_read([('company_id', '=', company.id),
            ('move_type', '!=', 'entry'), ('payment_state', '!=', 'paid')],
            ['ref', 'date', 'move_type', 'state', 'partner_id', 'amount_total', 'amount_residual', 'payment_state'],
            order='date,id', limit=limit + 1)
        bank = self.env['account.bank.statement.line'].search_read([('company_id', '=', company.id), ('is_reconciled', '=', False)],
            ['date', 'payment_ref', 'amount', 'journal_id', 'partner_id', 'move_id', 'is_reconciled'], order='date,id', limit=limit + 1)
        matches = [{'bank_id': b['id'], 'move_ids': [m['id'] for m in moves[:limit]
                   if m['ref'] and m['ref'] in (b['payment_ref'] or '')], 'basis': 'exact_reference_hint_only'} for b in bank[:limit]]
        return {'company': company.read([f for f in ('name', 'vat', 'company_registry', 'currency_id',
            'fiscalyear_last_day', 'fiscalyear_last_month', 'l10n_lu_vat_filing_regime', 'l10n_lu_ecdf_matricule') if f in company._fields])[0],
            'bank_context': self._bank_context(company, limit, query.get('accounting_date')),
            'partners': partners[:limit], 'ranked_history_candidates': ranked,
            'history_truncated': len(history) == 1000, 'open_moves': moves[:limit],
            'open_bank_movements': bank[:limit], 'likely_matches': matches,
            'has_more': {'partners': len(partners) > limit, 'moves': len(moves) > limit, 'bank': len(bank) > limit},
            'settlement': self.status(limit=limit)}

    def _working_vat_dates(self, company, dates, today):
        """Fill routine working periods, without asserting activity or coverage."""
        if company.l10n_lu_vat_filing_regime not in {'monthly', 'quarterly'}:
            return dates
        past = [day for day in dates if day <= today]
        if not past:
            return dates
        first = min(past)
        cursor = date(first.year, first.month, 1)
        probes = [cursor]
        while (cursor.year, cursor.month) < (today.year, today.month):
            cursor = date(cursor.year + 1, 1, 1) if cursor.month == 12 else date(cursor.year, cursor.month + 1, 1)
            probes.append(cursor)
        return sorted(set([*dates, *probes]))

    def _scopes(self, company, dates, kind):
        model = self.env[REPORTS[kind]]
        existing = model.search([('company_id', '=', company.id)])
        scopes = {}
        if kind == 'annual_vat':
            if not dates:
                return []
            regime = company._lu_vat_declaration_regime()
            if regime not in {'monthly', 'quarterly', 'annual_only'}:
                raise UserError('native_vat_filing_frequency_not_configured')
            for year in sorted({day.year for day in dates}):
                known = existing.filtered(lambda r: r.year == year)
                if any(r.filing_regime != regime for r in known):
                    raise UserError('annual_vat_filing_configuration_conflict')
                scopes[str(year)] = {'year': year, 'filing_regime': regime, 'source_mode': 'ledger'}
            return list(scopes.values())
        for day in dates:
            if kind == 'year_end':
                known = {(r.period_start, r.period_end) for r in existing if r.period_start <= day <= r.period_end}
                if len(known) > 1:
                    raise UserError('report_period_ambiguous')
                if known:
                    start, end = next(iter(known))
                else:
                    native = company.compute_fiscalyear_dates(day)
                    start, end = native['date_from'], native['date_to']
                    # A default calendar year must never cover an established
                    # exceptional/deed-defined year, even if day precedes it.
                    if any(r.period_start <= end and start <= r.period_end for r in existing):
                        raise UserError('posted_activity_outside_financial_year')
                    if any(v['period_start'] <= str(end) and str(start) <= v['period_end']
                           and (v['period_start'], v['period_end']) != (str(start), str(end))
                           for v in scopes.values()):
                        raise UserError('report_period_ambiguous')
                values = {'period_start': str(start), 'period_end': str(end)}
            else:
                frequency = company.l10n_lu_vat_filing_regime
                if frequency == 'annual_only':
                    return []  # The native annual adapter owns annual-only preparation.
                if frequency not in {'monthly', 'quarterly'}:
                    raise UserError('native_vat_filing_frequency_not_configured')
                step = 1 if frequency == 'monthly' else 3
                month = ((day.month - 1) // step) * step + 1
                start = date(day.year, month, 1)
                end = date(day.year, month + step - 1, calendar.monthrange(day.year, month + step - 1)[1])
                known = existing.filtered(lambda r: r.period_start == start and r.period_end == end)
                regimes = set(known.mapped('accounting_regime'))
                if len(regimes) > 1 or any(r.filing_frequency != frequency for r in known):
                    raise UserError('vat_filing_configuration_conflict')
                regime = next(iter(regimes)) if regimes else model.default_get(['accounting_regime']).get('accounting_regime')
                if regime not in {'cash', 'accrual'}:
                    raise UserError('native_vat_accounting_regime_not_configured')
                values = {'period_start': str(start), 'period_end': str(end),
                          'filing_frequency': frequency, 'accounting_regime': regime}
            scopes[digest(values)] = values
        return list(scopes.values())

    def _coverage_scopes(self, company, coverage, sources):
        start, end = validate_report_coverage(coverage, sources)
        kind = coverage['kind']
        if REPORTS[kind] not in self.env:
            raise UserError('native_report_model_missing')
        if kind == 'annual_vat':
            if start != date(start.year, 1, 1) or end != date(start.year, 12, 31):
                raise UserError('annual_vat_coverage_requires_exact_calendar_year')
            return self._scopes(company, [start], kind)
        if kind == 'year_end':
            # Native established exceptional periods take precedence. Probe
            # intersecting boundaries as well as endpoints so interior overlap
            # is detected without revisiting every calendar day.
            existing = self.env[REPORTS[kind]].search([('company_id', '=', company.id),
                ('period_start', '<=', end), ('period_end', '>=', start)])
            dates = sorted({start, end, *(day for row in existing for day in
                (row.period_start, row.period_end) if start <= day <= end)})
        else:
            # A monthly probe is sufficient for either supported native VAT
            # calendar. _scopes owns frequency/configuration and deduplication.
            dates, cursor = [start], date(start.year, start.month, 1)
            while (cursor.year, cursor.month) < (end.year, end.month):
                cursor = date(cursor.year + 1, 1, 1) if cursor.month == 12 else date(cursor.year, cursor.month + 1, 1)
                if cursor <= end:
                    dates.append(cursor)
        scopes = sorted(self._scopes(company, dates, kind), key=lambda scope: scope['period_start'])
        if not scopes:
            raise UserError('periodic_vat_coverage_unavailable_for_annual_only_configuration')
        if (scopes[0]['period_start'] != str(start) or scopes[-1]['period_end'] != str(end) or
                (kind == 'year_end' and len(scopes) != 1)):
            raise UserError('report_coverage_not_aligned_with_native_boundaries')
        cursor = start
        for index, scope in enumerate(scopes):
            scope_start, scope_end = date.fromisoformat(scope['period_start']), date.fromisoformat(scope['period_end'])
            if scope_start != cursor or scope_end < scope_start:
                raise UserError('report_coverage_native_scopes_overlap_or_leave_gaps')
            if index + 1 < len(scopes):
                cursor = scope_end + timedelta(days=1)
        return scopes

    def _coverage_key(self, kind, scope):
        return digest({'model': REPORTS[kind], 'year': scope['year']}) if kind == 'annual_vat' else digest({'model': REPORTS[kind], 'scope': scope})

    def _coverage_target(self, company, kind, scope, checkpoints):
        """Read-only preflight, shared by registration and bound-scope settlement."""
        name = REPORTS[kind]
        model = self.env[name]
        domain = [('company_id', '=', company.id)]
        if kind == 'annual_vat':
            domain.append(('year', '=', scope['year']))
        else:
            domain.extend([('period_start', '=', scope['period_start']), ('period_end', '=', scope['period_end'])])
        native = model.search(domain)
        editable = native.filtered(lambda r: not self._annual_vat_authoritative(r) if kind == 'annual_vat' else r.state not in AUTHORITATIVE)
        if (kind == 'annual_vat' and len(native) != len(editable)) or (native and not editable):
            raise UserError('authoritative_report_requires_correction_scope')
        if len(editable) > 1:
            raise UserError('duplicate_editable_report_scope')
        if editable:
            if kind == 'annual_vat' and editable.source_mode != 'ledger':
                raise UserError('annual_vat_existing_manual_draft_requires_review')
            for field, wanted in scope.items():
                if json.loads(canonical(getattr(editable, field))) != wanted:
                    raise UserError('report_coverage_native_configuration_conflict')
        key = self._coverage_key(kind, scope)
        trackers = checkpoints.search([('company_id', '=', company.id), ('key', '=', key)])
        if len(trackers) > 1:
            raise UserError('report_coverage_duplicate_checkpoint')
        if trackers and (trackers.report_model != name or not editable or trackers.report_id != editable.id):
            raise UserError('report_coverage_checkpoint_native_identity_mismatch')
        return model, editable, trackers, key

    def _coverage_binding(self, tracker, kind, scope):
        try:
            binding = json.loads((getattr(tracker, 'coverage_binding_json', None) if tracker else None) or '{}')
        except (TypeError, ValueError) as exc:
            raise UserError('report_coverage_binding_invalid') from exc
        if isinstance(binding, dict) and not binding:
            return {'schema_version': 1, 'kind': kind, 'scope': scope, 'requests': []}
        if (not isinstance(binding, dict) or set(binding) != {'schema_version', 'kind', 'scope', 'requests'} or
                type(binding['schema_version']) is not int or binding['schema_version'] != 1 or
                binding['kind'] != kind or not isinstance(binding['scope'], dict) or binding['scope'] != scope or
                not isinstance(binding['requests'], list) or not 1 <= len(binding['requests']) <= 100):
            raise UserError('report_coverage_binding_invalid')
        seen = set()
        for request in binding['requests']:
            if not isinstance(request, dict) or set(request) != {'coverage', 'sources', 'request_sha256'}:
                raise UserError('report_coverage_binding_invalid')
            validate_report_coverage(request['coverage'], request['sources'])
            identity = digest({'coverage': request['coverage'], 'sources': request['sources']})
            if request['request_sha256'] != identity or identity in seen or request['coverage']['kind'] != kind:
                raise UserError('report_coverage_binding_invalid')
            seen.add(identity)
        return binding

    @api.model
    def ensure_report_coverage(self, coverage, sources):
        """Register explicitly evidenced scope; never compute or claim readiness."""
        company = self._lock()
        scopes = self._coverage_scopes(company, coverage, sources)
        kind, name = coverage['kind'], REPORTS[coverage['kind']]
        checkpoints = self.env['eisledger.accounting.draft']
        normalized_sources = sorted(sources, key=lambda source: source['reference'])
        request = {'coverage': coverage, 'sources': normalized_sources}
        request['request_sha256'] = digest(request)
        targets, scope_cache = [], {request['request_sha256']: scopes}
        # Validate every native scope, checkpoint and binding before any create.
        for scope in scopes:
            model, report, tracker, key = self._coverage_target(company, kind, scope, checkpoints)
            binding = self._coverage_binding(tracker, kind, scope)
            for previous in binding['requests']:
                previous_key = previous['request_sha256']
                if previous_key not in scope_cache:
                    scope_cache[previous_key] = self._coverage_scopes(company, previous['coverage'], previous['sources'])
                if scope not in scope_cache[previous_key]:
                    raise UserError('report_coverage_bound_scope_configuration_changed')
            if request['request_sha256'] not in {item['request_sha256'] for item in binding['requests']}:
                if len(binding['requests']) >= 100:
                    raise UserError('report_coverage_binding_request_limit')
                binding = {**binding, 'requests': [*binding['requests'], request]}
            targets.append((scope, model, report, tracker, key, binding))
        result = {'company_id': company.id, 'kind': kind, 'model': name, 'record_ids': [],
                  'checkpoint_ids': [], 'coverage_binding_jsons': [], 'checkpoint_readbacks': [],
                  'scopes': scopes, 'request_sha256': request['request_sha256'],
                  'computed': False, 'readiness': 'not_assessed'}
        for scope, model, report, tracker, key, binding in targets:
            report = report or model.create({**scope, 'company_id': company.id, 'name': 'Eisledger draft ' + key[:24]})
            for field, wanted in scope.items():
                if json.loads(canonical(getattr(report, field))) != wanted:
                    raise UserError('report_coverage_created_native_readback_mismatch')
            if report.company_id != company:
                raise UserError('report_coverage_created_native_company_mismatch')
            if not tracker:
                tracker = checkpoints.create({'company_id': company.id, 'key': key, 'report_model': name,
                    'report_id': report.id, 'coverage_binding_json': canonical(binding)})
            elif tracker.coverage_binding_json != canonical(binding):
                tracker.write({'coverage_binding_json': canonical(binding)})
            wanted_checkpoint = {'id': tracker.id, 'company_id': company.id, 'key': key,
                'report_model': name, 'report_id': report.id, 'coverage_binding_json': canonical(binding)}
            observed_checkpoint = tracker.read(list(wanted_checkpoint), load=False)
            if observed_checkpoint != [wanted_checkpoint]:
                raise UserError('report_coverage_checkpoint_readback_mismatch')
            result['checkpoint_readbacks'].append(observed_checkpoint[0])
            # Native record association is explicit and can be selected by $ref.
            result['record_ids'].append(report.id)
            result['checkpoint_ids'].append(tracker.id)
            result['coverage_binding_jsons'].append(canonical(binding))
        return result

    def _coverage_scope_overlaps(self, kind, scope, blocked):
        if not isinstance(blocked, dict):
            return False
        try:
            if kind == 'annual_vat':
                return scope['year'] == blocked['year']
            return (date.fromisoformat(scope['period_start']) <= date.fromisoformat(blocked['period_end']) and
                    date.fromisoformat(blocked['period_start']) <= date.fromisoformat(scope['period_end']))
        except (KeyError, TypeError, ValueError):
            return False

    def _bound_coverage_scopes(self, company, kind, checkpoints):
        """Revalidate only explicitly registered scope, excluding invalid bindings."""
        scopes, blockers, excluded, scope_cache = {}, [], set(), {}
        bound = checkpoints.search([('company_id', '=', company.id), ('report_model', '=', REPORTS[kind])])
        for tracker in bound:
            raw = getattr(tracker, 'coverage_binding_json', None)
            if not raw or raw == '{}':
                continue
            stored_scope = None
            try:
                decoded = json.loads(raw)
                stored_scope = decoded.get('scope') if isinstance(decoded, dict) else None
                binding = self._coverage_binding(tracker, kind, stored_scope)
                native_scopes = []
                for request in binding['requests']:
                    identity = request['request_sha256']
                    if identity not in scope_cache:
                        try:
                            scope_cache[identity] = self._coverage_scopes(company, request['coverage'], request['sources'])
                        except (UserError, ValueError, TypeError, KeyError, AttributeError) as exc:
                            scope_cache[identity] = exc
                    current = scope_cache[identity]
                    if isinstance(current, Exception):
                        raise current
                    if stored_scope not in current:
                        raise UserError('report_coverage_bound_scope_configuration_changed')
                    native_scopes.extend(current)
                if stored_scope not in native_scopes:
                    raise UserError('report_coverage_bound_scope_configuration_changed')
                _, report, observed, key = self._coverage_target(company, kind, stored_scope, checkpoints)
                if not report or not observed or observed.id != tracker.id:
                    raise UserError('report_coverage_checkpoint_native_identity_mismatch')
                scopes[key] = stored_scope
            except (UserError, ValueError, TypeError, KeyError, AttributeError) as exc:
                excluded.add(tracker.key)
                if isinstance(stored_scope, dict):
                    try:
                        excluded.add(self._coverage_key(kind, stored_scope))
                    except (KeyError, TypeError, ValueError):
                        pass
                blockers.append({'owner': 'configuration' if any(word in str(exc) for word in ('configured', 'configuration')) else 'review',
                    'reason': str(exc)[:1500], 'model': REPORTS[kind], 'checkpoint_id': tracker.id,
                    'record_id': tracker.report_id, 'scope': stored_scope})
        return list(scopes.values()), blockers, excluded

    def _fingerprint(self, report):
        company = self.env.company
        # Include prior-year activity: native annual reports own comparatives.
        annual_vat = report._name == REPORTS['annual_vat']
        start = date(report.year, 1, 1) if annual_vat else report.period_start
        end = date(report.year, 12, 31) if annual_vat else report.period_end
        if report._name == 'lu.annual.accounts':
            start, _ = report._financial_periods()
        moves = self.env['account.move'].search([('company_id', '=', company.id),
            ('date', '>=', start), ('date', '<=', end)])
        lines = self.env['account.move.line'].search([('move_id', 'in', moves.ids)])
        inputs = report.read([f for f in (ANNUAL_VAT_INPUTS if annual_vat else REPORT_INPUTS)
                              if f in report._fields], load=False)[0]
        if annual_vat:
            # Computed annual fields/snapshots are outputs. Explicit manual fields
            # remain inputs on an existing manual draft, which we never overwrite.
            if report.source_mode != 'ledger':
                inputs.update(report.read(['field_values_json', 'periodic_snapshots_json'], load=False)[0])
            versions = report.periodic_version_ids
            if not versions and report.filing_regime != 'annual_only' and 'lu.vat.declaration' in self.env:
                periodic = self.env['lu.vat.declaration'].search([
                    ('company_id', '=', company.id), ('period_start', '>=', start), ('period_end', '<=', end)])
                versions = periodic.filtered(lambda r: r.filing_frequency == report.filing_regime).mapped('filing_version_id')
            inputs['native_periodic_sources'] = versions.read(
                ['source_model', 'source_id', 'snapshot_sha256', 'xml_sha256'], load=False)
        for key, value in inputs.items():
            if isinstance(value, bytes):
                inputs[key] = digest(value.decode('ascii'))
        configuration = {}
        configuration_models = ('account.account', 'account.tax', 'account.account.tag', 'account.tax.repartition.line',
                                'account.report', 'account.report.line', 'account.report.expression', 'ir.module.module')
        for name in configuration_models + (('ir.config_parameter',) if annual_vat else ()):
            if name not in self.env:
                configuration[name] = {'installed': False}
                continue
            model = self.env[name]
            domain = [('company_id', '=', company.id)] if 'company_id' in model._fields else []
            if name == 'ir.module.module':
                domain = [('state', '=', 'installed')]
            elif name == 'ir.config_parameter':
                # Integration configuration is an input; allocation counters
                # change as an output of preparation and must not dirty drafts.
                domain = [('key', 'in', ['l10n_lu_ecdf.allocator_mode', 'l10n_lu_ecdf.allocator_url',
                                        'l10n_lu_ecdf.allocator_token'])]
            configuration[name] = model.search_read(domain, ['write_date'], order='id')
        return digest({'working_draft_revision': 7,
            'moves': moves.read(['state', 'date', 'write_date'], load=False),
            'lines': lines.read(['write_date'], load=False), 'inputs': inputs,
            'company': company.read([f for f, definition in company._fields.items()
                if definition.store and definition.type not in {'binary', 'one2many', 'many2many'}], load=False),
            'configuration': configuration})

    def _annual_vat_authoritative(self, report):
        if report.preparation_state in AUTHORITATIVE:
            return True
        if not report.version_id:
            return False
        try:
            validation = json.loads(report.version_id.validation_report or '{}')
        except (ValueError, TypeError) as exc:
            raise UserError('native_annual_vat_authority_evidence_invalid') from exc
        if not isinstance(validation, dict):
            raise UserError('native_annual_vat_authority_evidence_invalid')
        return (validation.get('state') in AUTHORITATIVE or
                validation.get('authority_acceptance') is True or
                validation.get('externally_submitted') is True)

    def _settle_annual_vat(self, company, scope, checkpoints, prepare_filings=False):
        """Keep native partial computations; preparation owns all annual numbers."""
        name = REPORTS['annual_vat']
        model = self.env[name]
        key = digest({'model': name, 'year': scope['year']})
        native = model.search([('company_id', '=', company.id), ('year', '=', scope['year'])])
        try:
            editable = native.filtered(lambda r: not self._annual_vat_authoritative(r))
        except UserError as exc:
            return None, {'owner': 'review', 'reason': str(exc), 'model': name, 'scope': scope,
                          'record_ids': native.ids}
        problem = ('authoritative_report_requires_correction_scope' if len(native) != len(editable) else
                   'duplicate_editable_report_scope' if len(editable) > 1 else
                   'annual_vat_existing_manual_draft_requires_review' if editable and editable.source_mode != 'ledger' else None)
        if problem:
            return None, {'owner': 'review', 'reason': problem, 'model': name, 'scope': scope,
                          'record_ids': native.ids}
        report = editable or model.create({**scope, 'company_id': company.id,
                                           'name': 'Eisledger draft ' + key[:24]})
        tracker = checkpoints.search([('company_id', '=', company.id), ('key', '=', key)], limit=1)
        if not tracker:
            tracker = checkpoints.create({'company_id': company.id, 'key': key,
                                          'report_model': name, 'report_id': report.id})
        calendar_scope = {**scope, 'period_start': str(date(report.year, 1, 1)),
                          'period_end': str(date(report.year, 12, 31))}
        outcome = {'kind': 'annual_vat', 'model': name, 'record_id': report.id, 'scope': calendar_scope,
                   'financial_year': {'date_from': calendar_scope['period_start'], 'date_to': calendar_scope['period_end']},
                   'filing_ready': False, 'readiness': 'preparing', 'blockers': [], 'recomputed': False,
                   'checkpoint_id': tracker.id}
        fingerprint = digest({'inputs': self._fingerprint(report), 'prepare_filings': prepare_filings})
        saved = json.loads(tracker.result_json)
        observed_version = report.version_id.id if report.version_id else None
        observed_snapshot = hashlib.sha256(report.ledger_snapshot_json.encode()).hexdigest() if report.ledger_snapshot_json else None
        same_readback = (saved.get('state') == report.preparation_state and
                         saved.get('version_id') == observed_version and
                         saved.get('native_computation', {}).get('sha256') == observed_snapshot)
        if tracker.fingerprint == fingerprint and tracker.report_id == report.id and same_readback:
            if saved.get('blockers'):
                return {**saved, 'recomputed': False, 'reused_blocker': True}, None
            if report.version_id and saved.get('version_id') == report.version_id.id:
                return {**saved, 'recomputed': False}, None
            if not prepare_filings and saved.get('working_calculation_succeeded'):
                return {**saved, 'recomputed': False}, None
        try:
            outcome['recomputed'] = True
            # Routine refresh calculates drafts. Filing transport is an explicit,
            # separate operation and never a prerequisite for client reports.
            if prepare_filings:
                report.action_prepare()
            else:
                report.action_compute()
            outcome['working_calculation_succeeded'] = bool(report.ledger_snapshot_json)
            issues = json.loads(report.exceptions_json or '[]')
            outcome['blockers'] = [{'owner': 'capability' if str(issue.get('detail', '')).startswith('Annual TVA year must have a pinned') else 'review',
                                    'reason': issue.get('kind', 'native_annual_vat_exception'),
                                    'detail': issue, 'model': name, 'record_id': report.id} for issue in issues]
            version = report.version_id
            if version:
                # PDF failure must not roll back a computed XML/snapshot version.
                try:
                    with self.env.cr.savepoint():
                        report.action_generate_pdf()
                except (UserError, ValueError, KeyError, TypeError) as exc:
                    outcome['blockers'].append({'owner': 'capability', 'reason': 'native_annual_vat_pdf_generation_failed',
                        'detail': str(exc)[:1500], 'model': name, 'record_id': report.id})
                outcome.update(version_id=version.id,
                    artifacts=version.read(['xml_sha256', 'snapshot_sha256', 'pdf_sha256'])[0])
                if not all(outcome['artifacts'].get(f) for f in ('xml_sha256', 'snapshot_sha256', 'pdf_sha256')):
                    outcome['blockers'].append({'owner': 'capability', 'reason': 'native_annual_vat_artifacts_incomplete',
                                               'model': name, 'record_id': report.id})
            elif prepare_filings and not outcome['blockers']:
                outcome['blockers'].append({'owner': 'capability', 'reason': 'native_annual_vat_version_missing_after_prepare',
                                           'model': name, 'record_id': report.id})
            observed_fingerprint = digest({'inputs': self._fingerprint(report), 'prepare_filings': prepare_filings})
            if fingerprint != observed_fingerprint:
                # Preserve the native outcome, but do not label it a fixed point
                # or replay automatically when its inputs changed during work.
                outcome['blockers'].append({'owner': 'review', 'reason': 'settlement_inputs_changed_during_compute',
                                           'model': name, 'record_id': report.id})
                outcome['automatic_retry'] = False
                # Cache the observed blocked state until independently changed
                # inputs justify new work, rather than replay every settle.
                fingerprint = observed_fingerprint
        except (UserError, ValueError, KeyError, TypeError) as exc:
            outcome['calculation_failed'] = not outcome.get('working_calculation_succeeded', False)
            outcome['blockers'].append({'owner': 'configuration', 'reason': 'native_annual_vat_preparation_failed',
                'detail': str(exc)[:1500], 'model': name, 'record_id': report.id})
        # A native error after preparing a version still leaves immutable
        # evidence worth delivering. Never replace that observation with a
        # claimed successful package or discard its native source association.
        if report.version_id and not outcome.get('version_id'):
            outcome.update(version_id=report.version_id.id,
                artifacts=report.version_id.read(['xml_sha256', 'snapshot_sha256', 'pdf_sha256'])[0])
        outcome['state'] = report.preparation_state
        if report.ledger_snapshot_json:
            outcome['native_computation'] = {'field': 'ledger_snapshot_json',
                                             'sha256': hashlib.sha256(report.ledger_snapshot_json.encode()).hexdigest()}
        if (outcome.get('version_id') or outcome.get('working_calculation_succeeded')) and not outcome['blockers']:
            outcome['readiness'] = 'draft_generated_requires_review' if prepare_filings else 'draft_generated'
        tracker.write({'fingerprint': fingerprint, 'report_id': report.id, 'result_json': canonical(outcome)})
        return outcome, None

    def _retain_working_draft(self, outcome):
        """Render supported native outputs without claiming filing readiness.

        Annual statements use the same pinned PCN engine as filing preparation.
        Unclassified source balances and native controls remain visible.
        """
        if outcome.get('working_draft'):
            return
        report = self.env[outcome['model']].browse(outcome['record_id'])
        trackers = self.env['eisledger.accounting.draft'].search([
            ('company_id', '=', self.env.company.id), ('report_model', '=', outcome['model']),
            ('report_id', '=', report.id), ('id', '=', outcome['checkpoint_id'])], limit=2)
        if len(trackers) != 1:
            raise UserError('Native working draft requires one settlement checkpoint')
        tracker = trackers
        snapshot = {'company': report.company_id.name, 'kind': outcome['kind'],
            'scope': outcome['scope'], 'as_of': str(fields.Date.context_today(report)),
            'currency': report.company_id.currency_id.name,
            'coverage': 'posted_ledger_only', 'completeness': 'unassessed',
            'filing_ready': False, 'blockers': list(outcome.get('blockers', [])),
            'basis': 'No supported figures available', 'rows': []}
        if outcome['kind'] == 'vat':
            snapshot['posted_move_count'] = self.env['account.move'].search_count([
                ('company_id', '=', report.company_id.id), ('state', '=', 'posted'),
                ('date', '>=', outcome['scope']['period_start']),
                ('date', '<=', outcome['scope']['period_end'])])
        try:
            if outcome['kind'] == 'vat' and outcome.get('working_calculation_succeeded') and report.calculation_trace_json:
                snapshot.update(basis='Native periodic TVA calculation', rows=[
                    {'code': line.field_id, 'label': line.description,
                     'current': str(line.amount), 'previous': ''}
                    for line in report.ecdf_field_values.sorted('field_id')])
            elif outcome['kind'] == 'year_end':
                calculation = report.working_draft_values()
                snapshot.update(basis=calculation['basis'], rows=calculation['rows'])
                snapshot['native_calculation'] = calculation['native_calculation']
                existing = {row.get('reason') for row in snapshot['blockers']}
                snapshot['blockers'].extend({'owner': 'review', 'reason': issue['kind'], 'detail': issue}
                                            for issue in calculation['issues'] if issue['kind'] not in existing)
            elif outcome['kind'] == 'annual_vat' and report.ledger_snapshot_json:
                # Filing preparation can fail after native ledger computation.
                # Calculate evidenced adjustments/totals through the addon, not
                # through an allocator-dependent filing version or the worker.
                calculate = getattr(report, 'working_draft_values', None)
                if not callable(calculate):
                    raise UserError('Native annual draft calculation is unavailable; update the annual TVA addon')
                calculation = calculate()
                from odoo.addons.l10n_lu_ecdf_base.services.profiles import field_context
                labels = {}
                after = 0
                while True:
                    page = field_context(report.form_type, report.year, limit=100, after=after)
                    labels.update({row['field']: row['official_labels'][0]['text'] for row in page['fields'] if row['official_labels']})
                    if not page['has_more']: break
                    after = page['next_after']
                snapshot.update(basis='Native partial annual TVA calculation', rows=[
                    {'code': key, 'label': labels.get(key, key), 'current': str(value), 'previous': ''}
                    for key, value in sorted(calculation['fields'].items())])
                snapshot['native_calculation'] = {key: value for key, value in calculation.items() if key != 'fields'}
                outcome['working_calculation_succeeded'] = True
        except (UserError, ValueError, KeyError, TypeError) as exc:
            outcome['calculation_failed'] = True
            outcome['working_calculation_succeeded'] = False
            outcome.setdefault('blockers', []).append({'owner': 'capability', 'reason': 'native_working_calculation_failed',
                'model': outcome['model'], 'record_id': report.id})
            snapshot['blockers'].append({'owner': 'review', 'reason': str(exc)[:1500],
                                         'model': outcome['model'], 'record_id': report.id})
        raw = canonical(snapshot).encode()
        checksum = hashlib.sha256(raw).hexdigest()
        attachment = self.env['ir.attachment'].create({
            'name': 'working-draft-' + checksum + '.json', 'type': 'binary',
            'datas': base64.b64encode(raw).decode(), 'mimetype': 'application/json',
            'res_model': tracker._name, 'res_id': tracker.id})
        draft = {'snapshot_attachment_id': attachment.id, 'snapshot_sha256': checksum,
                 'tracker_id': tracker.id, 'basis': snapshot['basis'], 'row_count': len(snapshot['rows'])}
        outcome['working_draft'] = draft
        tracker.write({'result_json': canonical(outcome)})
        self._render_working_pdf(tracker, outcome)

    def _render_working_pdf(self, tracker, outcome):
        draft = outcome['working_draft']
        draft.pop('render_blocker', None)
        try:
            with self.env.cr.savepoint():
                pdf, _ = self.env['ir.actions.report']._render_qweb_pdf(
                    'l10n_lu_ecdf_base.action_report_working_draft', [tracker.id])
                if not pdf.startswith(b'%PDF-'):
                    raise UserError('Native working draft renderer did not return a PDF')
                pdf_checksum = hashlib.sha256(pdf).hexdigest()
                attachment = self.env['ir.attachment'].create({
                    'name': 'working-draft-' + pdf_checksum + '.pdf', 'type': 'binary',
                    'datas': base64.b64encode(pdf).decode(), 'mimetype': 'application/pdf',
                    'res_model': tracker._name, 'res_id': tracker.id})
                draft.update(pdf_attachment_id=attachment.id, pdf_sha256=pdf_checksum)
        except (UserError, ValueError, KeyError, TypeError) as exc:
            draft['render_blocker'] = {'owner': 'capability', 'reason': 'native_working_pdf_unavailable',
                                       'detail': str(exc)[:1500]}
        tracker.write({'result_json': canonical(outcome)})

    @api.model
    def retry_working_pdf(self, tracker_ids):
        """One caller-directed rendering retry; retained calculation is unchanged."""
        company = self._company()
        if (not isinstance(tracker_ids, list) or not 1 <= len(tracker_ids) <= 100
                or any(type(value) is not int or value <= 0 for value in tracker_ids)
                or len(set(tracker_ids)) != len(tracker_ids)):
            raise UserError('Select 1..100 distinct native working draft IDs')
        trackers = self.env['eisledger.accounting.draft'].search([
            ('id', 'in', tracker_ids), ('company_id', '=', company.id)])
        if set(trackers.ids) != set(tracker_ids):
            raise UserError('Working draft company/identity mismatch')
        results = []
        for tracker in trackers:
            outcome = json.loads(tracker.result_json)
            draft = outcome.get('working_draft', {})
            if draft.get('tracker_id') != tracker.id:
                raise UserError('Retained working draft identity mismatch')
            if draft.get('render_blocker') and not draft.get('pdf_attachment_id'):
                self._render_working_pdf(tracker, outcome)
            results.append(outcome)
        return results

    @api.model
    def settle(self, include_current=False, prepare_filings=False):
        if type(include_current) is not bool:
            raise UserError('include_current must be a boolean')
        if type(prepare_filings) is not bool:
            raise UserError('prepare_filings must be a boolean')
        company = self._lock()
        dates = sorted(set(self.env['account.move'].search([
            ('company_id', '=', company.id), ('state', '=', 'posted')]).mapped('date')))
        if include_current:
            # A current working period is not a statement that a return is due
            # or that an empty ledger establishes nil activity.
            today = fields.Date.context_today(self)
            dates = sorted(set([*dates, today]))
        checkpoints = self.env['eisledger.accounting.draft']
        results, blockers = [], []
        for kind, name in REPORTS.items():
            if name not in self.env:
                blockers.append({'owner': 'capability', 'reason': 'native_report_model_missing', 'model': name})
                continue
            if kind == 'annual_vat':
                model = self.env[name]
                required = set(ANNUAL_VAT_INPUTS) | {'preparation_state', 'version_id', 'exceptions_json', 'ledger_snapshot_json'}
                missing = sorted(required - set(model._fields))
                required_methods = ('action_prepare', 'action_generate_pdf') if prepare_filings else ('action_compute', 'working_draft_values')
                methods = [method for method in required_methods
                           if not callable(getattr(model, method, None))]
                if missing or methods:
                    blockers.append({'owner': 'capability', 'reason': 'native_annual_vat_schema_incomplete',
                                     'model': name, 'missing_fields': missing, 'missing_methods': methods})
                    continue
            try:
                scope_dates = (self._working_vat_dates(company, dates, today)
                    if kind == 'vat' and include_current and not prepare_filings else dates)
                scopes = self._scopes(company, scope_dates, kind)
            except UserError as exc:
                blockers.append({'owner': 'agent' if str(exc) == 'posted_activity_outside_financial_year' else ('configuration' if 'configured' in str(exc) else 'review'), 'reason': str(exc), 'model': name})
                continue
            # Explicit source-bound coverage survives later messages even when
            # no posted movement falls in a requested period. Untracked drafts
            # remain outside settlement; registration is not completeness proof.
            bound = checkpoints.search([('company_id', '=', company.id), ('report_model', '=', name)])
            if any(getattr(row, 'coverage_binding_json', None) not in (None, False, '', '{}') for row in bound):
                selected, coverage_blockers, excluded = self._bound_coverage_scopes(company, kind, checkpoints)
                blockers.extend(coverage_blockers)
                scopes = list({self._coverage_key(kind, scope): scope for scope in [*scopes, *selected]
                               if self._coverage_key(kind, scope) not in excluded and not any(
                                   self._coverage_scope_overlaps(kind, scope, blocker.get('scope'))
                                   for blocker in coverage_blockers)}.values())
            for scope in scopes:
                if kind == 'annual_vat':
                    outcome, blocker = self._settle_annual_vat(company, scope, checkpoints, prepare_filings=prepare_filings)
                    if outcome:
                        results.append(outcome)
                    if blocker:
                        blockers.append(blocker)
                    continue
                key = digest({'model': name, 'scope': scope})
                tracker = checkpoints.search([('company_id', '=', company.id), ('key', '=', key)], limit=1)
                model = self.env[name]
                native = model.search([('company_id', '=', company.id), ('period_start', '=', scope['period_start']),
                    ('period_end', '=', scope['period_end'])])
                editable = native.filtered(lambda r: r.state not in AUTHORITATIVE)
                if len(editable) > 1:
                    blockers.append({'owner': 'review', 'reason': 'duplicate_editable_report_scope', 'model': name, 'scope': scope})
                    continue
                if native and not editable:
                    blockers.append({'owner': 'review', 'reason': 'authoritative_report_requires_correction_scope', 'model': name, 'scope': scope})
                    continue
                report = editable or model.create({**scope, 'company_id': company.id, 'name': 'Eisledger draft ' + key[:24]})
                if not tracker:
                    tracker = checkpoints.create({'company_id': company.id, 'key': key, 'report_model': name, 'report_id': report.id})
                financial_year = ({'date_from':report.period_start,'date_to':report.period_end} if kind=='year_end'
                                  else company.compute_fiscalyear_dates(report.period_end))
                financial_year = {key:str(financial_year[key]) for key in ('date_from','date_to')}
                outcome = {'kind': kind, 'model': name, 'record_id': report.id, 'scope': scope,
                           'financial_year': financial_year,
                           'filing_ready': False, 'blockers': [], 'recomputed': False, 'checkpoint_id': tracker.id}
                fingerprint = None
                try:
                    fingerprint = digest({'inputs': self._fingerprint(report), 'prepare_filings': prepare_filings})
                    saved = json.loads(tracker.result_json)
                    if tracker.fingerprint == fingerprint and tracker.report_id == report.id and saved.get('blockers'):
                        results.append({**saved, 'financial_year': financial_year, 'recomputed': False, 'reused_blocker': True})
                        continue
                    reusable = tracker.fingerprint == fingerprint and tracker.report_id == report.id and (
                        report.filing_version_id if prepare_filings else saved.get('working_calculation_succeeded'))
                    if not reusable:
                        with self.env.cr.savepoint():
                            report.action_compute()
                        outcome['working_calculation_succeeded'] = True
                        if kind == 'year_end':
                            outcome['blockers'] = [{'owner': 'review', 'reason': issue['kind'], 'detail': issue,
                                'model': name, 'record_id': report.id} for issue in report.working_draft_values()['issues']]
                        if prepare_filings:
                            with self.env.cr.savepoint():
                                if kind == 'vat':
                                    report.action_generate_xml()
                                    report.action_validate_xml()
                                    report.action_generate_pdf()
                                else:
                                    report.action_generate_pdfs()
                                    report.filing_version_id.action_generate_pdf()
                        # Compute must leave source inputs/ledger unchanged.
                        if fingerprint != digest({'inputs': self._fingerprint(report), 'prepare_filings': prepare_filings}):
                            raise UserError('settlement_inputs_changed_during_compute')
                    if reusable and not prepare_filings:
                        results.append({**saved, 'recomputed': False})
                        continue
                    version = report.filing_version_id if prepare_filings else None
                    if prepare_filings and not version:
                        raise UserError('native_report_version_missing_after_compute')
                    outcome.update(state=report.state, readiness='draft_generated_requires_review' if prepare_filings else 'draft_generated',
                        recomputed=not reusable)
                    if version:
                        outcome.update(version_id=version.id, artifacts=version.read(['xml_sha256', 'snapshot_sha256', 'pdf_sha256'])[0])
                    tracker.write({'fingerprint': fingerprint, 'report_id': report.id, 'result_json': canonical(outcome)})
                except (UserError, ValueError, KeyError, TypeError) as exc:
                    outcome['calculation_failed'] = not outcome.get('working_calculation_succeeded', False)
                    outcome.update(state=report.state, readiness='preparing',
                        blockers=[{'owner': 'configuration',
                                   'reason': str(exc)[:1500],
                                   'detail': str(exc)[:1500], 'model': name, 'record_id': report.id}])
                    tracker.write({'fingerprint': fingerprint or False, 'result_json': canonical(outcome)})
                results.append(outcome)
        for outcome in results:
            if not outcome.get('version_id'):
                self._retain_working_draft(outcome)
        open_bank = self.env['account.bank.statement.line'].search_count([
            ('company_id', '=', company.id), ('is_reconciled', '=', False)])
        return {'reports': results, 'blockers': blockers, 'open_bank_movements': open_bank,
                'posted_activity_dates': len(dates), 'external_authority': False}
