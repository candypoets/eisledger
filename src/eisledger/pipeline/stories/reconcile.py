"""reconcile · code, then one Jev request per leftover line (no session).

Repair plan (FigCraft "reconcile — proposal", PROPOSAL · Repair plan):
  1b  the post story imported this job's statements with eisledger_import_key
      '<source sha256>:p<page>:l<n>' (post.py _statement); those lines are read here.
  1c  Odoo's exact-reference rules per open line: eisledger_apply_reconcile_rules
      (eisledger_bank_reconcile bank_statement_line.py:215); matched -> done.
  1d  candidates in Python, each with its reasons (pipeline/reconcile_candidates.py).
  1e  results/match-input/<line id>.json: row · rule outcome · candidates + reasons ·
      other open lines of the same partner. Everything Jev sees is in that file.
  nature  what the documents story said each line is (results.py BANK_NATURES) decides
      the counterpart looked for: invoice_payment -> open invoices (as before);
      salary, tax_social -> open debts on their accounts; own_transfer -> the open
      line on another bank journal; bank_fee, interest -> no candidate, Odoo books
      the whole line on its PCN leaf (eisledger_book_counterpart) and the booking
      is a review line; unknown -> the client is asked what the movement is for.
  gate 0 candidates -> no Jev call; an invoice payment asks the client which invoice
      it pays, any other nature is left unmatched for review.
  2a  one Jev request per remaining line (pipeline/jev.py); key on the runner only.
  2b  one invoice: choice NONE · AMBIGUOUS · id_<invoice>; a label naming several
      candidate invoices: one yes/no per candidate instead of MULTIPLE.
      A pick or a yes below YES_AT is not applied; the client is asked.
  2c  the selected items together -> eisledger_reconcile_selected (a transfer:
      eisledger_reconcile_transfer); Odoo computes partial/full and every residual.
  2d  read back is_reconciled; the line is reconciled, or blocked with the reason.

Story status: 'passes' when Odoo's matching ran and every leftover line is either
reconciled or left unmatched with an observation (acceptance: "has Jev's candidate
applied, or is unmatched") -- including when no Jev key is configured. 'blocked'
only when Odoo's automatic matching could not run on any open line (the addon is
missing or refused), since then the first acceptance item cannot hold.
No amount is computed here; the only figures in observations are Odoo's.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ...jev_helpers import rid
from .. import reconcile_candidates as rc
from ..accounts import AccountMap, LeafUnmapped, leaf_labels
from ..jev import INSTRUCTIONS, Jev, JevError, boolean_question, choice_question
from ..results import BANK_LEAF_NATURES
from ..story import Observation, StoryContext, StoryOutcome
from .post import source_identity

STORY = 'reconcile'
LINE = 'account.bank.statement.line'
# One bar for both question shapes. A yes/no answer counts only when Jev is clearly on
# one side; a picked candidate counts only when Jev's confidence reaches the same bar.
# Anything else is AMBIGUOUS and goes to the client: a wrong match is booked silently,
# a question costs one reply. 0.8 is a conservative default until it is measured on
# bank lines whose invoice is known (results/match-output keeps every probability).
YES_AT = 0.8
NO_AT = 0.2
NATURE_WORDS = {'bank_fee': 'a bank fee', 'interest': 'bank interest', 'salary': 'a salary payment',
                'tax_social': 'a tax or social security payment', 'own_transfer': 'a transfer between own accounts'}
NATURE_COUNTERPART = {'invoice_payment': 'invoice', 'salary': 'salary payable', 'tax_social': 'tax or social security debt',
                      'own_transfer': 'line on another bank account'}
_FROM_ENV = object()

CHOICE_INSTRUCTIONS = (
    'Select the candidate invoice settled by this bank movement. A reference found in the label is '
    'necessary context but not sufficient: consider direction, party and dates. An equal amount alone '
    'does not identify an invoice. Answer NONE if no candidate is settled by it, AMBIGUOUS if the '
    'evidence does not establish one.')
NATURE_INSTRUCTIONS = (
    'This bank movement is {what}. Select the candidate {counterpart} it settles. Consider direction, '
    'party, period and dates; an equal amount alone does not identify it. Answer NONE if no candidate '
    'is settled by it, AMBIGUOUS if the evidence does not establish one.')
YES_NO_INSTRUCTIONS = (
    'The bank label names several invoices. Is candidate {key} ({invoice}) one of the invoices this '
    'single bank movement settles? An equal amount alone does not identify an invoice.')


def run(ctx: StoryContext, jev: Any = _FROM_ENV) -> StoryOutcome:
    if ctx.client is None:
        return StoryOutcome('passes', reason='mock mode: no Odoo', detail={'lines': []})
    if jev is _FROM_ENV:
        jev, jev_missing = Jev.from_env()
    else:
        jev_missing = '' if jev is not None else 'no Jev client'
    client = ctx.client
    lines = _job_lines(ctx)
    if not lines:
        return StoryOutcome('passes', reason='no imported bank lines in this job', detail={'lines': []})
    open_items = drafts = accounts = None
    transferred: set[int] = set()   # other-journal lines a transfer already reconciled
    observations: list[Observation] = []
    rows: list[dict] = []
    rules_ran = rules_failed = 0
    for line in lines:
        item = line['item']
        row = {'id': line['id'], 'item': item}
        rows.append(row)
        if line.get('is_reconciled'):
            row['status'] = 'already_reconciled'
            continue
        # 1c Odoo's rules.
        try:
            rules = client.execute_kw(LINE, 'eisledger_apply_reconcile_rules', [[line['id']]])
            rules_ran += 1
        except RuntimeError as error:
            rules_failed += 1
            row.update(status='rules_failed', reason=str(error)[:300])
            observations.append(Observation(STORY, 'review', item,
                'Odoo\'s automatic matching could not run on this bank line: ' + str(error)[:300], f'{LINE} {line["id"]}'))
            continue
        rule = (rules or [{}])[0]
        row['rule_outcome'] = rule
        if _reconciled(client, line['id']):
            row['status'] = 'reconciled_rules'
            continue
        if rule.get('status') == 'needs_review':
            row.update(status='rule_needs_review', reason=rule.get('reason'))
            observations.append(Observation(STORY, 'review', item,
                f'Odoo\'s matching left this bank line for review ({rule.get("reason")}).', f'{LINE} {line["id"]}'))
            continue
        nature = line.get('nature') or 'invoice_payment'
        row['nature'] = nature
        where = f'{LINE} {line["id"]}'
        # A fee or interest line pays nothing: Odoo books the whole line on its leaf.
        if nature in BANK_LEAF_NATURES:
            if accounts is None:
                accounts = AccountMap(client, leaf_labels(ctx.job_dir))
            try:
                account_id = accounts.account_for(line.get('pcn'))
                booked = client.execute_kw(LINE, 'eisledger_book_counterpart', [[line['id']], account_id],
                                           {'label': line.get('payment_ref') or None})
            except LeafUnmapped as error:
                booked = {'status': 'unresolved', 'reason': str(error)}
            except RuntimeError as error:
                booked = {'status': 'error', 'reason': str(error)[:300]}
            row['booked'] = booked
            if booked.get('status') == 'booked_counterpart' and _reconciled(client, line['id']):
                row['status'] = f'booked_{nature}'
                observations.append(Observation(STORY, 'review', item,
                    f'Booked by Odoo as {NATURE_WORDS[nature]} on PCN account {line.get("pcn")}; no invoice is involved.', where))
            else:
                row.update(status='blocked', reason=booked.get('reason') or booked.get('status'))
                observations.append(Observation(STORY, 'review', item,
                    f'This bank line is {NATURE_WORDS[nature]} for PCN account {line.get("pcn")}, but Odoo did not book it '
                    f'({row["reason"]}); it is left unmatched.', where))
            continue
        if nature == 'unknown':
            row['status'] = 'unmatched_unknown'
            observations.append(Observation(STORY, 'client', item, _ask_client(line, nature=nature), where))
            continue
        if line['id'] in transferred:
            row['status'] = 'reconciled_transfer'
            continue
        # 1d candidates by nature, 1e match input.
        partner, excluded, account_ids = None, [], {}
        if nature == 'invoice_payment':
            if open_items is None:
                open_items = rc.OpenItems.load(client)
            partner = rc.line_partner(client, line)
            found, excluded = rc.candidates(line, open_items, partner)
        elif nature == 'own_transfer':
            found = rc.transfer_candidates(client, line)
        else:   # salary, tax_social: open debts on their accounts
            if accounts is None:
                accounts = AccountMap(client, leaf_labels(ctx.job_dir))
            account_ids = rc.nature_accounts(client, nature, accounts.accounts())
            found = rc.liability_candidates(client, line, list(account_ids))
        question = _question_shape(found) if nature == 'invoice_payment' else ('choice' if found else None)
        match_input = {
            'task': 'bank_invoice_match' if nature == 'invoice_payment' else 'bank_line_match',
            'nature': nature,
            'instructions': INSTRUCTIONS,
            'company': {'name': (ctx.company or {}).get('name')} if ctx.company else {},
            'item': {'kind': 'bank_line', 'id': line['id'], 'source': item, 'date': line.get('date'),
                     'amount': rc._text(line.get('amount')),
                     'amount_currency': rc._text(line.get('amount_currency')) if rid(line.get('foreign_currency_id')) else None,
                     'currency': rc._name(line.get('foreign_currency_id')) or rc._name(line.get('currency_id')),
                     'label': line.get('payment_ref') or '', 'counterparty': line.get('partner_name') or None,
                     'iban': line.get('account_number') or None, 'journal': rc._name(line.get('journal_id'))},
            'rule_outcome': rule,
            'partner': partner,
            'candidates': {c['key']: {k: v for k, v in c.items() if k not in ('key',)} for c in found},
            'excluded': excluded,
            'partner_open_lines': rc.other_open_lines(client, line, partner),
            'question': question,
        }
        _write(ctx.job_dir / 'results' / 'match-input' / f'{line["id"]}.json', match_input)
        row.update(candidates=[c['key'] for c in found], question=question)
        # Gate.
        if not found:
            if nature != 'invoice_payment':
                # Only "unknown" asks the client: the debt or the other account's line is not in Odoo yet.
                row['status'] = f'unmatched_no_open_{nature}'
                observations.append(Observation(STORY, 'review', item,
                    f'This bank line is {NATURE_WORDS[nature]}, but Odoo holds no open {NATURE_COUNTERPART[nature]} '
                    'it could settle; it is left unmatched.', where))
                continue
            # The label names an invoice that is still a draft (post books drafts only):
            # nothing to ask the client; Odoo matches it once the draft is posted.
            if drafts is None:
                drafts = rc.draft_invoices(client)
            named = rc.drafts_named(line, drafts)
            if named:
                row.update(status='unmatched_invoice_draft', drafts=[m['id'] for m in named])
                observations.append(Observation(STORY, 'info', item,
                    'This bank line names invoice ' + ', '.join(str(m['ref']) for m in named)
                    + ', which is still a draft awaiting review; it is matched once that invoice is posted.',
                    where))
                continue
            row['status'] = 'unmatched_no_candidates'
            observations.append(Observation(STORY, 'client', item, _ask_client(line), where))
            continue
        if len(found) > rc.MAX_CANDIDATES:
            row['status'] = 'unmatched_too_many_candidates'
            observations.append(Observation(STORY, 'review', item,
                f'{len(found)} open {NATURE_COUNTERPART[nature]}s could match this bank line; too many to choose from.', where))
            continue
        if jev is None:
            row.update(status='unmatched_jev_unavailable', reason=jev_missing)
            observations.append(Observation(STORY, 'review', item,
                f'Possible {NATURE_COUNTERPART[nature]}s were found (' + _refs(found) + ') but automatic selection is not configured '
                f'({jev_missing}); the bank line is left unmatched.', where))
            continue
        # 2a/2b one Jev request.
        questions = _questions(found, question, nature)
        state = {k: v for k, v in match_input.items() if k != 'question'}
        try:
            answer = jev.ask(state, questions)
        except JevError as error:
            row.update(status='jev_error', reason=str(error))
            observations.append(Observation(STORY, 'review', item,
                f'Automatic selection failed ({error}); the bank line is left unmatched.', where))
            continue
        selected, verdict = _selected(found, question, answer['answers'])
        row['jev'] = {'model': answer['model'], 'answers': answer['answers'], 'usage': answer['usage'],
                      'verdict': verdict, 'selected': [c['key'] for c in selected]}
        _write(ctx.job_dir / 'results' / 'match-output' / f'{line["id"]}.json', row['jev'])
        if not selected:
            row['status'] = f'unmatched_jev_{verdict.lower()}'
            observations.append(Observation(STORY, 'client', item, _ask_client(line, found, verdict, nature), where))
            continue
        # 2c apply together, 2d read back.
        try:
            if nature == 'own_transfer':
                applied = client.execute_kw(LINE, 'eisledger_reconcile_transfer', [[line['id']], selected[0]['line_id']])
            elif nature == 'invoice_payment':
                applied = client.execute_kw(LINE, 'eisledger_reconcile_selected',
                                            [[line['id']], [i for c in selected for i in c['item_ids']]])
            else:
                applied = client.execute_kw(LINE, 'eisledger_reconcile_selected',
                                            [[line['id']], [i for c in selected for i in c['item_ids']]],
                                            {'account_ids': sorted(account_ids)})
        except RuntimeError as error:
            applied = {'status': 'error', 'reason': str(error)[:300]}
        row['applied'] = applied
        if _reconciled(client, line['id']):
            row['status'] = 'partially_reconciled_jev' if applied.get('partial') else 'reconciled_jev'
            if nature == 'own_transfer':
                transferred.add(selected[0]['line_id'])
            observations.append(Observation(STORY, 'info', item,
                f'Bank line matched to {NATURE_COUNTERPART[nature]} ' + _refs(selected)
                + (' (invoice still partly open).' if applied.get('partial') else '.'), where))
            continue
        row.update(status='blocked', reason=applied.get('reason') or applied.get('status'))
        observations.append(Observation(STORY, 'review', item,
            f'{NATURE_COUNTERPART[nature].capitalize()} {_refs(selected)} was selected for this bank line but Odoo did not reconcile it '
            f'({row["reason"]}).', where))
    detail = {'lines': rows, 'jev': 'available' if jev is not None else f'unavailable: {jev_missing}'}
    if rules_failed and not rules_ran:
        return StoryOutcome('blocked', observations,
                            reason='Odoo\'s automatic matching did not run (eisledger_bank_reconcile missing or refused)',
                            detail=detail)
    return StoryOutcome('passes', observations, detail=detail)


# ---------------------------------------------------------------- lines

def _job_lines(ctx: StoryContext) -> list[dict]:
    """This job's statement lines: post's import keys start with the source's SHA-256."""
    out = []
    for name, result in ctx.results('bank_statement').items():
        attachment = result.get('attachment') or name
        source = source_identity(ctx, attachment, result.get('work') or {})
        found = ctx.client.execute_kw(LINE, 'search_read',
            [[('eisledger_import_key', '=like', f'{source}:%')]], {'fields': rc.LINE_FIELDS, 'order': 'id'})
        read = {(str(page.get('page')), str(index)): entry
                for page in (result.get('work') or {}).get('pages') or [] if isinstance(page, dict)
                for index, entry in enumerate(page.get('lines') or [], start=1) if isinstance(entry, dict)}
        for line in found:
            key = str(line.get('eisledger_import_key') or '')
            where = key[len(source) + 1:].split(':')   # ['p1', 'l3']
            entry = read.get((where[0][1:], where[1][1:])) if len(where) == 2 else None
            line = dict(line, nature=(entry or {}).get('nature'), pcn=(entry or {}).get('pcn'))
            if line['nature'] in BANK_LEAF_NATURES and not line['pcn']:
                line['nature'] = 'unknown'   # "pcn_cannot": no account could be chosen; the client is asked
            label = (f'{attachment} p.{where[0][1:]} line {where[1][1:]}'
                     if len(where) == 2 and where[0][:1] == 'p' and where[1][:1] == 'l' else attachment)
            out.append(dict(line, item=label))
    return out


