"""reconcile step 1d · candidate invoices for one open bank line, each with its reasons.

Port of the archived candidate filter (c3310ea packages/tenant-workflows/accounting/
workflows/source_table.mjs:52-56 referenceAnchor, bank_rows.mjs:179-184), extended
per the repair plan: the partner is taken from the line itself or from its IBAN
(the same lookup OCA's _retrieve_partner does), and that partner's open items are
candidates too.

Code never computes an amount here. It compares Odoo's values only for identity:
currency equality, the sign of Odoo's residual against the sign of the bank line,
and whether an invoice reference occurs whole in the bank label. Odoo's
amount_residual is copied verbatim into the match input for Jev to read.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from ..jev_helpers import rid

INVOICE_TYPES = ['out_invoice', 'in_invoice', 'out_refund', 'in_refund', 'out_receipt', 'in_receipt']
MAX_CANDIDATES = 250          # bank_rows.mjs:185, the archived bound on one question
PAGE = 200
LINE_FIELDS = ['date', 'amount', 'payment_ref', 'partner_id', 'partner_name', 'account_number',
               'currency_id', 'foreign_currency_id', 'amount_currency', 'journal_id',
               'is_reconciled', 'eisledger_import_key', 'statement_id']
ITEM_FIELDS = ['move_id', 'partner_id', 'account_id', 'currency_id', 'amount_residual',
               'amount_residual_currency', 'date_maturity']
MOVE_FIELDS = ['ref', 'name', 'move_type', 'invoice_date', 'partner_id', 'currency_id',
               'amount_residual', 'amount_total']


def reference_anchor(label: str, invoice_reference: str | None) -> bool:
    """The invoice reference occurs whole in the label: not inside a longer word or number.

    Case-insensitive, like the archive's /iu regex; a letter or digit (not '_')
    on either side breaks the anchor, as [\\p{L}\\p{N}] did.
    """
    if not invoice_reference or not label:
        return False
    pattern = r'(?<![^\W_])' + re.escape(invoice_reference) + r'(?![^\W_])'
    return re.search(pattern, label, re.IGNORECASE) is not None


def sanitize_iban(value: Any) -> str:
    """res.partner.bank.sanitized_acc_number: no spaces or separators, upper case."""
    return re.sub(r'[^A-Za-z0-9]', '', str(value or '')).upper()


def line_currency(line: dict) -> int | None:
    return rid(line.get('foreign_currency_id')) or rid(line.get('currency_id')) or None


def outbound(value: Any) -> bool:
    """Direction of an Odoo-produced signed number (a comparison, not arithmetic)."""
    return float(value) < 0


@dataclass
class OpenItems:
    """Posted, unreconciled receivable/payable items of invoices with an Odoo residual."""
    items: list[dict] = field(default_factory=list)
    moves: dict[int, dict] = field(default_factory=dict)

    @classmethod
    def load(cls, client) -> 'OpenItems':
        domain = [('parent_state', '=', 'posted'), ('reconciled', '=', False),
                  ('account_id.account_type', 'in', ['asset_receivable', 'liability_payable']),
                  ('move_id.move_type', 'in', INVOICE_TYPES), ('amount_residual', '!=', 0)]
        items: list[dict] = []
        offset = 0
        while True:
            page = client.execute_kw('account.move.line', 'search_read', [domain],
                                     {'fields': ITEM_FIELDS, 'limit': PAGE, 'offset': offset, 'order': 'id'})
            items.extend(page)
            if len(page) < PAGE:
                break
            offset += PAGE
        move_ids = sorted({rid(item['move_id']) for item in items})
        moves = {}
        for start in range(0, len(move_ids), PAGE):
            for move in client.execute_kw('account.move', 'read', [move_ids[start:start + PAGE], MOVE_FIELDS], {}):
                moves[move['id']] = move
        return cls(items, moves)


def draft_invoices(client) -> list[dict]:
    """Draft invoices with a reference: Odoo cannot reconcile against them until posted."""
    return client.execute_kw('account.move', 'search_read',
        [[('state', '=', 'draft'), ('move_type', 'in', INVOICE_TYPES), ('ref', '!=', False)]],
        {'fields': ['ref', 'name', 'partner_id'], 'order': 'id'})


def drafts_named(line: dict, drafts: list[dict]) -> list[dict]:
    """The draft invoices whose reference occurs whole in the bank label."""
    label = str(line.get('payment_ref') or '')
    return [move for move in drafts if reference_anchor(label, move.get('ref'))]


def line_partner(client, line: dict) -> dict | None:
    """The line's partner, else the one partner owning the line's IBAN (OCA _retrieve_partner)."""
    if rid(line.get('partner_id')):
        return {'id': rid(line['partner_id']), 'name': _name(line['partner_id']), 'reason': 'partner_on_bank_line'}
    iban = sanitize_iban(line.get('account_number'))
    if not iban:
        return None
    banks = client.execute_kw('res.partner.bank', 'search_read', [[('sanitized_acc_number', '=', iban)]],
                              {'fields': ['partner_id'], 'limit': 5})
    partners = {rid(bank['partner_id']): bank['partner_id'] for bank in banks if rid(bank.get('partner_id'))}
    if len(partners) != 1:
        return None
    (partner_id, value), = partners.items()
    return {'id': partner_id, 'name': _name(value), 'reason': 'partner_from_iban', 'iban': iban}


def candidates(line: dict, open_items: OpenItems, partner: dict | None) -> tuple[list[dict], list[dict]]:
    """Candidate invoices for one bank line, and the invoices excluded with why.

    A candidate is one invoice with exactly one open receivable/payable item in
    the line's currency whose Odoo residual has the line's direction, and either
    its reference found whole in the label or the line's partner. Reasons say which.
    """
    label = str(line.get('payment_ref') or '')
    currency = line_currency(line)
    direction = outbound(line.get('amount') or 0)
    by_move: dict[int, list[dict]] = {}
    for item in open_items.items:
        by_move.setdefault(rid(item['move_id']), []).append(item)
    found, excluded = [], []
    for move_id, items in by_move.items():
        move = open_items.moves.get(move_id) or {}
        reasons = []
        reference = move.get('ref') or ''
        if reference_anchor(label, reference):
            reasons.append({'reason': 'reference_in_label', 'reference': reference})
        partner_ids = {rid(item.get('partner_id')) for item in items} | {rid(move.get('partner_id'))}
        if partner and partner['id'] in partner_ids:
            reasons.append({'reason': partner['reason'], 'partner_id': partner['id']})
        if not reasons:
            continue
        summary = {'move_id': move_id, 'ref': reference, 'name': move.get('name')}
        if any(rid(item.get('currency_id')) != currency for item in items):
            excluded.append(dict(summary, reasons=reasons, excluded='other_currency'))
            continue
        same_direction = [item for item in items if outbound(item['amount_residual']) == direction]
        if not same_direction:
            excluded.append(dict(summary, reasons=reasons, excluded='opposite_direction'))
            continue
        if len(same_direction) != 1:
            excluded.append(dict(summary, reasons=reasons, excluded='several_open_items_on_invoice'))
            continue
        item = same_direction[0]
        found.append({
            'key': f'id_{move_id}', 'move_id': move_id, 'item_ids': [item['id']],
            'invoice': reference or move.get('name'), 'name': move.get('name'),
            'partner': _name(item.get('partner_id') or move.get('partner_id')),
            'partner_id': rid(item.get('partner_id') or move.get('partner_id')) or None,
            'move_type': move.get('move_type'), 'invoice_date': move.get('invoice_date') or None,
            'date_maturity': item.get('date_maturity') or None,
            # Odoo's figures, copied as Odoo returned them.
            'residual': _text(item.get('amount_residual_currency')
                              if rid(item.get('currency_id')) and item.get('amount_residual_currency') not in (None, False)
                              else item.get('amount_residual')),
            'currency': _name(item.get('currency_id')),
            'reasons': reasons})
    found.sort(key=lambda row: (not any(r['reason'] == 'reference_in_label' for r in row['reasons']), row['move_id']))
    return found, excluded


# Where an open debt of each nature sits: the payroll accounts set on the company, and
# the accounts placed on these PCN leaves (4714 staff · 461 tax debts · 462 social security).
NATURE_COMPANY_FIELDS = {'salary': ('lu_net_salary_payable_account_id',),
                         'tax_social': ('lu_withholding_payable_account_id', 'lu_social_security_payable_account_id')}
NATURE_LEAF_PREFIXES = {'salary': ('4714',), 'tax_social': ('461', '462')}
LIABILITY_ITEM_FIELDS = [*ITEM_FIELDS, 'name', 'date']


def nature_accounts(client, nature: str, accounts: list[dict]) -> dict[int, str]:
    """{account id: display code} of the accounts an open salary or tax/social debt sits on.

    `accounts` are the tenant's accounts as AccountMap reads them. The payroll
    fields exist only when the payroll addon is installed; without it the PCN
    leaves alone decide.
    """
    from .accounts import effective_code
    found: dict[int, str] = {}
    prefixes = NATURE_LEAF_PREFIXES.get(nature, ())
    for account in accounts:
        if not account.get('deprecated') and effective_code(account).startswith(prefixes) and prefixes:
            found[int(account['id'])] = str(account.get('code') or '')
    try:
        rows = client.execute_kw('res.company', 'search_read', [[]],
                                 {'fields': list(NATURE_COMPANY_FIELDS.get(nature, ())), 'limit': 2})
    except RuntimeError:
        rows = []
    if len(rows) == 1:
        for name in NATURE_COMPANY_FIELDS.get(nature, ()):
            if rid(rows[0].get(name)):
                found[rid(rows[0][name])] = _name(rows[0][name]) or ''
    return found


def liability_candidates(client, line: dict, account_ids: list[int]) -> list[dict]:
    """Open items on the given accounts, in the line's currency and direction, one candidate each."""
    if not account_ids:
        return []
    items = client.execute_kw('account.move.line', 'search_read',
        [[('parent_state', '=', 'posted'), ('reconciled', '=', False), ('account_id', 'in', sorted(account_ids)),
          ('amount_residual', '!=', 0)]],
        {'fields': LIABILITY_ITEM_FIELDS, 'limit': MAX_CANDIDATES + 1, 'offset': 0, 'order': 'date, id'})
    currency = line_currency(line)
    direction = outbound(line.get('amount') or 0)
    found = []
    for item in items:
        if rid(item.get('currency_id')) != currency or outbound(item['amount_residual']) != direction:
            continue
        found.append({
            'key': f'id_{item["id"]}', 'item_ids': [item['id']], 'move_id': rid(item.get('move_id')),
            'invoice': _name(item.get('move_id')) or str(item['id']), 'name': item.get('name') or None,
            'partner': _name(item.get('partner_id')), 'partner_id': rid(item.get('partner_id')) or None,
            'move_type': 'entry', 'invoice_date': item.get('date') or None,
            'date_maturity': item.get('date_maturity') or None,
            'residual': _text(item.get('amount_residual_currency')
                              if rid(item.get('currency_id')) and item.get('amount_residual_currency') not in (None, False)
                              else item.get('amount_residual')),
            'currency': _name(item.get('currency_id')),
            'reasons': [{'reason': 'open_item_on_account', 'account': _name(item.get('account_id'))}]})
    return found


