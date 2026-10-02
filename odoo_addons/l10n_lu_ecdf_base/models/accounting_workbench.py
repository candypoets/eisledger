"""Compact orchestration in the tenant ledger, under ordinary operator permissions.

Sol chooses facts/treatment. Native methods own calculations. No credentials,
external authority, event scheduler, independent accounting engine or sudo.
"""
import calendar
import hashlib
from datetime import date
import json

from odoo import api, fields, models
from odoo.api import call_kw
from odoo.exceptions import UserError, ValidationError
from ..services.workbench import canonical, digest, resolve, validate_operations


AUTHORITATIVE = {'expert_reviewed', 'authority_platform_validated', 'externally_submitted'}
REPORTS = {'vat': 'lu.vat.declaration', 'year_end': 'lu.annual.accounts',
           'annual_vat': 'lu.annual.vat.declaration'}
REPORT_INPUTS = ('period_start', 'period_end', 'previous_period_start', 'previous_period_end',
    'filing_frequency', 'accounting_regime', 'source_mode', 'language', 'agent_matricule',
    'agent_rcs', 'agent_vat', 'small_entity_confirmed', 'average_staff',
    'average_staff_confirmed', 'pcn_account_mapping_json', 'xml_source_evidence_json',
    'earnings_evidence_json', 'closing_move_ids', 'current_snapshot_csv', 'previous_snapshot_csv')
