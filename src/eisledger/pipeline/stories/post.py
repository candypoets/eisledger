"""post · code · Odoo JSON-RPC (odoo.py:92).

Invoices -> Odoo account.move; Odoo computes every total. Code only compares Odoo's
amount_total with the printed total as numbers (same_number, no rounding): when they
are equal Odoo confirms the invoice (action_post), else it stays a draft for review.
Bank statements -> account.bank.statement with lines keyed by eisledger_import_key,
unique per journal (eisledger_bank_reconcile bank_statement_line.py:14-19). The bank
journal is found by the number the bank prints (IBAN or its own number), else created;
the client is never asked for a journal.
Matching is left to the reconcile story (eisledger_defer_rules).

Idempotent: an invoice is found again by move type + partner + ref (the printed
number); a statement line by journal + import key.
"""
from __future__ import annotations

import base64
import hashlib
import json
from pathlib import Path
from typing import Any

from ...workbench_artifacts import same_number
from ..accounts import AccountMap, LeafUnmapped, leaf_labels
from ..story import Observation, StoryContext, StoryOutcome

STORY = 'post'
MOVE_TYPES = {'purchase': 'in_invoice', 'sale': 'out_invoice'}


def run(ctx: StoryContext) -> StoryOutcome:
    if ctx.client is None:
        return StoryOutcome('passes', reason='mock mode: no Odoo', detail={'invoices': [], 'statements': []})
    accounts = AccountMap(ctx.client, leaf_labels(ctx.job_dir))
    observations: list[Observation] = []
    invoices, statements = [], []
    for name, result in ctx.results('invoice').items():
        row, found = _invoice(ctx, accounts, result.get('attachment') or name, result.get('work') or {})
        invoices.append(row)
        observations.extend(found)
    for name, result in ctx.results('bank_statement').items():
        row, found = _statement(ctx, result.get('attachment') or name, result.get('work') or {})
        statements.append(row)
        observations.extend(found)
    return StoryOutcome('passes', observations, detail={
        'invoices': invoices, 'statements': statements, 'accounts_created': accounts.created})


# ---------------------------------------------------------------- invoices

def _invoice(ctx, accounts, attachment, work):
    client = ctx.client
    number = str(work.get('number') or '').strip()
    item = f'{attachment} · invoice {number}'.strip()
    where = _where(attachment, work.get('source'))

    def gap(text, audience='review'):
        return {'attachment': attachment, 'number': number, 'state': 'observation'}, [
            Observation(STORY, audience, item, text, where)]

    move_type = MOVE_TYPES.get(work.get('direction'))
    if not move_type:
        return gap('The invoice direction is neither purchase nor sale; nothing was booked.')
    if not number:
        return gap('The invoice has no document number; nothing was booked.')
    if str(work.get('total') or '').strip().startswith('-'):
        return gap('The printed total is negative (a credit note); it was not booked as an invoice.')
    try:
        partner_id, partner_gap = _partner(client, work.get('partner') or {})
        if partner_gap:
            return gap(partner_gap)
        existing = client.execute_kw('account.move', 'search_read',
            [[('move_type', '=', move_type), ('partner_id', '=', partner_id), ('ref', '=', number),
              ('state', '!=', 'cancel')]],
            {'fields': ['state', 'amount_total'], 'order': 'id'})
        posted = [m for m in existing if m['state'] == 'posted']
        if posted:
            return {'attachment': attachment, 'number': number, 'state': 'already_posted', 'move_id': posted[0]['id']}, [
                Observation(STORY, 'review', item, 'This document number is already posted in Odoo; no second entry was made.', where)]
        if existing:
            move_id, created = existing[0]['id'], False
        else:
            values, line_gap = _move_values(client, accounts, move_type, partner_id, number, work, attachment)
            if line_gap:
                return gap(line_gap)
            move_id, created = int(client.execute_kw('account.move', 'create', [values])), True
        _attach(ctx, attachment, move_id)
        read = client.execute_kw('account.move', 'read', [[move_id], ['amount_total', 'state']])[0]
    except LeafUnmapped as error:
        return gap(str(error) + '; nothing was booked.')
    except RuntimeError as error:   # OdooProvisioningError: Odoo refused the write
        return gap('Odoo refused the draft: ' + str(error)[:500])
    row = {'attachment': attachment, 'number': number, 'move_id': move_id, 'created': created,
           'odoo_total': read['amount_total'], 'printed_total': work.get('total')}
    if same_number(read['amount_total'], work.get('total')):
        # Odoo's total is the printed one: Odoo confirms the invoice, so reconcile can
        # match its payment and close counts it. Nothing is confirmed on a mismatch.
        if read.get('state') == 'draft':
            try:
                client.execute_kw('account.move', 'action_post', [[move_id]])
                confirmed = client.execute_kw('account.move', 'read', [[move_id], ['state']])[0].get('state') == 'posted'
                refusal = '' if confirmed else 'the invoice is still a draft'
            except RuntimeError as error:
                confirmed, refusal = False, str(error)[:500]
            if not confirmed:
                return {**row, 'state': 'confirm_refused'}, [Observation(STORY, 'review', item,
                    'Odoo\'s total equals the printed total, but Odoo did not confirm the invoice '
                    f'({refusal}); it is kept as a draft.', f'account.move {move_id} · {where}')]
        return {**row, 'state': 'posted'}, [Observation(STORY, 'info', item,
            'Booked and confirmed in Odoo; Odoo\'s total equals the printed total.', f'account.move {move_id}')]
    return {**row, 'state': 'total_mismatch'}, [Observation(STORY, 'review', item,
        f'Odoo computes a total of {read["amount_total"]} but the document prints {work.get("total")}; '
        'the draft is kept unposted for review.', f'account.move {move_id} · {where}')]


