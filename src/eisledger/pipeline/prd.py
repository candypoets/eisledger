"""jobs/<job_id>/prd.json: one fixed template per mail (design card "prd.json · the template").

Code writes it once at job start. Afterwards only each story's status and tries
change, through the functions below. The model never edits it. Reasons for a
blocked story live in run.json, not here, so the template stays unchanged.
"""
from __future__ import annotations

import copy
import json
import os
import tempfile
from pathlib import Path
from typing import Any

from .story import STORY_IDS

PRD = 'prd.json'
PROGRESS = 'progress.json'
RUN = 'run.json'

TERMINAL = ('passes', 'blocked')
RETRYABLE = ('open', 'failed')

# "luna" / "sol" in runs name the model; the word after the dot is the effort.
MODELS = {'luna': 'gpt-5.6-luna', 'sol': 'gpt-6.1-sol'}
MODEL_STORIES = ('company', 'documents', 'reply')

TEMPLATE: list[dict[str, Any]] = [
    {'id': 'company', 'runs': 'luna · high', 'needs': [], 'max_tries': 2,
     'goal': "Know the facts this company's accounting needs.",
     'acceptance': [
         'name, RCS number, VAT number, VAT regime, fiscal year and managers each have a value '
         'and evidence (a STATEC filing id, or file + page)',
         'every disagreement between sources is listed with both values, none chosen',
         'a fact found nowhere is answered as cannot, with where you looked']},
    {'id': 'documents', 'runs': 'sol · medium', 'needs': ['company'], 'max_tries': 3,
     'goal': 'Give every attachment a result that code can post without asking anything else.',
     'acceptance': [
         'every attachment has results/<attachment>.json with a kind: invoice, bank_statement, '
         'payroll or other',
         "invoice: every line has a PCN leaf of the year's chart and a tax id from TAXES; "
         'amounts copied as printed',
         'bank_statement: every line with its sign and its nature (invoice_payment, bank_fee, interest, '
         'salary, tax_social, own_transfer or unknown); a bank_fee or interest line also has a PCN leaf; '
         'opening + lines = closing on every page',
         'payroll: a PCN leaf of the year\'s chart for each of the six payroll accounts; the month only '
         'as the client states it, none for a document that only sets up a new person',
         'payroll, per known person and month: paid hours if any absence; each absence with kind, '
         'first and last day; each input line as a code from INPUT_CODES with hours or an amount '
         'as printed; each with file + page',
         'payroll, a person not in CONTRACTS: name, start date, hours per month or per week as printed, '
         'wage, scheme, minimum-wage status, or cannot for each missing one; CCSS number and tax card '
         'when shown',
         'payroll, a contract change: start, end or renewal date with file + page',
         'other: why (irrelevant, a duplicate of a POSTED document, unreadable)',
         'check <attachment> passes for every attachment']},
    {'id': 'post', 'runs': 'code', 'needs': ['documents'], 'max_tries': 1,
     'acceptance': [
         "every invoice whose Odoo total equals the document's is confirmed in Odoo; any other is a draft "
         'with an observation',
         'every statement is imported into the bank journal of its printed account number, created when '
         'missing, or is an observation']},
    {'id': 'payroll', 'runs': 'code', 'needs': ['documents'], 'max_tries': 1,
     'acceptance': [
         'every person a payroll result names as new has an employee + contract in Odoo, or an issue',
         'an older contract overlapping a newer one is closed the day before the newer one starts',
         'every open contract of the month has a payslip computed by Odoo, done or held by a listed issue',
         'every payslip issue is an observation']},
    {'id': 'reconcile', 'runs': 'code + jev', 'needs': ['post'], 'max_tries': 1,
     'acceptance': [
         "Odoo's automatic matching ran",
         "every leftover bank line has Jev's candidate applied, is a fee or interest booked by Odoo "
         "on its leaf, or is unmatched"]},
    # after: wait until payroll has ended, passed or blocked. A payroll that cannot run
    # is reported (progress.json, the reply) and never stops the ledger's close.
    {'id': 'close', 'runs': 'odoo', 'needs': ['reconcile'], 'after': ['payroll'], 'max_tries': 1,
     'acceptance': [
         'VAT and year-end drafts regenerated for the periods concerned; every gap is an observation']},
    {'id': 'reply', 'runs': 'sol · medium', 'needs': ['*'], 'max_tries': 3,
     'goal': "Write the reply to the client's email.",
     'acceptance': [
         "language, subject and body; the whole mail written in the client's language, as few requests as possible",
         'requests: the question numbers behind each numbered request; left_out: the numbers kept out of the '
         'mail; every numbered question is in exactly one of them',
         'no figure that is not in the info lines or the numbered questions; no label, code, tool, step or '
         'internal name']},
]
assert tuple(story['id'] for story in TEMPLATE) == STORY_IDS