def _reconciled(client, line_id: int) -> bool:
    rows = client.execute_kw(LINE, 'read', [[line_id], ['is_reconciled']], {})
    return bool(rows and rows[0].get('is_reconciled'))


# ---------------------------------------------------------------- questions

def _question_shape(found: list[dict]) -> str | None:
    """yes_no when the label names several distinct candidate invoices, else choice."""
    if not found:
        return None
    named = {c['invoice'] for c in found if rc.referenced(c)}
    return 'yes_no' if len(named) >= 2 else 'choice'


def _describe(candidate: dict) -> str:
    return json.dumps({k: candidate.get(k) for k in ('invoice', 'partner', 'move_type', 'invoice_date',
                       'date_maturity', 'residual', 'currency', 'reasons')}, ensure_ascii=False)


def _questions(found: list[dict], shape: str, nature: str = 'invoice_payment') -> dict:
    if nature != 'invoice_payment':
        instructions = NATURE_INSTRUCTIONS.format(what=NATURE_WORDS[nature], counterpart=NATURE_COUNTERPART[nature])
        return {'match': choice_question(instructions, {c['key']: _describe(c) for c in found})}
    if shape == 'yes_no':
        return {c['key']: boolean_question(YES_NO_INSTRUCTIONS.format(key=c['key'], invoice=c['invoice']),
                                           'This movement settles (part of) this invoice',
                                           'This movement does not settle this invoice')
                for c in found}
    return {'match': choice_question(CHOICE_INSTRUCTIONS, {c['key']: _describe(c) for c in found})}


