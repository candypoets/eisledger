"""Historical acquisition is one Odoo transaction, with source and receipt.

The OCA provider owns rate processing/writes. No rate is calculated by the JS
runner. A lost RPC response is recovered by the immutable acquisition key.
"""
import base64
from datetime import date
import json
from urllib.request import urlopen

from odoo import api, fields, models
from odoo.exceptions import UserError, AccessError
from ..evidence import ECB_URL, MAX_BYTES, parse_download, requirements


class Snapshot(models.Model):
    _name = 'eisledger.currency.snapshot'
    _description = 'Frozen ECB download'
    sha256 = fields.Char(required=True, index=True)
    raw = fields.Binary(required=True, attachment=True)
    source_url = fields.Char(required=True)
    fetched_at = fields.Datetime(required=True)
    _sql_constraints = [('fx_snapshot_hash', 'unique(sha256)', 'Download already retained.')]

    def write(self, values):
        raise UserError('Currency snapshots are immutable.')

    def unlink(self):
        raise UserError('Currency snapshots are durable evidence.')


class Acquisition(models.Model):
    _name = 'eisledger.currency.acquisition'
    _description = 'Verified historical currency acquisition'
    company_id = fields.Many2one('res.company', required=True, index=True)
    request_key = fields.Char(required=True, index=True)
    requirements_json = fields.Text(required=True)
    snapshot_id = fields.Many2one('eisledger.currency.snapshot', required=True)
    proof = fields.Json(required=True)
    _sql_constraints = [('fx_request_unique', 'unique(company_id, request_key)', 'Acquisition already recorded.')]

    def write(self, values):
        raise UserError('Currency acquisition receipts are immutable.')

    def unlink(self):
        raise UserError('Currency acquisition receipts are durable evidence.')


class CurrencyRate(models.Model):
    _inherit = 'res.currency.rate'
    eisledger_fx_snapshot_id = fields.Many2one('eisledger.currency.snapshot', copy=False, readonly=True)


class Provider(models.Model):
    _inherit = 'res.currency.rate.provider'

    def _obtain_rates(self, base_currency, currencies, date_from, date_to):
        snapshot_id = self.env.context.get('eisledger_fx_snapshot_id')
        if not snapshot_id:
            return super()._obtain_rates(base_currency, currencies, date_from, date_to)
        self.ensure_one()
        if self.service != 'ECB' or base_currency != 'EUR':
            raise UserError('frozen_currency_provider_requires_ecb_eur')
        snapshot = self.env['eisledger.currency.snapshot'].browse(snapshot_id).exists()
        _, data = parse_download(base64.b64decode(snapshot.raw), snapshot.sha256)
        # Raw source values enter the installed OCA _update/_process_rate path.
        return {day: {code: value for code, value in rates.items() if code in currencies}
                for day, rates in data.items() if date_from <= date.fromisoformat(day) <= date_to}