def _atomic_write(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, name = tempfile.mkstemp(prefix=f'.{path.name}-', dir=path.parent)
    try:
        with os.fdopen(descriptor, 'w', encoding='utf-8') as output:
            json.dump(value, output, ensure_ascii=False, indent=2)
            output.write('\n')
            output.flush()
            os.fsync(output.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def build_prd(job: dict[str, Any]) -> dict[str, Any]:
    stories = []
    for story in copy.deepcopy(TEMPLATE):
        story.update(tries=0, status='open')
        stories.append(story)
    message = job.get('message') or {}
    return {'job': job['id'], 'mail': message.get('external_message_id') or message.get('id'),
            'stories': stories}


def write_prd(job_dir: Path, job: dict[str, Any]) -> dict[str, Any]:
    """Write prd.json once; an existing prd.json (resume) is returned unchanged."""
    path = Path(job_dir) / PRD
    if path.exists():
        return load_prd(job_dir)
    prd = build_prd(job)
    _atomic_write(path, prd)
    return prd


def load_prd(job_dir: Path) -> dict[str, Any]:
    prd = json.loads((Path(job_dir) / PRD).read_text(encoding='utf-8'))
    if [story['id'] for story in prd['stories']] != list(STORY_IDS):
        raise ValueError('prd.json does not hold the seven pipeline stories')
    return prd


def save_prd(job_dir: Path, prd: dict[str, Any]) -> None:
    """Save after checking that only status and tries differ from the template."""
    for story, template in zip(prd['stories'], TEMPLATE, strict=True):
        fixed = {key: value for key, value in story.items() if key not in ('status', 'tries')}
        if fixed != template:
            raise ValueError(f'prd.json story {story["id"]} changed outside status and tries')
        if story['status'] not in ('open', 'failed', 'passes', 'blocked'):
            raise ValueError(f'Unknown story status {story["status"]!r}')
        if not isinstance(story['tries'], int) or story['tries'] < 0:
            raise ValueError('Story tries must be a non-negative integer')
    _atomic_write(Path(job_dir) / PRD, prd)


def story(prd: dict[str, Any], story_id: str) -> dict[str, Any]:
    for item in prd['stories']:
        if item['id'] == story_id:
            return item
    raise KeyError(story_id)


def set_status(prd: dict[str, Any], story_id: str, status: str) -> None:
    story(prd, story_id)['status'] = status


def add_try(prd: dict[str, Any], story_id: str) -> int:
    item = story(prd, story_id)
    item['tries'] += 1
    return item['tries']


def needs_of(prd: dict[str, Any], item: dict[str, Any]) -> list[str]:
    if item['needs'] == ['*']:
        return [other['id'] for other in prd['stories'] if other['id'] != item['id']]
    return list(item['needs'])


def blocked_needs(prd: dict[str, Any], item: dict[str, Any]) -> list[str]:
    """Needs that can no longer pass. A '*' story waits for every other story to end."""
    if item['needs'] == ['*']:
        return []
    return [need for need in item['needs'] if story(prd, need)['status'] == 'blocked']


def ready(prd: dict[str, Any], item: dict[str, Any]) -> bool:
    if item['status'] not in RETRYABLE or item['tries'] >= item['max_tries']:
        return False
    if item['needs'] == ['*']:
        return all(story(prd, need)['status'] in TERMINAL for need in needs_of(prd, item))
    if any(story(prd, other)['status'] not in TERMINAL for other in item.get('after', [])):
        return False
    return all(story(prd, need)['status'] == 'passes' for need in item['needs'])


def propagate_blocks(prd: dict[str, Any]) -> dict[str, str]:
    """Block every story that can no longer run; returns {story: reason} for new blocks.

    company blocked (its result never passed the check) → every story except reply is
    blocked; reply runs and asks the client. A checked result with facts answered cannot
    passes: those facts are client questions and the job goes on (runner._model_round).
    """
    reasons: dict[str, str] = {}
    company_blocked = story(prd, 'company')['status'] == 'blocked'
    changed = True
    while changed:
        changed = False
        for item in prd['stories']:
            if item['status'] not in RETRYABLE:
                continue
            if company_blocked and item['id'] != 'reply':
                reason = 'company blocked: a required company fact is missing'
            elif item['tries'] >= item['max_tries']:
                reason = f'no tries left ({item["tries"]} of {item["max_tries"]})'
            elif blocked_needs(prd, item):
                reason = 'needs ' + ', '.join(blocked_needs(prd, item)) + ', which is blocked'
            else:
                continue
            item['status'] = 'blocked'
            reasons[item['id']] = reason
            changed = True
    return reasons


def pick_next(prd: dict[str, Any]) -> dict[str, Any] | None:
    """The first story that is open (or failed), has every need passed, and tries left."""
    for item in prd['stories']:
        if ready(prd, item):
            return item
    return None


def finished(prd: dict[str, Any]) -> bool:
    return all(item['status'] in TERMINAL for item in prd['stories'])


def run_profile(item: dict[str, Any]) -> tuple[str, str] | None:
    """(model, effort) for a model story, from its "runs"; None for a code story."""
    words = [word.strip() for word in item['runs'].split('·')]
    if len(words) != 2 or words[0] not in MODELS:
        return None
    return MODELS[words[0]], words[1]


# progress.json · append-only, one entry per session (and per code story run).
def load_progress(job_dir: Path) -> list[dict[str, Any]]:
    path = Path(job_dir) / PROGRESS
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else []


def append_progress(job_dir: Path, entry: dict[str, Any]) -> list[dict[str, Any]]:
    entries = load_progress(job_dir)
    entries.append(entry)
    _atomic_write(Path(job_dir) / PROGRESS, entries)
    return entries


# run.json · the round counter and runner state, for resume.
def load_run(job_dir: Path) -> dict[str, Any]:
    path = Path(job_dir) / RUN
    if path.exists():
        return json.loads(path.read_text(encoding='utf-8'))
    return {'version': 1, 'round': 0, 'state': 'started', 'blocked': {}, 'locked': {},
            'crashes': {}}


def save_run(job_dir: Path, run: dict[str, Any]) -> None:
    _atomic_write(Path(job_dir) / RUN, run)