def transfer_candidates(client, line: dict) -> list[dict]:
    """Open lines on the company's other bank journals, same currency, opposite direction."""
    rows = client.execute_kw('account.bank.statement.line', 'search_read',
        [[('is_reconciled', '=', False), ('id', '!=', line['id']), ('journal_id', '!=', rid(line.get('journal_id'))),
          ('journal_id.type', 'in', ['bank', 'cash'])]],
        {'fields': ['date', 'amount', 'payment_ref', 'currency_id', 'foreign_currency_id', 'journal_id'],
         'limit': MAX_CANDIDATES + 1, 'order': 'date, id'})
    currency = line_currency(line)
    direction = outbound(line.get('amount') or 0)
    return [{'key': f'id_{row["id"]}', 'line_id': row['id'], 'invoice': f'{_name(row.get("journal_id"))} {row.get("date")}',
             'name': row.get('payment_ref') or None, 'partner': None, 'partner_id': None, 'move_type': 'bank_line',
             'invoice_date': row.get('date') or None, 'date_maturity': None,
             'residual': _text(row.get('amount')), 'currency': _name(row.get('foreign_currency_id')) or _name(row.get('currency_id')),
             'reasons': [{'reason': 'open_line_on_other_bank_journal', 'journal': _name(row.get('journal_id'))}]}
            for row in rows
            if line_currency(row) == currency and outbound(row.get('amount') or 0) != direction]