def _partner(client, partner):
    """Find by VAT number, else by exact name; create when absent. Returns (id, gap)."""
    name = str(partner.get('name') or '').strip()
    vat = ''.join(str(partner.get('vat') or '').split()).upper()
    if vat:
        found = client.execute_kw('res.partner', 'search', [[('vat', '=', vat)]], {'order': 'id'})
        if not found and vat[:2].isalpha():
            found = client.execute_kw('res.partner', 'search', [[('vat', '=', vat[2:])]], {'order': 'id'})
        if len(found) > 1:
            commercial = client.execute_kw('res.partner', 'search',
                [[('id', 'in', found), ('parent_id', '=', False)]], {'order': 'id'})
            found = commercial or found
        if len(found) > 1:
            return None, f'More than one Odoo partner carries VAT number {vat}; nothing was booked.'
        if found:
            return found[0], None
    if name:
        # With a VAT number, only a same-name partner without one may be reused.
        domain = [('name', '=ilike', name), ('parent_id', '=', False), *([('vat', '=', False)] if vat else [])]
        found = client.execute_kw('res.partner', 'search', [domain], {'order': 'id'})
        if len(found) > 1:
            return None, f'More than one Odoo partner is named {name}; nothing was booked.'
        if found:
            return found[0], None
    if not name:
        return None, 'The invoice names no counterparty; nothing was booked.'
    values = {'name': name, 'is_company': True, **({'vat': vat} if vat else {})}
    return int(client.execute_kw('res.partner', 'create', [values])), None


def _move_values(client, accounts, move_type, partner_id, number, work, attachment):
    lines = work.get('lines') or []
    if not lines:
        return None, 'The invoice has no lines; nothing was booked.'
    currency = str(work.get('currency') or '').strip().upper()
    currency_ids = client.execute_kw('res.currency', 'search', [[('name', '=', currency)]],
                                     {'context': {'active_test': False}}) if currency else []
    if len(currency_ids) != 1:
        return None, f'Currency {currency or "(none)"} is not known in Odoo; nothing was booked.'
    invoice_lines = []
    for line in lines:
        if not str(line.get('tax_id') or '').isdigit():
            return None, f'Line {line.get("description")!r} has no Odoo tax; nothing was booked.'
        invoice_lines.append((0, 0, {
            'name': str(line.get('description') or ''),
            'account_id': accounts.account_for(line.get('pcn')),
            'tax_ids': [(6, 0, [int(line['tax_id'])])],
            'quantity': 1,
            # Odoo converts the printed string; code never parses amounts into floats.
            'price_unit': str(line.get('amount')),
        }))
    values = {'move_type': move_type, 'partner_id': partner_id, 'ref': number,
              'currency_id': currency_ids[0], 'invoice_line_ids': invoice_lines,
              'narration': f'Source: {attachment}'}
    if work.get('date'):
        values['invoice_date'] = work['date']
    return values, None


def _attach(ctx, attachment, move_id):
    path = _source_file(ctx, attachment)
    if path is None:
        return
    client = ctx.client
    if client.execute_kw('ir.attachment', 'search', [[('res_model', '=', 'account.move'),
            ('res_id', '=', move_id), ('name', '=', path.name)]]):
        return
    client.execute_kw('ir.attachment', 'create', [{'name': path.name, 'res_model': 'account.move', 'res_id': move_id,
        'type': 'binary', 'datas': base64.b64encode(path.read_bytes()).decode('ascii')}])


# ---------------------------------------------------------------- statements

