import re

from odoo import models


def reference_spans(text, references):
    """Exact business identifiers and their byte spans in unchanged source text."""
    occurrences = {}
    labelled = re.search(r'(?:\bReference|\bRéférence|\bVerwendungszweck)\s*:\s*([^\n|]+)', text, re.I)
    if labelled:
        start, end = labelled.span(1)
    else:
        start, end = 0, len(text.split(' | ')[0])
        metadata = re.search(r'\bTransaction\s*:', text[:end], re.I)
        if metadata:
            end = metadata.start()
    narrative = text[start:end]
    for reference in set(references):
        if not reference or reference != reference.strip():
            continue
        pattern = r'(?<![\w./-])' + re.escape(reference) + r'(?![\w./-])'
        if re.fullmatch(r'[\d\s./-]+', reference) and not labelled and narrative.strip() != reference:
            invoice_label = re.search(r'(?:\binvoices?|\bfactures?|\brechnungen?)\s*(?:no\.?|number|n°|nr\.?|#)?\s*[:#]?\s*([^|\n]+)', narrative, re.I)
            if not invoice_label or not re.search(pattern, invoice_label.group(1)):
                continue
        matches = list(re.finditer(pattern, narrative))
        if matches:
            occurrences[reference] = [{'text': m.group(),
                'startByte': len(text[:start + m.start()].encode()),
                'endByte': len(text[:start + m.end()].encode())} for m in matches]
    return occurrences


class ReconcileModel(models.Model):
    _inherit = 'account.reconcile.model'

    def _get_invoice_matching_amls_candidates(self, st_line, partner):
        if not self.env.context.get('eisledger_exact_reference_matching'):
            return super()._get_invoice_matching_amls_candidates(st_line, partner)
        self.ensure_one()
        # Preserve identifier characters, case and leading zeros. A prefix inside
        # another identifier (including slash/hyphen suffixes) is not a match.
        text = st_line.payment_ref or ''
        domain = st_line._get_default_amls_matching_domain() + [
            ('company_id', '=', st_line.company_id.id),
            ('account_id.account_type', 'in', ['asset_receivable', 'liability_payable']),
            ('move_id.move_type', 'in', ['out_invoice', 'in_invoice', 'out_refund',
                                      'in_refund', 'out_receipt', 'in_receipt']),
            ('move_id.ref', '!=', False),
        ]
        open_items = self.env['account.move.line'].search(domain)
        occurrences = reference_spans(text, open_items.mapped('move_id.ref'))
        if not occurrences:
            return
        found = open_items.filtered(lambda item: item.move_id.ref in occurrences)
        # Detect duplicate/multiple invoice references before narrowing by party,
        # direction or currency. Never silently select only part of a payment.
        provenance = {'eisledger_reference_spans': occurrences,
                      'eisledger_reference_candidate_ids': found.ids}
        if len(found) != 1:
            return dict(provenance, eisledger_reason='ambiguous_business_reference')
        eligible = self.env['account.move.line'].search(
            self._get_invoice_matching_amls_domain(st_line, partner) + [('id', 'in', found.ids)])
        currency = st_line.foreign_currency_id or st_line.currency_id
        if len(eligible) != 1 or eligible.currency_id != currency:
            return dict(provenance, eisledger_reason='business_reference_relationship_conflict')
        return dict(provenance, amls=eligible, allow_auto_reconcile=True)

    def _get_invoice_matching_amls_result(self, st_line, partner, candidate_vals):
        result = super()._get_invoice_matching_amls_result(st_line, partner, candidate_vals)
        if result and self.env.context.get('eisledger_exact_reference_matching'):
            for key in ('eisledger_reference_spans', 'eisledger_reference_candidate_ids'):
                result[key] = candidate_vals.get(key, {})
        return result