def referenced(candidate: dict) -> bool:
    return any(r['reason'] == 'reference_in_label' for r in candidate['reasons'])


def other_open_lines(client, line: dict, partner: dict | None, limit: int = 50) -> list[dict]:
    """Other unreconciled bank lines of the same partner (instalments, combined payments)."""
    if not partner:
        return []
    banks = client.execute_kw('res.partner.bank', 'search_read', [[('partner_id', '=', partner['id'])]],
                              {'fields': ['sanitized_acc_number'], 'limit': 20})
    accounts = [bank['sanitized_acc_number'] for bank in banks if bank.get('sanitized_acc_number')]
    domain = [('is_reconciled', '=', False), ('id', '!=', line['id'])]
    domain += (['|', ('partner_id', '=', partner['id']), ('account_number', 'in', accounts)]
               if accounts else [('partner_id', '=', partner['id'])])
    rows = client.execute_kw('account.bank.statement.line', 'search_read', [domain],
                             {'fields': ['date', 'amount', 'payment_ref', 'currency_id'], 'limit': limit, 'order': 'date, id'})
    return [{'id': row['id'], 'date': row.get('date'), 'amount': _text(row.get('amount')),
             'label': row.get('payment_ref') or '', 'currency': _name(row.get('currency_id'))} for row in rows]


def _name(value: Any) -> str | None:
    return value[1] if isinstance(value, (list, tuple)) and len(value) > 1 else None


def _text(value: Any) -> str | None:
    return None if value is None or value is False else str(value)