ANNUAL_VAT_INPUTS = ('year', 'filing_regime', 'form_type', 'source_mode', 'annual_mapping_json',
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
    _sql_constraints = [('company_key', 'unique(company_id,key)', 'Draft scope already exists')]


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
                result.append({**json.loads(prior.receipt_json), 'reused': True})
                continue
            values = {}
            readbacks = []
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
                                if json.loads(canonical(actual)) != wanted:
                                    raise ValidationError('Native readback differs from source-bound expected field: ' + field)
                        readbacks.append({'model': check['model'], 'records': rows})
                    canonical([values, readbacks])  # Verify RPC transport is serializable before commit.
                receipt = {'key': op['key'], 'state': 'verified', 'request_sha256': identity,
                           'sources': op['sources'], 'results': values, 'readbacks': readbacks}
            except Exception as exc:
                receipt = {'key': op['key'], 'state': 'blocked', 'request_sha256': identity,
                           'sources': op['sources'], 'owner': 'review', 'reason': str(exc)[:1500],
                           'error_type': type(exc).__name__,
                           'outcome': 'rolled_back', 'automatic_retry': False}
            receipts.create({'company_id': company.id, 'key': op['key'], 'request_sha256': identity,
                'sources_json': canonical(op['sources']), 'request_json': canonical(op), 'state': receipt['state'], 'receipt_json': canonical(receipt)})
            result.append(receipt)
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
                       **({'receipt': json.loads(r.receipt_json)} if keys is not None else {})}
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

    @api.model
    def inspect(self, query=None):
        query = query or {}
        company = self._company()
        limit = query.get('limit', 20)
        if type(limit) is not int or not 1 <= limit <= 100:
            raise UserError('Use limit 1..100')
        if query.get('model'):
            model = self.env[query['model']]
            names = query.get('fields')
            if not isinstance(names, list) or not names:
                raise UserError('Exact selected fields required')
            domain = list(query.get('domain', [])) + [('id', '>', query.get('after', 0))]
            if 'company_id' in model._fields:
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
            'partners': partners[:limit], 'ranked_history_candidates': ranked,
            'history_truncated': len(history) == 1000, 'open_moves': moves[:limit],
            'open_bank_movements': bank[:limit], 'likely_matches': matches,
            'has_more': {'partners': len(partners) > limit, 'moves': len(moves) > limit, 'bank': len(bank) > limit},
            'settlement': self.status(limit=limit)}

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
        return digest({'moves': moves.read(['state', 'date', 'write_date'], load=False),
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

    def _settle_annual_vat(self, company, scope, checkpoints):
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
                   'filing_ready': False, 'readiness': 'preparing', 'blockers': [], 'recomputed': False}
        fingerprint = self._fingerprint(report)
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
        try:
            outcome['recomputed'] = True
            # action_prepare already invokes native action_compute for ledger
            # mode. Its false result retains supported fields and precise gaps.
            report.action_prepare()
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
            elif not outcome['blockers']:
                outcome['blockers'].append({'owner': 'capability', 'reason': 'native_annual_vat_version_missing_after_prepare',
                                           'model': name, 'record_id': report.id})
            observed_fingerprint = self._fingerprint(report)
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
        if outcome.get('version_id') and not outcome['blockers']:
            outcome['readiness'] = 'draft_generated_requires_review'
        tracker.write({'fingerprint': fingerprint, 'report_id': report.id, 'result_json': canonical(outcome)})
        return outcome, None

    @api.model
    def settle(self):
        company = self._lock()
        dates = sorted(set(self.env['account.move'].search([
            ('company_id', '=', company.id), ('state', '=', 'posted')]).mapped('date')))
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
                methods = [method for method in ('action_prepare', 'action_generate_pdf')
                           if not callable(getattr(model, method, None))]
                if missing or methods:
                    blockers.append({'owner': 'capability', 'reason': 'native_annual_vat_schema_incomplete',
                                     'model': name, 'missing_fields': missing, 'missing_methods': methods})
                    continue
            try:
                scopes = self._scopes(company, dates, kind)
            except UserError as exc:
                blockers.append({'owner': 'configuration' if 'configured' in str(exc) else 'review', 'reason': str(exc), 'model': name})
                continue
            for scope in scopes:
                if kind == 'annual_vat':
                    outcome, blocker = self._settle_annual_vat(company, scope, checkpoints)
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
                           'filing_ready': False, 'blockers': [], 'recomputed': False}
                fingerprint = None
                try:
                    fingerprint = self._fingerprint(report)
                    saved = json.loads(tracker.result_json)
                    if tracker.fingerprint == fingerprint and tracker.report_id == report.id and saved.get('blockers'):
                        results.append({**saved, 'financial_year': financial_year, 'recomputed': False, 'reused_blocker': True})
                        continue
                    reusable = tracker.fingerprint == fingerprint and tracker.report_id == report.id and report.filing_version_id
                    if not reusable:
                        with self.env.cr.savepoint():
                            if kind == 'vat':
                                report.action_compute()
                                report.action_generate_xml()
                                report.action_validate_xml()
                                report.action_generate_pdf()
                            else:
                                report.action_compute()
                                report.action_generate_pdfs()
                                report.filing_version_id.action_generate_pdf()
                        # Compute must leave source inputs/ledger unchanged.
                        if fingerprint != self._fingerprint(report):
                            raise UserError('settlement_inputs_changed_during_compute')
                    version = report.filing_version_id
                    if not version:
                        raise UserError('native_report_version_missing_after_compute')
                    outcome.update(state=report.state, readiness='draft_generated_requires_review',
                        version_id=version.id, recomputed=not reusable,
                        artifacts=version.read(['xml_sha256', 'snapshot_sha256', 'pdf_sha256'])[0])
                    tracker.write({'fingerprint': fingerprint, 'report_id': report.id, 'result_json': canonical(outcome)})
                except (UserError, ValueError, KeyError, TypeError) as exc:
                    outcome.update(state=report.state, readiness='preparing',
                        blockers=[{'owner': 'capability' if kind == 'year_end' and report.period_end > fields.Date.context_today(report) else 'configuration',
                                   'reason': 'native_future_year_xml_unsupported' if kind == 'year_end' and report.period_end > fields.Date.context_today(report) else str(exc)[:1500],
                                   'detail': str(exc)[:1500], 'model': name, 'record_id': report.id}])
                    tracker.write({'fingerprint': fingerprint or False, 'result_json': canonical(outcome)})
                results.append(outcome)
        open_bank = self.env['account.bank.statement.line'].search_count([
            ('company_id', '=', company.id), ('is_reconciled', '=', False)])
        return {'reports': results, 'blockers': blockers, 'open_bank_movements': open_bank,
                'posted_activity_dates': len(dates), 'external_authority': False}