class CurrencyEvidence(models.AbstractModel):
    _name = 'eisledger.currency.rates'
    _description = 'Historical exchange-rate evidence service'

    def _company(self, company_id):
        company = self.env['res.company'].browse(company_id).exists()
        if len(company) != 1 or company not in self.env.companies:
            raise AccessError('Currency evidence company is outside the tenant scope.')
        company.check_access_rights('read')
        company.check_access_rule('read')
        return company

    def _normalized(self, company, requested):
        if company.currency_id.name != 'EUR':
            raise UserError('currency_provider_non_eur_base_not_supported')
        try:
            return [r for r in requirements(requested) if r[0] != 'EUR']
        except (ValueError, KeyError, TypeError) as exc:
            raise UserError(str(exc)) from exc

    def _inspect(self, company, normalized):
        missing, evidence = [], []
        snapshots = {}
        for code, requested_day, effective_day in normalized:
            currency = self.env['res.currency'].with_context(active_test=False).search([('name', '=', code)], limit=1)
            if not currency:
                missing.append({'currency': code, 'date': requested_day, 'reason': 'unknown_currency'})
                continue
            # Match Odoo's effective rate lookup; global rates must not silently
            # override the attested company-specific publication.
            rate = self.env['res.currency.rate'].search([
                ('currency_id', '=', currency.id), ('company_id', 'in', [False, company.id]),
                ('name', '<=', requested_day),
            ], order='company_id desc, name desc', limit=1)
            snapshot = rate.eisledger_fx_snapshot_id
            reason = 'missing_source_backed_rate'
            if rate and fields.Date.to_string(rate.name) == effective_day and rate.company_id == company and snapshot:
                if snapshot.id not in snapshots:
                    snapshots[snapshot.id] = parse_download(base64.b64decode(snapshot.raw), snapshot.sha256)[1]
                literal = snapshots[snapshot.id].get(effective_day, {}).get(code)
                provider = rate.provider_id
                if literal and provider.service == 'ECB' and provider.company_id == company:
                    expected = provider._process_rate(currency, literal)
                    actual = currency.with_company(company)._get_rates(company, fields.Date.to_date(requested_day))[currency.id]
                    if rate.rate == expected and actual == expected and currency.active:
                        evidence.append({'currency': code, 'date': requested_day, 'publication_date': effective_day,
                                         'rate_id': rate.id, 'snapshot_id': snapshot.id, 'sha256': snapshot.sha256})
                        continue
                    reason = 'native_rate_drift_or_inactive_currency'
            missing.append({'currency': code, 'date': requested_day, 'publication_date': effective_day, 'reason': reason})
        return {'status': 'covered' if not missing else 'missing', 'company_id': company.id,
                'evidence': evidence, 'missing': missing}

    @api.model
    def inspect_coverage(self, company_id, requested):
        company = self._company(company_id)
        return self._inspect(company, self._normalized(company, requested))

    @api.model
    def acquisition_status(self, company_id, requested, request_key):
        company = self._company(company_id)
        normalized = self._normalized(company, requested)
        receipt = self.env['eisledger.currency.acquisition'].search([
            ('company_id', '=', company.id), ('request_key', '=', request_key)], limit=1)
        if not receipt:
            return {'status': 'not_found'}
        if receipt.requirements_json != json.dumps(normalized):
            raise UserError('currency_acquisition_key_conflict')
        current = self._inspect(company, normalized)
        if current['status'] != 'covered':
            return dict(current, reason='currency_acquisition_readback_drift', acquisition_id=receipt.id)
        return dict(current, acquisition_id=receipt.id, snapshot_id=receipt.snapshot_id.id,
                    sha256=receipt.snapshot_id.sha256)

    @api.model
    def acquire(self, company_id, requested, request_key, frozen=None):
        company = self._company(company_id)
        normalized = self._normalized(company, requested)
        if not isinstance(request_key, str) or not 1 <= len(request_key) <= 200:
            raise UserError('currency_acquisition_key_invalid')
        # Check access before fetching; do not hold a company lock across network I/O.
        company.check_access_rights('write')
        company.check_access_rule('write')
        receipt = self.acquisition_status(company.id, requested, request_key)
        if receipt['status'] != 'not_found':
            return receipt
        if not normalized:
            return {'status': 'covered', 'company_id': company.id, 'evidence': [], 'missing': []}
        parsed = None
        if frozen:
            if frozen.get('source_url') != ECB_URL or not frozen.get('sha256'):
                raise UserError('currency_frozen_source_invalid')
            raw = base64.b64decode(frozen['data'], validate=True)
            fetched_at = fields.Datetime.to_datetime(frozen['fetched_at'])
            if fetched_at > fields.Datetime.now():
                raise UserError('currency_frozen_acquisition_time_invalid')
        else:
            # Reuse verified authority history retained in this tenant database.
            # A source snapshot is evidence; native rate coverage is still checked
            # and installed below for this particular company and request.
            retained = self.env['eisledger.currency.snapshot'].search([
                ('source_url', '=', ECB_URL)], order='fetched_at desc, id desc', limit=1)
            if retained:
                try:
                    raw = base64.b64decode(retained.raw, validate=True)
                    parsed = parse_download(raw, retained.sha256)
                except Exception as exc:
                    raise UserError('currency_retained_source_invalid: ' + str(exc)) from exc
                if all(code in parsed[1].get(pub, {}) for code, day, pub in normalized):
                    fetched_at = retained.fetched_at
                else:
                    parsed = None
            if parsed is None:
                # Fixed authority endpoint; one bounded transport retry, with no
                # company lock held while waiting for the external source.
                for attempt in range(2):
                    try:
                        with urlopen(ECB_URL, timeout=20) as response:
                            if response.geturl() != ECB_URL:
                                raise ValueError('unexpected_currency_download_redirect')
                            raw = response.read(MAX_BYTES + 1)
                        fetched_at = fields.Datetime.now()
                        break
                    except (OSError, ValueError) as exc:
                        if attempt == 1:
                            return {'status': 'retryable', 'reason': 'currency_download_unavailable', 'error_type': type(exc).__name__}
        try:
            digest, source = parsed or parse_download(raw, frozen.get('sha256') if frozen else None)
        except Exception as exc:
            # Invalid sources never reach OCA's exception-swallowing updater.
            raise UserError('currency_download_invalid: ' + str(exc)) from exc
        # Serialize native configuration and immutable receipts only after download.
        # NO KEY UPDATE permits unrelated inserts referencing this company.
        self.env.cr.execute('SELECT id FROM res_company WHERE id=%s FOR NO KEY UPDATE', [company.id])
        receipt = self.acquisition_status(company.id, requested, request_key)
        if receipt['status'] != 'not_found':
            return receipt
        snapshot = self.env['eisledger.currency.snapshot'].search([('sha256', '=', digest)], limit=1)
        if not snapshot:
            snapshot = self.env['eisledger.currency.snapshot'].create({
                'sha256': digest, 'raw': base64.b64encode(raw), 'source_url': ECB_URL, 'fetched_at': fetched_at})
        missing = [{'currency': code, 'date': day, 'publication_date': pub,
                    'reason': 'currency_not_published_for_required_day'}
                   for code, day, pub in normalized if code not in source.get(pub, {})]
        if missing:
            # A not-yet-published (or stale download) day is retryable. A currency
            # absent on an already published day is unsupported for that day;
            # never carry a discontinued currency's last quote indefinitely.
            pending = all(item['publication_date'] > max(source) for item in missing)
            return {'status': 'retryable' if pending else 'unavailable',
                    'reason': 'currency_publication_not_available' if pending else 'currency_source_coverage_missing',
                    'missing': missing, 'snapshot_id': snapshot.id, 'sha256': digest}

        codes = sorted({r[0] for r in normalized})
        currencies = self.env['res.currency'].with_context(active_test=False).search([('name', 'in', codes)])
        if sorted(currencies.mapped('name')) != codes:
            return {'status': 'unavailable', 'reason': 'currency_not_installed'}
        currencies.write({'active': True})
        provider = self.env['res.currency.rate.provider'].with_context(active_test=False).search([
            ('company_id', '=', company.id), ('service', '=', 'ECB')], limit=1)
        if not provider:
            provider = self.env['res.currency.rate.provider'].create({
                'company_id': company.id, 'service': 'ECB', 'active': False,
                'currency_ids': [(6, 0, currencies.ids)]})
        # Use exactly the requested set during update, then preserve prior config.
        previous = provider.currency_ids
        provider.currency_ids = currencies
        effective = sorted({r[2] for r in normalized})
        Rate = self.env['res.currency.rate']
        # Do not overwrite conflicting rates on an already used historical day.
        for day, rates in source.items():
            if not effective[0] <= day <= effective[-1]:
                continue
            for currency in currencies:
                if currency.name not in rates:
                    continue
                existing = Rate.search([('company_id', '=', company.id), ('currency_id', '=', currency.id), ('name', '=', day)])
                expected = provider._process_rate(currency, rates[currency.name])
                if len(existing) > 1 or (existing and existing.rate != expected):
                    raise UserError('currency_existing_rate_conflict')
        provider.with_context(eisledger_fx_snapshot_id=snapshot.id)._update(
            fields.Date.to_date(effective[0]), fields.Date.to_date(effective[-1]))
        provider.currency_ids = previous | currencies
        for day, rates in source.items():
            if effective[0] <= day <= effective[-1]:
                for currency in currencies:
                    if currency.name in rates:
                        record = Rate.search([('company_id', '=', company.id), ('currency_id', '=', currency.id), ('name', '=', day)])
                        expected = provider._process_rate(currency, rates[currency.name])
                        if len(record) != 1 or record.provider_id != provider or record.rate != expected:
                            raise UserError('currency_provider_update_readback_failed')
                        record.eisledger_fx_snapshot_id = snapshot
        proof = self._inspect(company, normalized)
        if proof['status'] != 'covered':
            raise UserError('currency_post_update_coverage_failed')
        receipt = self.env['eisledger.currency.acquisition'].create({
            'company_id': company.id, 'request_key': request_key,
            'requirements_json': json.dumps(normalized), 'snapshot_id': snapshot.id, 'proof': proof})
        return dict(proof, acquisition_id=receipt.id, snapshot_id=snapshot.id, sha256=digest)


    @api.model
    def revalue_drafts(self, company_id, move_ids):
        """Revalue only explicitly selected draft invoices through native Odoo.

        Acquisition alone never changes accounting. No rates/formulas or supplied
        EUR values cross this API; Odoo converts and synchronizes taxes/terms.
        """
        company = self._company(company_id)
        if (not isinstance(move_ids, list) or not 1 <= len(move_ids) <= 100 or
                any(type(i) is not int or i <= 0 for i in move_ids) or len(set(move_ids)) != len(move_ids)):
            raise UserError('currency_revalue_ids_invalid')
        moves = self.env['account.move'].browse(move_ids).exists()
        if set(moves.ids) != set(move_ids):
            raise UserError('currency_revalue_move_missing')
        # Validate the whole selection before any write; an RPC transaction
        # rolls back native failures. Posted/reconciled history is untouched.
        for move in moves:
            move.check_access_rights('write')
            move.check_access_rule('write')
            if (move.company_id != company or move.state != 'draft' or
                    not move.is_invoice(include_receipts=True) or move.currency_id == company.currency_id or
                    any(line.matched_debit_ids or line.matched_credit_ids for line in move.line_ids)):
                raise UserError('currency_revalue_requires_unreconciled_foreign_draft_invoice')
            requested = [{'currency': move.currency_id.name, 'date_from': fields.Date.to_string(day)}
                         for day in {move.date, move.invoice_date or move.date}]
            if self.inspect_coverage(company.id, requested)['status'] != 'covered':
                raise UserError('currency_revalue_coverage_missing')
        for move in moves:
            commands = []
            for line in move.line_ids.filtered(lambda l: l.display_type in ('product', 'tax')):
                balance = line.currency_id._convert(line.amount_currency, company.currency_id,
                                                    company, line._get_rate_date())
                commands.append((1, line.id, {'balance': balance}))
            # Native write owns dynamic taxes, payment terms, rounding, balance
            # validation and all totals; do not independently calculate any.
            move.write({'line_ids': commands})
        return {'status': 'revalued', 'company_id': company.id,
                'moves': moves.read(['state', 'date', 'invoice_date', 'currency_id',
                                     'amount_total', 'amount_total_signed', 'line_ids'])}


class Move(models.Model):
    _inherit = 'account.move'

    def _post(self, soft=True):
        # Odoo may move a posting date because of a lock period. Check the final
        # native date in the same transaction; a missing rate rolls posting back.
        posted = super()._post(soft=soft)
        for move in posted.filtered(lambda m: m.currency_id != m.company_currency_id):
            proof = self.env['eisledger.currency.rates'].inspect_coverage(move.company_id.id, [{
                'currency': move.currency_id.name, 'date_from': fields.Date.to_string(move.date)}])
            if proof['status'] != 'covered':
                raise UserError('currency_posting_date_coverage_missing')
        return posted