def _statement(ctx, attachment, work):
    client = ctx.client
    # The number the bank prints for this account: an IBAN, else the bank's own number.
    # It names the account at the bank, never a ledger (PCN) account.
    printed = str(work.get('iban') or work.get('account_number') or '').strip()
    number = _sanitized(printed)
    item = f'{attachment} · bank statement' + (f' {printed}' if printed else '')
    linked = created = None
    try:
        journal, why = _bank_journal(client, number)
        if journal is None and not why:
            journal, linked = _link_unused_journal(client, number) if number else (None, None)
        if journal is None and not why:
            journal = _create_journal(client, printed, str(work.get('currency') or '').strip().upper())
            created = journal.get('name') or str(journal['id'])
    except RuntimeError as error:
        return {'attachment': attachment, 'state': 'observation'}, [
            Observation(STORY, 'review', item, 'Odoo could not find or create the bank journal: ' + str(error)[:500], attachment)]
    if journal is None:
        # Never a client question: which of several journals a statement belongs to is ours to settle.
        return {'attachment': attachment, 'state': 'observation'}, [Observation(STORY, 'review', item, why, attachment)]
    currency = str(work.get('currency') or '').strip().upper()
    journal_currency = (journal.get('currency_id') or [None, None])[1] or _company_currency(client)
    if currency and journal_currency and currency != journal_currency:
        return {'attachment': attachment, 'state': 'observation', 'journal_id': journal['id']}, [
            Observation(STORY, 'review', item, f'The statement is in {currency} but the Odoo journal is in {journal_currency}; nothing was imported.', attachment)]
    source = source_identity(ctx, attachment, work)
    pages, found = [], []
    for page in work.get('pages') or []:
        lines = page.get('lines') or []
        if not lines:
            pages.append({'page': page.get('page'), 'state': 'no_movements'})
            continue
        keys = [f'{source}:p{page.get("page")}:l{index}' for index in range(1, len(lines) + 1)]
        where = f'{attachment} p.{page.get("page")}'
        try:
            existing = client.execute_kw('account.bank.statement.line', 'search_read',
                [[('journal_id', '=', journal['id']), ('eisledger_import_key', 'in', keys)]],
                {'fields': ['eisledger_import_key', 'statement_id']})
            if len(existing) == len(keys):
                pages.append({'page': page.get('page'), 'state': 'already_imported',
                              'line_ids': [row['id'] for row in existing]})
                continue
            if existing:
                pages.append({'page': page.get('page'), 'state': 'observation'})
                found.append(Observation(STORY, 'review', where, 'Only part of this page is already in Odoo; '
                                         'nothing more was imported so the page is not split.', where))
                continue
            statement_id = client.execute_kw('account.bank.statement', 'create', [{
                'name': f'{attachment} p.{page.get("page")}',
                'balance_start': str(page.get('opening')), 'balance_end_real': str(page.get('closing')),
                'line_ids': [(0, 0, {'journal_id': journal['id'], 'date': line.get('date'),
                    'payment_ref': str(line.get('label') or ''), 'amount': str(line.get('amount')),
                    **({'partner_name': line['counterparty']} if line.get('counterparty') else {}),
                    **({'account_number': line['iban']} if line.get('iban') else {}),
                    'eisledger_import_key': key}) for line, key in zip(lines, keys)]}],
                {'context': {'eisledger_defer_rules': True}})
            pages.append({'page': page.get('page'), 'state': 'imported', 'statement_id': statement_id})
        except RuntimeError as error:
            reason = str(error)
            text = ('Odoo has no ECB rate covering this foreign-currency statement; nothing was imported.'
                    if 'foreign_bank_currency_coverage_missing' in reason
                    else 'Odoo refused the statement import: ' + reason[:500])
            pages.append({'page': page.get('page'), 'state': 'observation'})
            found.append(Observation(STORY, 'review', where, text, where))
    if linked:
        found.insert(0, Observation(STORY, 'info', item, f'Bank account {printed} was set on the Odoo bank journal '
                                    f'{linked}, which had no bank account yet.', f'account.journal {journal["id"]}'))
    if not any(o.audience != 'info' for o in found):
        found.append(Observation(STORY, 'info', item, 'Statement imported into Odoo.', f'account.journal {journal["id"]}'))
    if created:
        found.insert(0, Observation(STORY, 'review', item, 'Odoo had no bank journal for '
                                    + (f'bank account {printed}' if printed else 'this statement')
                                    + f'; the bank journal "{created}" was created.', f'account.journal {journal["id"]}'))
    return {'attachment': attachment, 'journal_id': journal['id'], 'pages': pages,
            'state': 'observation' if any(p['state'] == 'observation' for p in pages) else 'ok'}, found