def _selected(found: list[dict], shape: str, answers: dict) -> tuple[list[dict], str]:
    """(candidates to apply, verdict). verdict: SELECTED · NONE · AMBIGUOUS."""
    if shape == 'yes_no':
        yes = [c for c in found if answers[c['key']]['probability'] >= YES_AT]
        unsure = [c for c in found if NO_AT < answers[c['key']]['probability'] < YES_AT]
        if unsure:
            return [], 'AMBIGUOUS'
        return (yes, 'SELECTED') if yes else ([], 'NONE')
    choice = answers['match']['choice']
    if choice in ('NONE', 'AMBIGUOUS'):
        return [], choice
    by_key = {c['key']: c for c in found}
    if choice not in by_key:   # validate() already rejects this; keep the guard local too
        raise JevError('choice is not one of the listed candidates')
    if answers['match']['confidence'] < YES_AT:   # the same bar as a yes
        return [], 'AMBIGUOUS'
    return [by_key[choice]], 'SELECTED'


# ---------------------------------------------------------------- words

def _refs(candidates: list[dict]) -> str:
    return ', '.join(str(c.get('invoice') or c.get('name') or c['move_id']) for c in candidates)


def _ask_client(line: dict, found: list[dict] | None = None, verdict: str = 'NONE',
                nature: str = 'invoice_payment') -> str:
    currency = rc._name(line.get('foreign_currency_id')) or rc._name(line.get('currency_id')) or ''
    amount = rc._text(line.get('amount_currency') if rid(line.get('foreign_currency_id')) else line.get('amount'))
    text = (f'Your bank statement shows a movement on {line.get("date")} of {amount} {currency} '
            f'with the label "{line.get("payment_ref") or ""}". ')
    if nature != 'invoice_payment':   # no invoice wording unless the line pays an invoice
        if found and verdict == 'AMBIGUOUS':
            return text + f'Which {NATURE_COUNTERPART[nature]} does it settle (possibly {_refs(found)})?'
        return text + 'What is this movement for?'
    if found and verdict == 'AMBIGUOUS':
        return text + f'Which invoice or invoices does it settle (possibly {_refs(found)})? Please send the invoice number.'
    return text + 'Which invoice does it pay? Please send the invoice or its number.'


def _write(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, default=str) + '\n', encoding='utf-8')
