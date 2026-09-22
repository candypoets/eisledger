from odoo import api, fields, models
from odoo.exceptions import UserError


class BankStatementLine(models.Model):
    _inherit = 'account.bank.statement.line'

    eisledger_import_key = fields.Char(index=True, copy=False, readonly=True)
    eisledger_import_journal_id = fields.Many2one(
        'account.journal', related='journal_id', store=True, index=True, readonly=True)
    _sql_constraints = [('eisledger_bank_import_unique',
                         'unique(eisledger_import_journal_id, eisledger_import_key)',
                         'This source movement has already been imported.')]

    @api.constrains('statement_id')
    def _check_empty_source_statement(self):
        if any(line.statement_id.eisledger_empty_source_hash for line in self):
            raise UserError('A statement explicitly reporting no movements cannot receive a movement line.')


    @api.model_create_multi
    def create(self, vals_list):
        for values in vals_list:
            if not values.get('eisledger_import_key'):
                continue
            journal = self.env['account.journal'].browse(values.get('journal_id')).exists()
            currency = journal.currency_id or journal.company_id.currency_id
            if currency != journal.company_id.currency_id:
                if not values.get('date'):
                    raise UserError('foreign_bank_booking_date_required')
                proof = self.env['eisledger.currency.rates'].inspect_coverage(journal.company_id.id, [{
                    'currency': currency.name, 'date_from': values['date']}])
                if proof['status'] != 'covered':
                    raise UserError('foreign_bank_currency_coverage_missing')
        # Replace upstream's unconditional application of suggested matches.
        lines = super(BankStatementLine, self.with_context(
            eisledger_defer_oca_import_rules=True,
        )).create(vals_list)
        if not self.env.context.get('eisledger_defer_rules'):
            lines.eisledger_apply_reconcile_rules()
        return lines

    def _eisledger_lock(self):
        self.check_access_rights('write')
        self.check_access_rule('write')
        self.env.cr.execute(
            'SELECT id FROM account_bank_statement_line WHERE id IN %s ORDER BY id FOR UPDATE',
            [tuple(self.ids)],
        )
        self.invalidate_recordset()

    def _eisledger_lock_items(self, items):
        # Distinct bank rows may compete for the same receivable/payable. Lock in
        # ID order. Under Odoo's repeatable-read transactions a stale contender
        # gets a serialization failure; the RPC service retries the transaction.
        if items:
            items.check_access_rights('read')
            items.check_access_rule('read')
            items.flush_recordset()
            self.env.cr.execute(
                'SELECT id FROM account_move_line WHERE id IN %s ORDER BY id FOR UPDATE',
                [tuple(items.ids)],
            )
            items.invalidate_recordset()

    def _eisledger_apply_match(self, result):
        """Use OCA's native preparation/calculation and accounting executor."""
        self.ensure_one()
        liquidity, suspense, other = self._seek_for_lines()
        if other or len(suspense) != 1:
            return {'status': 'needs_review', 'reason': 'existing_non_suspense_allocation'}
        data = []
        auxiliary_id = 1
        for line in liquidity:
            auxiliary_id, lines = self._get_reconcile_line(
                line, 'liquidity', move=True, reconcile_auxiliary_id=auxiliary_id,
            )
            data.extend(lines)
        if result.get('status') == 'write_off':
            data, auxiliary_id = self._reconcile_data_by_model(data, result['model'], auxiliary_id)
        self.reconcile_data_info = self._recompute_suspense_line(data, auxiliary_id, self.manual_reference)
        for line in result.get('amls', self.env['account.move.line']):
            self._add_account_move_line(line, keep_current=True)
        if not self.reconcile_data_info.get('can_reconcile'):
            return {'status': 'unresolved', 'reason': 'native_plan_incomplete'}
        self.reconcile_bank_line()
        self.invalidate_recordset()
        return {'status': 'reconciled_native' if self.is_reconciled else 'unresolved',
                'is_reconciled': self.is_reconciled}

    def eisledger_apply_reconcile_rules(self):
        if not self:
            return []
        self._eisledger_lock()
        results = []
        for line in self:
            if line.is_reconciled:
                results.append({'id': line.id, 'status': 'already_reconciled', 'is_reconciled': True})
                continue
            rules = self.env['account.reconcile.model'].search([
                ('company_id', '=', line.company_id.id),
                ('rule_type', 'in', ['invoice_matching', 'writeoff_suggestion']),
                ('auto_reconcile', '=', True),
            ])
            match = rules.with_context(eisledger_exact_reference_matching=True)._apply_rules(line, line._retrieve_partner())
            audit = {'id': line.id, 'rule_ids': rules.ids,
                     'model_id': match['model'].id if match.get('model') else False,
                     'candidate_ids': match.get('amls', self.env['account.move.line']).ids,
                     'reference_candidate_ids': match.get('eisledger_reference_candidate_ids', []),
                     'reference_spans': match.get('eisledger_reference_spans', {})}
            if not match.get('auto_reconcile'):
                results.append(dict(audit, status='unresolved', reason=match.get('eisledger_reason', 'no_automatic_rule_match')))
                continue
            items = match.get('amls', self.env['account.move.line'])
            line._eisledger_lock_items(items)
            if any(item.reconciled or item.company_id != line.company_id for item in items):
                results.append(dict(audit, status='unresolved', reason='candidate_state_changed'))
                continue
            results.append(dict(audit, **line._eisledger_apply_match(match)))
        return results

    def eisledger_reconcile_selected(self, item_id):
        """Apply evidence-selected items together; Odoo computes all amounts."""
        self.ensure_one()
        self._eisledger_lock()
        if self.is_reconciled:
            return {'status': 'already_reconciled', 'is_reconciled': True}
        ids = item_id if isinstance(item_id, list) else [item_id]
        if not ids or len(ids) != len(set(ids)) or len(ids) > 50:
            return {'status': 'unresolved', 'reason': 'invalid_selected_items'}
        items = self.env['account.move.line'].browse(ids).exists()
        self._eisledger_lock_items(items)
        currency = self.foreign_currency_id or self.currency_id
        if (len(items) != len(ids) or any(
                item.company_id != self.company_id
                or item.parent_state != 'posted' or item.reconciled
                or item.account_id.account_type not in ('asset_receivable', 'liability_payable')
                or item.currency_id != currency
                or (item.amount_residual < 0) != (self.amount < 0)
                for item in items)):
            return {'status': 'unresolved', 'reason': 'selected_item_no_longer_eligible',
                    'item_ids': ids}
        if len(items) > 1:
            from .reconcile_model import reference_spans
            references = items.mapped('move_id.ref')
            if (len(set(references)) != len(items)
                    or len(reference_spans(self.payment_ref or '', references)) != len(items)):
                return {'status': 'unresolved', 'reason': 'batch_reference_conflict'}
        result = self._eisledger_apply_match({'amls': items})
        result['item_ids'] = items.ids
        result['partial'] = any(not item.reconciled for item in items)
        return result
