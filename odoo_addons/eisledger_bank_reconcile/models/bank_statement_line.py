import math

from odoo import api, fields, models
from odoo.exceptions import UserError


class SettlementBreakdownMismatch(Exception):
    pass


class TransferNotSettled(Exception):
    pass


class BankStatementLine(models.Model):
    _inherit = 'account.bank.statement.line'

    eisledger_import_key = fields.Char(index=True, copy=False, readonly=True)
    eisledger_import_journal_id = fields.Many2one(
        'account.journal', related='journal_id', store=True, index=True, readonly=True,
        string='Import journal')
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

    def _eisledger_apply_match(self, result, settlement_fee=None, settlement_allocation=None):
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
        allocation = None
        if settlement_allocation:
            allocation = self._eisledger_allocate_mixed(settlement_allocation)
        if settlement_fee and not self.reconcile_data_info.get('can_reconcile'):
            self._eisledger_allocate_confirmed_fee(settlement_fee)
        if not self.reconcile_data_info.get('can_reconcile'):
            suspense = [line for line in self.reconcile_data_info.get('data', [])
                        if line.get('kind') == 'suspense']
            difference = ({'amount': self.company_id.currency_id.round(suspense[0]['amount']),
                           'currency_id': self.company_id.currency_id.id,
                           'currency': self.company_id.currency_id.name}
                          if len(suspense) == 1 else None)
            return {'status': 'unresolved', 'reason': 'native_plan_incomplete',
                    'difference': difference}
        self.reconcile_bank_line()
        self.invalidate_recordset()
        if settlement_fee or settlement_allocation:
            items = result.get('amls')
            items.invalidate_recordset()
            if not self.is_reconciled or any(not item.reconciled for item in items):
                raise UserError('Confirmed full settlement did not reconcile; transaction rolled back.')
        return {'status': 'reconciled_native' if self.is_reconciled else 'unresolved',
                'is_reconciled': self.is_reconciled,
                **({'settlement_fee': settlement_fee} if settlement_fee else {}),
                **({'settlement_allocation': allocation} if allocation else {})}

    def _eisledger_allocate_confirmed_fee(self, proof):
        """Classify OCA's calculated residual; do not derive a balancing amount."""
        currency = self.company_id.currency_id
        suspense = [line for line in self.reconcile_data_info.get('data', [])
                    if line.get('kind') == 'suspense']
        evidence = proof.get('evidence') or []
        if (proof.get('full_settlement') is not True
                or proof.get('entire_difference_is_fee') is not True
                or not evidence or any(not e.get('eventId') or not e.get('quote') for e in evidence)
                or len(suspense) != 1 or suspense[0]['amount'] <= 0
                or proof.get('currency_id') != currency.id
                or not isinstance(proof.get('amount'), (int, float))
                or currency.compare_amounts(suspense[0]['amount'], proof['amount']) != 0):
            raise UserError('Fee clarification does not cover the current native difference.')
        account = self.env['account.account'].browse(proof.get('account_id')).exists()
        if (len(account) != 1 or account.company_id != self.company_id
                or account.deprecated or account.account_type != 'expense'):
            raise UserError('Fee account must be an active expense account in this company.')
        # Use the same native manual-line path as the reconciliation UI. OCA
        # retains currency amounts and recomputes the plan; no rate or fee is inferred.
        self.manual_reference = suspense[0]['reference']
        self._process_manual_reconcile_from_line(suspense[0])
        self.manual_account_id = account
        self.manual_name = 'Bank transfer fee — client-confirmed settlement'
        self._onchange_manual_reconcile_vals()

    def _eisledger_allocate_mixed(self, proof):
        """Validate source components against OCA's plan, using native currencies.

        Called inside a savepoint: inconsistent evidence rolls back even transient
        reconciliation UI state. Never infer that an unexplained balance is FX.
        """
        currency = self.company_id.currency_id
        evidence = proof.get('evidence') or []
        if proof.get('full_settlement') is not True or not evidence:
            raise UserError('Full settlement and source evidence are required.')
        evidence_by_id = {e.get('eventId'): e.get('quote', '') for e in evidence}
        components = []
        for kind in ('fee', 'fx'):
            fact = proof.get(kind) or {}
            quote = fact.get('quote')
            amount = fact.get('amount')
            if (not quote or quote not in evidence_by_id.get(fact.get('hint_id'), '')
                    or not fact.get('amount_literal') or fact['amount_literal'] not in quote
                    or not fact.get('currency') or fact['currency'] not in quote
                    or isinstance(amount, bool) or not isinstance(amount, (int, float))
                    or not math.isfinite(amount) or amount <= 0):
                raise UserError('Allocation requires source-bound positive amount facts.')
            source_currency = self.env['res.currency'].with_context(active_test=False).search([
                ('name', '=', fact['currency'])], limit=1)
            if not source_currency or not source_currency.active:
                raise UserError('Allocation currency is unavailable.')
            if source_currency != currency:
                coverage = self.env['eisledger.currency.rates'].inspect_coverage(self.company_id.id, [{
                    'currency': source_currency.name, 'date_from': self.date.isoformat()}])
                if coverage['status'] != 'covered':
                    raise UserError('Allocation currency rate coverage is missing.')
            account = self.env['account.account'].browse(fact.get('account_id')).exists()
            direction = fact.get('direction') if kind == 'fx' else 'loss'
            if direction not in ('loss', 'gain'):
                raise UserError('FX direction must be explicit.')
            expected_type = 'income' if direction == 'gain' else 'expense'
            if (len(account) != 1 or account.company_id != self.company_id
                    or account.deprecated or account.account_type != expected_type):
                raise UserError('Allocation account is incompatible with the company or treatment.')
            native_amount = source_currency._convert(amount, currency, self.company_id, self.date)
            if direction == 'gain':
                native_amount = -native_amount
            components.append((kind, account, native_amount))
        if components[0][1] == components[1][1]:
            raise UserError('Fees and FX require distinct accounts.')
        recorded = []
        for kind, account, amount in components:
            suspense = [line for line in self.reconcile_data_info.get('data', [])
                        if line.get('kind') == 'suspense']
            if len(suspense) != 1:
                raise SettlementBreakdownMismatch('No unique remaining native difference.')
            # After the fee is inserted, OCA computes the remainder. The explicit
            # FX source component must equal it at the currency's precision.
            if kind == 'fx' and currency.compare_amounts(suspense[0]['amount'], amount):
                raise SettlementBreakdownMismatch('Explicit FX component disagrees with the native remainder.')
            self.manual_reference = suspense[0]['reference']
            self._process_manual_reconcile_from_line(suspense[0])
            self.manual_account_id = account
            self.manual_name = ('Bank transfer fee' if kind == 'fee' else 'Foreign exchange difference') + ' — client-confirmed settlement'
            self.manual_amount = amount
            # Odoo supplies the foreign representation. Avoid a second rounded
            # conversion overwriting the already verified company-currency input.
            self.manual_amount_in_currency = currency._convert(
                amount, self.manual_in_currency_id or currency, self.company_id, self.date)
            self.previous_manual_amount_in_currency = self.manual_amount_in_currency
            self._onchange_manual_reconcile_vals()
            recorded.append({'kind': kind, 'account_id': account.id,
                             'amount': amount, 'currency_id': currency.id})
        if (not self.reconcile_data_info.get('can_reconcile')
                or any(line.get('kind') == 'suspense' for line in self.reconcile_data_info.get('data', []))):
            raise SettlementBreakdownMismatch('The allocation leaves an unexplained native balance.')
        return {'components': recorded, 'evidence': evidence, 'source': proof}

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

    def _eisledger_item_account_eligible(self, item, account_ids):
        account = item.account_id
        if account_ids is None:
            return account.account_type in ('asset_receivable', 'liability_payable')
        return (account.id in account_ids and account.reconcile
                and account.account_type in ('liability_payable', 'liability_current'))

    def _eisledger_book_whole_line(self, account, label):
        """Reassign the entire suspense line to `account` through OCA's manual-line
        path and reconcile. No amount is set: OCA keeps the line's own amounts.

        Returns None when booked, or the result dict explaining why it was not.
        """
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
        self.reconcile_data_info = self._recompute_suspense_line(data, auxiliary_id, self.manual_reference)
        planned = [line for line in self.reconcile_data_info.get('data', [])
                   if line.get('kind') == 'suspense']
        if len(planned) != 1:
            return {'status': 'needs_review', 'reason': 'existing_non_suspense_allocation'}
        self.manual_reference = planned[0]['reference']
        self._process_manual_reconcile_from_line(planned[0])
        self.manual_account_id = account
        self.manual_name = label or self.payment_ref
        self._onchange_manual_reconcile_vals()
        if not self.reconcile_data_info.get('can_reconcile'):
            raise UserError('Native plan for the whole-line counterpart is incomplete; transaction rolled back.')
        self.reconcile_bank_line()
        self.invalidate_recordset()
        return None

    def eisledger_book_counterpart(self, account_id, label=None):
        """Book a fee or interest line entirely to one expense/income account."""
        self.ensure_one()
        self._eisledger_lock()
        if self.is_reconciled:
            return {'status': 'already_reconciled', 'is_reconciled': True}
        account = self.env['account.account'].browse(
            account_id if isinstance(account_id, int) and not isinstance(account_id, bool) else []).exists()
        expected = 'expense' if self.amount < 0 else 'income' if self.amount > 0 else None
        if (len(account) != 1 or account.company_id != self.company_id or account.deprecated
                or not expected or not (account.account_type or '').startswith(expected)):
            return {'status': 'unresolved', 'reason': 'counterpart_account_incompatible'}
        refusal = self._eisledger_book_whole_line(account, label)
        if refusal:
            return refusal
        if not self.is_reconciled:
            raise UserError('Counterpart booking did not reconcile; transaction rolled back.')
        return {'status': 'booked_counterpart', 'is_reconciled': True,
                'account_id': account.id, 'move_id': self.move_id.id}

    def eisledger_reconcile_transfer(self, other_line_id):
        """Reconcile a transfer between two own bank accounts through the
        company's transfer account; Odoo's reconciliation decides whether the
        two movements settle each other."""
        self.ensure_one()
        other = self.browse(
            other_line_id if isinstance(other_line_id, int) and not isinstance(other_line_id, bool) else []).exists()
        if len(other) != 1 or other == self:
            return {'status': 'unresolved', 'reason': 'transfer_lines_incompatible'}
        (self | other)._eisledger_lock()
        if self.is_reconciled or other.is_reconciled:
            return {'status': 'unresolved', 'reason': 'transfer_line_no_longer_open'}
        if (self.company_id != other.company_id or self.journal_id == other.journal_id
                or (self.amount < 0) == (other.amount < 0)
                or (self.foreign_currency_id or self.currency_id)
                != (other.foreign_currency_id or other.currency_id)):
            return {'status': 'unresolved', 'reason': 'transfer_lines_incompatible'}
        account = self.company_id.transfer_account_id
        if not account or account.deprecated or not account.reconcile:
            return {'status': 'unresolved', 'reason': 'transfer_account_missing'}
        refusal = None
        try:
            with self.env.cr.savepoint():
                for line in (self, other):
                    refusal = line._eisledger_book_whole_line(account, None)
                    if refusal:
                        raise TransferNotSettled()
                items = (self.move_id | other.move_id).line_ids.filtered(
                    lambda item: item.account_id == account)
                if len(items) != 2:
                    raise TransferNotSettled()
                items.reconcile()
                items.invalidate_recordset()
                (self | other).invalidate_recordset()
                if (not self.is_reconciled or not other.is_reconciled
                        or any(not item.reconciled for item in items)):
                    raise TransferNotSettled()
        except TransferNotSettled:
            (self | other).invalidate_recordset()
            return refusal or {'status': 'unresolved', 'reason': 'transfer_amounts_differ'}
        return {'status': 'reconciled_transfer', 'is_reconciled': True, 'other_line_id': other.id}

    def eisledger_reconcile_selected(self, item_id, allow_cross_currency=False, settlement_fee=None,
                                     settlement_allocation=None, account_ids=None):
        """Apply evidence-selected items together; Odoo computes all amounts."""
        self.ensure_one()
        self._eisledger_lock()
        if self.is_reconciled:
            return {'status': 'already_reconciled', 'is_reconciled': True}
        ids = item_id if isinstance(item_id, list) else [item_id]
        if not ids or len(ids) != len(set(ids)) or len(ids) > 50:
            return {'status': 'unresolved', 'reason': 'invalid_selected_items'}
        if account_ids is not None:
            # A liability settled by the bank line (tax, social security, wages):
            # the caller names the accounts it established; exactly one open item.
            if len(ids) != 1:
                return {'status': 'unresolved', 'reason': 'invalid_selected_items'}
            if settlement_fee or settlement_allocation:
                return {'status': 'unresolved', 'reason': 'fee_settlement_scope_unsupported'}
        items = self.env['account.move.line'].browse(ids).exists()
        self._eisledger_lock_items(items)
        currency = self.foreign_currency_id or self.currency_id
        if (len(items) != len(ids) or any(
                item.company_id != self.company_id
                or item.parent_state != 'posted' or item.reconciled
                or not self._eisledger_item_account_eligible(item, account_ids)
                or (item.currency_id != currency and not allow_cross_currency)
                or (item.amount_residual < 0) != (self.amount < 0)
                for item in items)):
            return {'status': 'unresolved', 'reason': 'selected_item_no_longer_eligible',
                    'item_ids': ids}
        if any(item.currency_id != currency for item in items):
            # The caller establishes the payment relationship. Odoo/OCA owns
            # conversions and exchange differences; never accept a fallback rate.
            requested = [{'currency': currency.name, 'date_from': self.date.isoformat()}]
            requested.extend({'currency': item.currency_id.name,
                              'date_from': day.isoformat()}
                             for item in items for day in (item.date, self.date))
            requested = [row for row in requested
                         if row['currency'] != self.company_id.currency_id.name]
            for offset in range(0, len(requested), 32):
                proof = self.env['eisledger.currency.rates'].inspect_coverage(
                    self.company_id.id, requested[offset:offset + 32])
                if proof['status'] != 'covered':
                    return {'status': 'unresolved', 'reason': 'cross_currency_rate_coverage_missing'}
        if len(items) > 1:
            from .reconcile_model import reference_spans
            references = items.mapped('move_id.ref')
            if (len(set(references)) != len(items)
                    or len(reference_spans(self.payment_ref or '', references)) != len(items)):
                return {'status': 'unresolved', 'reason': 'batch_reference_conflict'}
        if (settlement_fee or settlement_allocation) and (len(items) != 1 or self.amount >= 0
                               or items.move_id.move_type != 'in_invoice'):
            return {'status': 'unresolved', 'reason': 'fee_settlement_scope_unsupported'}
        if settlement_fee and settlement_allocation:
            raise UserError('Only one settlement treatment may be supplied.')
        if settlement_allocation:
            try:
                with self.env.cr.savepoint():
                    result = self._eisledger_apply_match({'amls': items}, settlement_allocation=settlement_allocation)
            except SettlementBreakdownMismatch as error:
                return {'status': 'unresolved', 'reason': 'settlement_breakdown_inconsistent',
                        'detail': str(error), 'item_ids': items.ids}
        else:
            result = (self._eisledger_apply_match({'amls': items}, settlement_fee=settlement_fee)
                      if settlement_fee else self._eisledger_apply_match({'amls': items}))
        result['item_ids'] = items.ids
        result['partial'] = any(not item.reconciled for item in items)
        return result