def _sanitized(number):
    """res.partner.bank.sanitized_acc_number: no spaces or separators, upper case."""
    return ''.join(ch for ch in str(number or '') if ch.isalnum()).upper()


JOURNAL_FIELDS = ['name', 'currency_id', 'bank_account_id']


def _bank_journal(client, number):
    """(journal, '') when one is found; (None, why) when the choice is not ours to make;
    (None, '') when none exists yet and one may be linked or created."""
    if number:
        banks = client.execute_kw('res.partner.bank', 'search', [[('sanitized_acc_number', '=', number)]])
        journals = client.execute_kw('account.journal', 'search_read',
            [[('type', '=', 'bank'), ('bank_account_id', 'in', banks)]], {'fields': JOURNAL_FIELDS, 'order': 'id'}) if banks else []
        if len(journals) > 1:
            return None, 'More than one Odoo bank journal holds this bank account; nothing was imported.'
        return (journals[0], '') if journals else (None, '')
    # The statement prints no number: the company's only bank journal is the one.
    journals = client.execute_kw('account.journal', 'search_read', [[('type', '=', 'bank')]],
                                 {'fields': JOURNAL_FIELDS, 'order': 'id'})
    if len(journals) > 1:
        return None, ('The statement prints no account number and Odoo has several bank journals; '
                      'nothing was imported.')
    return (journals[0], '') if journals else (None, '')


def _link_unused_journal(client, number):
    """No journal holds this number: like Odoo's statement import on a journal without a
    bank account (account.journal.set_bank_account), give it to the company's only
    bank journal that has none. Returns (journal, its name) or (None, None)."""
    journals = client.execute_kw('account.journal', 'search_read',
        [[('type', '=', 'bank'), ('bank_account_id', '=', False)]],
        {'fields': JOURNAL_FIELDS, 'order': 'id'})
    if len(journals) != 1:
        return None, None
    client.execute_kw('account.journal', 'set_bank_account', [[journals[0]['id']], number])
    journal, _ = _bank_journal(client, number)
    return (journal, journals[0].get('name') or str(journals[0]['id'])) if journal else (None, None)


def _create_journal(client, printed, currency):
    """A bank journal for an account Odoo does not know yet, as payroll creates its
    journal when missing (stories/payroll.py). Only the name, the type and the printed
    number are sent; Odoo gives the journal its code and its own ledger account
    (eisledger_bank_reconcile tests/test_post_bank_journal.py)."""
    values = {'name': f'Bank {printed}' if printed else 'Bank', 'type': 'bank'}
    if printed:
        values['bank_acc_number'] = printed
    if currency and currency != _company_currency(client):
        found = client.execute_kw('res.currency', 'search', [[('name', '=', currency)]],
                                  {'context': {'active_test': False}})
        if len(found) == 1:
            values['currency_id'] = found[0]
    journal_id = int(client.execute_kw('account.journal', 'create', [values]))
    return client.execute_kw('account.journal', 'read', [[journal_id], JOURNAL_FIELDS])[0]


def _company_currency(client):
    companies = client.execute_kw('res.company', 'search_read', [[]], {'fields': ['currency_id'], 'limit': 1})
    return (companies[0].get('currency_id') or [None, None])[1] if companies else None


# ---------------------------------------------------------------- sources

def _attachment_record(ctx, attachment):
    for row in (ctx.job.get('message') or {}).get('attachments') or []:
        stored = str(row.get('stored_path') or '')
        if attachment in (row.get('filename'), stored, Path(stored).name):
            return row
    return None


def _source_file(ctx, attachment):
    row = _attachment_record(ctx, attachment)
    candidates = [ctx.workspace / row['stored_path']] if row and row.get('stored_path') else []
    candidates.append(ctx.workspace / attachment)
    root = Path(ctx.workspace).resolve()
    for path in candidates:
        resolved = path.resolve()
        if resolved.is_file() and resolved.is_relative_to(root):
            return resolved
    return None


def source_identity(ctx, attachment, work):
    """The source's SHA-256: the stored attachment's, else the file's, else the result's own."""
    row = _attachment_record(ctx, attachment)
    if row and row.get('sha256'):
        return row['sha256']
    path = _source_file(ctx, attachment)
    if path is not None:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    return hashlib.sha256(json.dumps({'attachment': attachment, 'work': work}, sort_keys=True).encode()).hexdigest()


def _where(attachment, source):
    if isinstance(source, dict) and source.get('page'):
        return f'{source.get("file") or attachment} p.{source["page"]}'
    return attachment
