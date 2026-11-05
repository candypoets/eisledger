"""reconcile · code, then one Jev request per leftover line (no session).

Repair plan (FigCraft "reconcile — proposal", PROPOSAL · Repair plan):
  1b  the post story imported this job's statements with eisledger_import_key
      '<source sha256>:p<page>:l<n>' (post.py _statement); those lines are read here.
  1c  Odoo's exact-reference rules per open line: eisledger_apply_reconcile_rules
      (eisledger_bank_reconcile bank_statement_line.py:215); matched -> done.
  1d  candidates in Python, each with its reasons (pipeline/reconcile_candidates.py).
  1e  results/match-input/<line id>.json: row · rule outcome · candidates + reasons ·
      other open lines of the same partner. Everything Jev sees is in that file.
  gate 0 candidates -> no Jev call; the reply asks the client which invoice it pays.
  2a  one Jev request per remaining line (pipeline/jev.py); key on the runner only.
  2b  one invoice: choice NONE · AMBIGUOUS · id_<invoice>; a label naming several
      candidate invoices: one yes/no per candidate instead of MULTIPLE.
  2c  the selected items together -> eisledger_reconcile_selected; Odoo computes
      partial/full and every residual.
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
from ..jev import INSTRUCTIONS, Jev, JevError, boolean_question, choice_question
from ..story import Observation, StoryContext, StoryOutcome
from .post import source_identity

STORY = 'reconcile'
LINE = 'account.bank.statement.line'
# A yes/no answer counts only when Jev is clearly on one side; in between is AMBIGUOUS.
YES_AT = 0.8
NO_AT = 0.2
_FROM_ENV = object()

CHOICE_INSTRUCTIONS = (
    'Select the candidate invoice settled by this bank movement. A reference found in the label is '
    'necessary context but not sufficient: consider direction, party and dates. An equal amount alone '
    'does not identify an invoice. Answer NONE if no candidate is settled by it, AMBIGUOUS if the '
    'evidence does not establish one.')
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
    open_items = drafts = None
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
        # 1d candidates, 1e match input.
        if open_items is None:
            open_items = rc.OpenItems.load(client)
        partner = rc.line_partner(client, line)
        found, excluded = rc.candidates(line, open_items, partner)
        question = _question_shape(found)
        match_input = {
            'task': 'bank_invoice_match',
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
                    f'{LINE} {line["id"]}'))
                continue
            row['status'] = 'unmatched_no_candidates'
            observations.append(Observation(STORY, 'client', item, _ask_client(line), f'{LINE} {line["id"]}'))
            continue
        if len(found) > rc.MAX_CANDIDATES:
            row['status'] = 'unmatched_too_many_candidates'
            observations.append(Observation(STORY, 'review', item,
                f'{len(found)} open invoices could match this bank line; too many to choose from.', f'{LINE} {line["id"]}'))
            continue
        if jev is None:
            row.update(status='unmatched_jev_unavailable', reason=jev_missing)
            observations.append(Observation(STORY, 'review', item,
                'Possible invoices were found (' + _refs(found) + ') but automatic selection is not configured '
                f'({jev_missing}); the bank line is left unmatched.', f'{LINE} {line["id"]}'))
            continue
        # 2a/2b one Jev request.
        questions = _questions(found, question)
        state = {k: v for k, v in match_input.items() if k != 'question'}
        try:
            answer = jev.ask(state, questions)
        except JevError as error:
            row.update(status='jev_error', reason=str(error))
            observations.append(Observation(STORY, 'review', item,
                f'Automatic selection failed ({error}); the bank line is left unmatched.', f'{LINE} {line["id"]}'))
            continue
        selected, verdict = _selected(found, question, answer['answers'])
        row['jev'] = {'model': answer['model'], 'answers': answer['answers'], 'usage': answer['usage'],
                      'verdict': verdict, 'selected': [c['key'] for c in selected]}
        _write(ctx.job_dir / 'results' / 'match-output' / f'{line["id"]}.json', row['jev'])
        if not selected:
            row['status'] = f'unmatched_jev_{verdict.lower()}'
            observations.append(Observation(STORY, 'client', item, _ask_client(line, found, verdict), f'{LINE} {line["id"]}'))
            continue
        # 2c apply together, 2d read back.
        item_ids = [i for c in selected for i in c['item_ids']]
        try:
            applied = client.execute_kw(LINE, 'eisledger_reconcile_selected', [[line['id']], item_ids])
        except RuntimeError as error:
            applied = {'status': 'error', 'reason': str(error)[:300]}
        row['applied'] = applied
        if _reconciled(client, line['id']):
            row['status'] = 'partially_reconciled_jev' if applied.get('partial') else 'reconciled_jev'
            observations.append(Observation(STORY, 'info', item,
                'Bank line matched to invoice ' + _refs(selected) + (' (invoice still partly open).' if applied.get('partial') else '.'),
                f'{LINE} {line["id"]}'))
            continue
        row.update(status='blocked', reason=applied.get('reason') or applied.get('status'))
        observations.append(Observation(STORY, 'review', item,
            f'Invoice {_refs(selected)} was selected for this bank line but Odoo did not reconcile it '
            f'({row["reason"]}).', f'{LINE} {line["id"]}'))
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
        for line in found:
            key = str(line.get('eisledger_import_key') or '')
            where = key[len(source) + 1:].split(':')   # ['p1', 'l3']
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


def _questions(found: list[dict], shape: str) -> dict:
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
    return [by_key[choice]], 'SELECTED'


# ---------------------------------------------------------------- words

def _refs(candidates: list[dict]) -> str:
    return ', '.join(str(c.get('invoice') or c.get('name') or c['move_id']) for c in candidates)


def _ask_client(line: dict, found: list[dict] | None = None, verdict: str = 'NONE') -> str:
    currency = rc._name(line.get('foreign_currency_id')) or rc._name(line.get('currency_id')) or ''
    amount = rc._text(line.get('amount_currency') if rid(line.get('foreign_currency_id')) else line.get('amount'))
    text = (f'Your bank statement shows a movement on {line.get("date")} of {amount} {currency} '
            f'with the label "{line.get("payment_ref") or ""}". ')
    if found and verdict == 'AMBIGUOUS':
        return text + f'Which invoice or invoices does it settle (possibly {_refs(found)})? Please send the invoice number.'
    return text + 'Which invoice does it pay? Please send the invoice or its number.'


def _write(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, default=str) + '\n', encoding='utf-8')
