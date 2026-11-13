"""Results format: the shape of results/<attachment>.json, company.json and reply.json.

Structural validation only (types, enums, required fields, decimal strings, dates,
file + page citations). The rules that need the job's lists (PCN leaves, TAXES,
POSTED, CONTRACTS, INPUT_CODES, page counts) are in check.py. Every function
returns plain messages, one per problem, worded for the session to fix.

results/<attachment>.json
  {"attachment", "kind": invoice|bank_statement|payroll|other, "work": {...},
   "observations": [{"audience": client|info|review, "item", "text", "source": "file p.N"}]}
results/company.json
  {"facts": {"name"|"rcs"|"vat"|"vat_regime"|"fiscal_year"|"managers"|"company_size":
       {"value", "evidence": "<STATEC filing id>" | "<file> p.N"}},
   "cannot": {fact: {"reason", "looked": [where]}},
   "conflicts": [{"fact", "values": [{"value", "evidence"}, ...]}],
   "observations": [...]}
results/reply.json
  {"language": en|fr|de|lb, "subject", "body"}
"""
from __future__ import annotations

import re
from datetime import date
from typing import Any

from .story import RESULT_KINDS

AUDIENCES = ('client', 'info', 'review')
DIRECTIONS = ('purchase', 'sale')
OTHER_REASONS = ('irrelevant', 'duplicate', 'unreadable')
# What a bank statement line is. Only invoice_payment is matched to an invoice; a fee or
# interest line is booked whole on its PCN leaf; unknown is asked to the client.
BANK_NATURES = ('invoice_payment', 'bank_fee', 'interest', 'salary', 'tax_social', 'own_transfer', 'unknown')
BANK_LEAF_NATURES = ('bank_fee', 'interest')
REPLY_LANGUAGES = ('en', 'fr', 'de', 'lb')
# The facts the company story establishes. vat_regime is the VAT filing regime
# (res.company.l10n_lu_vat_filing_regime); fiscal year and size feed close.
COMPANY_FACTS = ('name', 'rcs', 'vat', 'vat_regime', 'fiscal_year', 'managers', 'company_size')
VAT_REGIMES = ('annual', 'quarterly', 'monthly')
# "hours" stands for the contract's hours as printed: hours_per_month, hours_per_week or both.
NEW_PERSON_FIELDS = ('name', 'date_start', 'hours', 'wage', 'scheme', 'minimum_wage_status')
HOURS_FIELDS = ('hours_per_month', 'hours_per_week')
# What a later document may state of a person whose contract is still a draft (CONTRACTS status draft).
DRAFT_FACTS = ('date_start', 'wage', *HOURS_FIELDS, 'scheme', 'minimum_wage_status', 'ccss_matricule', 'tax_card')
# A client observation names its subject ("about") and the fact asked, so the same question
# written by several files can be told apart from a different one.
CLIENT_FACTS = ('name', 'date_start', 'hours', 'wage', 'scheme', 'minimum_wage_status', 'tax_card', 'ccss_number',
                'absence', 'paid_hours', 'input', 'contract_change', 'month', 'document', 'amount', 'tax', 'other')
# hr_contract.py lu_employment_scheme: a scheme outside this list would have to be guessed.
SCHEMES = ('standard', 'apprentice', 'student_holiday', 'student_term', 'occasional', 'pensioner', 'foreign_exempt')
# The six lines one finished payslip writes into the books (res_company.py lu_*_account_id);
# every payroll result names a PCN leaf for each, as an invoice line does.
PAYROLL_ACCOUNT_KINDS = ('gross_salary_expense', 'employer_contribution_expense', 'net_salary_payable',
                         'wage_withholding_payable', 'social_security_payable', 'benefit_clearing')
MONTHLY_KEYS = ('paid_hours', 'absences', 'inputs', 'contract_change')
# An employer notice (accident-insurance factor, Mutualité des employeurs class): who issued it.
NOTICE_AUTHORITIES = ('aaa', 'mutualite', 'ccss')
# A value may also cite the mail body (it is context for every attachment), as page 1.
MAIL_SOURCE = 'mail'

DECIMAL = re.compile(r'-?\d+(\.\d+)?')
SOURCE_TEXT = re.compile(r'^(?P<file>.+?)\s+p\.?\s*(?P<page>\d+)$')


def is_decimal(value: Any) -> bool:
    """A decimal string: digits, optional sign and point; no thousands separator or currency."""
    return isinstance(value, str) and DECIMAL.fullmatch(value) is not None


def iso_date(value: Any) -> date | None:
    if not isinstance(value, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def _text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def parse_source(value: Any) -> tuple[str, int] | None:
    """{"file", "page"} or "file p.N" → (file, page)."""
    if isinstance(value, dict):
        file, page = value.get('file'), value.get('page')
        if _text(file) and isinstance(page, int) and not isinstance(page, bool):
            return file, page
        return None
    if isinstance(value, str):
        match = SOURCE_TEXT.match(value.strip())
        if match:
            return match['file'], int(match['page'])
    return None


class Collector:
    """Gathers messages and every (where, file, page) citation for check.py to verify."""

    def __init__(self) -> None:
        self.problems: list[str] = []
        self.citations: list[tuple[str, str, int]] = []

    def fail(self, message: str) -> None:
        self.problems.append(message)

    def cite(self, where: str, value: Any) -> None:
        parsed = parse_source(value)
        if parsed is None:
            self.fail(f'{where}: source must be {{"file", "page"}} (or "file p.N"), got {value!r}')
        else:
            self.citations.append((where, *parsed))

    def decimal(self, where: str, value: Any) -> None:
        if not is_decimal(value):
            self.fail(f'{where}: {value!r} is not a decimal string as printed (digits, optional - and .; no thousands separator, no currency)')

    def date(self, where: str, value: Any) -> date | None:
        parsed = iso_date(value)
        if parsed is None:
            self.fail(f'{where}: {value!r} is not a date YYYY-MM-DD')
        return parsed

    def text(self, where: str, value: Any) -> None:
        if not _text(value):
            self.fail(f'{where}: missing')


def validate_observations(c: Collector, observations: Any, *, require_source: bool = True,
                          subject: bool = False) -> None:
    if not isinstance(observations, list):
        c.fail('observations: must be a list')
        return
    for i, obs in enumerate(observations):
        where = f'observations[{i}]'
        if not isinstance(obs, dict):
            c.fail(f'{where}: must be an object')
            continue
        if obs.get('audience') not in AUDIENCES:
            c.fail(f'{where}.audience: {obs.get("audience")!r} is not one of {", ".join(AUDIENCES)}')
        c.text(f'{where}.item', obs.get('item'))
        c.text(f'{where}.text', obs.get('text'))
        if require_source or obs.get('source'):
            c.cite(f'{where}.source', obs.get('source'))
        if subject and obs.get('audience') == 'client':
            if not _text(obs.get('about')):
                c.fail(f'{where}.about: missing; a client observation names what it is about: the person '
                       '(name as in CONTRACTS, else the name or reference printed), else the file')
            if obs.get('fact') not in CLIENT_FACTS:
                c.fail(f'{where}.fact: {obs.get("fact")!r} is not one of {", ".join(CLIENT_FACTS)}')


def _invoice(c: Collector, work: dict[str, Any]) -> None:
    if work.get('direction') not in DIRECTIONS:
        c.fail(f'direction: {work.get("direction")!r} is not purchase or sale')
    c.text('number', work.get('number'))
    c.date('date', work.get('date'))
    partner = work.get('partner')
    if not isinstance(partner, dict) or not _text(partner.get('name')):
        c.fail('partner.name: missing')
    if not isinstance(work.get('currency'), str) or not re.fullmatch(r'[A-Z]{3}', work['currency']):
        c.fail(f'currency: {work.get("currency")!r} is not an ISO code like EUR')
    c.decimal('total', work.get('total'))
    c.cite('source', work.get('source'))
    lines = work.get('lines')
    if not isinstance(lines, list) or not lines:
        c.fail('lines: at least one line')
        return
    for i, line in enumerate(lines, start=1):
        where = f'line {i}'
        if not isinstance(line, dict):
            c.fail(f'{where}: must be an object')
            continue
        c.text(f'{where}: description', line.get('description'))
        if not isinstance(line.get('pcn'), str) or not line['pcn'].isdigit():
            c.fail(f'{where}: pcn {line.get("pcn")!r} is not a PCN code')
        if line.get('tax_id') in (None, '') or isinstance(line.get('tax_id'), bool):
            c.fail(f'{where}: tax_id missing (a tax id from TAXES)')
        c.decimal(f'{where}: amount', line.get('amount'))
        c.cite(f'{where}', line.get('source'))


def _bank(c: Collector, work: dict[str, Any]) -> None:
    if not isinstance(work.get('currency'), str) or not re.fullmatch(r'[A-Z]{3}', work['currency']):
        c.fail(f'currency: {work.get("currency")!r} is not an ISO code like EUR')
    if 'iban' in work and not _text(work['iban']):
        c.fail('iban: empty; leave it out when not printed')
    if 'account_number' in work and not _text(work['account_number']):
        c.fail('account_number: empty; leave it out when not printed')
    if _text(work.get('iban')) and 'account_number' in work:
        c.fail('account_number: only when the statement prints no IBAN')
    pages = work.get('pages')
    if not isinstance(pages, list) or not pages:
        c.fail('pages: at least one page with opening, closing and lines')
        return
    seen = set()
    for i, page in enumerate(pages):
        if not isinstance(page, dict):
            c.fail(f'pages[{i}]: must be an object')
            continue
        number = page.get('page')
        if not isinstance(number, int) or isinstance(number, bool) or number < 1:
            c.fail(f'pages[{i}].page: {number!r} is not a page number')
            continue
        where = f'page {number}'
        if number in seen:
            c.fail(f'{where}: listed twice')
        seen.add(number)
        c.decimal(f'{where}: opening', page.get('opening'))
        c.decimal(f'{where}: closing', page.get('closing'))
        lines = page.get('lines')
        if not isinstance(lines, list):
            c.fail(f'{where}: lines must be a list')
            continue
        for j, line in enumerate(lines, start=1):
            if not isinstance(line, dict):
                c.fail(f'{where} line {j}: must be an object')
                continue
            c.date(f'{where} line {j}: date', line.get('date'))
            c.decimal(f'{where} line {j}: amount', line.get('amount'))
            c.text(f'{where} line {j}: label', line.get('label'))
            nature = line.get('nature')
            if nature not in BANK_NATURES:
                c.fail(f'{where} line {j}: nature {nature!r} is not one of {", ".join(BANK_NATURES)}')
            elif nature in BANK_LEAF_NATURES and 'pcn' not in line and _text(line.get('pcn_cannot')):
                pass   # the account cannot be chosen from the evidence: the line stays open, the statement is imported
            elif nature in BANK_LEAF_NATURES and (not isinstance(line.get('pcn'), str) or not line['pcn'].isdigit()):
                c.fail(f'{where} line {j}: a {nature} line needs a pcn leaf, or "pcn_cannot": "<why no leaf can be '
                       'chosen>" with a client observation')
            elif nature not in BANK_LEAF_NATURES and 'pcn' in line:
                c.fail(f'{where} line {j}: pcn is only for bank_fee and interest lines')


def _month_bounds(month: Any) -> tuple[date, date] | None:
    if not isinstance(month, str) or not re.fullmatch(r'\d{4}-\d{2}', month):
        return None
    year, mon = int(month[:4]), int(month[5:])
    if not 1 <= mon <= 12:
        return None
    first = date(year, mon, 1)
    last = date(year + (mon == 12), mon % 12 + 1, 1).toordinal() - 1
    return first, date.fromordinal(last)


def _payroll(c: Collector, work: dict[str, Any]) -> None:
    people = work.get('people')
    bounds = _month_bounds(work.get('month'))
    notice = work.get('employer_notice')
    if notice is not None:
        if not isinstance(notice, dict):
            c.fail('employer_notice: must be an object')
            notice = None
        else:
            if notice.get('authority') not in NOTICE_AUTHORITIES:
                c.fail(f'employer_notice.authority: {notice.get("authority")!r} is not one of '
                       f'{", ".join(NOTICE_AUTHORITIES)}')
            if notice.get('accident_factor') in (None, '') and notice.get('mde_class') in (None, ''):
                c.fail('employer_notice: give accident_factor or mde_class as printed')
            if notice.get('accident_factor') not in (None, ''):
                c.decimal('employer_notice.accident_factor', notice['accident_factor'])
            if 'mde_class' in notice and not _text(str(notice.get('mde_class') or '')):
                c.fail('employer_notice.mde_class: empty; leave it out when the notice prints none')
            for key in ('issued_date', 'effective_from'):
                if notice.get(key) not in (None, ''):
                    c.date(f'employer_notice.{key}', notice[key])
            c.cite('employer_notice', notice.get('source'))
    notice_only = notice is not None and not people
    if notice_only:
        if work.get('month') not in (None, ''):
            c.fail('month: an employer notice alone states no payroll month')
        return
    if work.get('month') in (None, ''):
        # A contract or tax card sets up a person; it states no payroll month.
        if any(isinstance(p, dict) and (not (isinstance(p.get('new'), dict) or isinstance(p.get('facts'), dict))
                                        or any(p.get(k) for k in MONTHLY_KEYS))
               for p in (people if isinstance(people, list) else [])):
            c.fail('month: missing; give the month the client states on the document or in the mail. Leave it '
                   'out only when the document sets up a new person, or completes a draft one, and nothing '
                   'else (a contract start date is not a payroll month)')
    elif bounds is None:
        c.fail(f'month: {work.get("month")!r} is not YYYY-MM')
    accounts = work.get('accounts')
    if not isinstance(accounts, dict):
        c.fail('accounts: missing; give a PCN leaf for each of ' + ', '.join(PAYROLL_ACCOUNT_KINDS))
    else:
        for kind in PAYROLL_ACCOUNT_KINDS:
            if not isinstance(accounts.get(kind), str) or not accounts[kind].isdigit():
                c.fail(f'accounts.{kind}: {accounts.get(kind)!r} is not a PCN code')
        for kind in sorted(set(accounts) - set(PAYROLL_ACCOUNT_KINDS)):
            c.fail(f'accounts.{kind}: not one of the six payroll accounts')
    announced = work.get('announced', [])
    if not isinstance(announced, list):
        c.fail('announced: must be a list')
        announced = []
    for j, item in enumerate(announced, start=1):
        where = f'announced {j}'
        if not isinstance(item, dict):
            c.fail(f'{where}: must be an object')
            continue
        for key in ('about', 'when', 'what'):
            c.text(f'{where}: {key}', item.get(key))
        c.cite(where, item.get('source'))
    if not isinstance(people, list) or not people:
        c.fail('people: at least one person')
        return
    for i, person in enumerate(people, start=1):
        if not isinstance(person, dict):
            c.fail(f'person {i}: must be an object')
            continue
        known, new = person.get('employee_id'), person.get('new')
        label = (f'employee {known}' if known not in (None, '')
                 else f'new {new.get("name")}' if isinstance(new, dict) and _text(new.get('name')) else f'person {i}')
        if known not in (None, '') and new is not None:
            c.fail(f'{label}: give either employee_id (from CONTRACTS) or new, not both')
        elif known in (None, '') and new is None and not _text(person.get('reference')):
            c.fail(f'{label}: give employee_id (from CONTRACTS), new (a person with a printed name), or the '
                   'printed reference alone')
        if new is not None:
            if not isinstance(new, dict):
                c.fail(f'{label}: new must be an object')
            else:
                cannot = {**(person.get('cannot') or {}), **(new.get('cannot') or {})}
                if not _text(new.get('name')):
                    c.fail(f'{label}: name missing; only a printed name makes a new person. A person printed '
                           'by reference only: give {"reference": ...} alone, without new')
                for name in HOURS_FIELDS:
                    if new.get(name) not in (None, ''):
                        c.decimal(f'{label}: {name}', new[name])
                for name in NEW_PERSON_FIELDS:
                    if name == 'hours':
                        if (all(new.get(key) in (None, '') for key in HOURS_FIELDS)
                                and not any(_text(cannot.get(key)) for key in ('hours', *HOURS_FIELDS))):
                            c.fail(f'{label}: hours missing; give hours_per_month or hours_per_week as printed '
                                   '(both when both are printed), or cannot with the reason')
                        continue
                    value = new.get(name)
                    if name == 'name':
                        continue
                    if value in (None, ''):
                        if not _text(cannot.get(name)):
                            c.fail(f'{label}: {name} missing; give it, or cannot with the reason')
                    elif name == 'date_start':
                        c.date(f'{label}: date_start', value)
                    elif name == 'wage':
                        c.decimal(f'{label}: {name}', value)
                    elif name == 'scheme' and value not in SCHEMES:
                        c.fail(f'{label}: scheme {value!r} is not one of {", ".join(SCHEMES)}; give one, or '
                               'cannot with the reason')
                    else:
                        c.text(f'{label}: {name}', value)
                for name in ('ccss_matricule', 'tax_card'):
                    if name in new and not _text(new[name]) and not isinstance(new[name], dict):
                        c.fail(f'{label}: {name} empty; leave it out when not shown')
        if 'reference' in person and not _text(person['reference']):
            c.fail(f'{label}: reference empty; leave it out when the document prints none')
        facts = person.get('facts')
        if facts is not None:
            if not isinstance(facts, dict) or not facts:
                c.fail(f'{label}: facts must be an object with what this document states')
            elif new is not None:
                c.fail(f'{label}: facts are for a draft contract in CONTRACTS; a new person states them under new')
            else:
                for name in sorted(set(facts) - set(DRAFT_FACTS) - {'source'}):
                    c.fail(f'{label}: facts.{name} is not one of {", ".join(DRAFT_FACTS)}')
                for name in DRAFT_FACTS:
                    value = facts.get(name)
                    if name not in facts:
                        continue
                    if value in (None, ''):
                        c.fail(f'{label}: facts.{name} empty; leave out what the document does not state')
                    elif name == 'date_start':
                        c.date(f'{label}: facts.date_start', value)
                    elif name in ('wage', *HOURS_FIELDS):
                        c.decimal(f'{label}: facts.{name}', value)
                    elif name == 'scheme' and value not in SCHEMES:
                        c.fail(f'{label}: facts.scheme {value!r} is not one of {", ".join(SCHEMES)}')
                c.cite(f'{label}: facts', facts.get('source') or person.get('source'))
        if 'paid_hours' in person:
            c.decimal(f'{label}: paid_hours', person['paid_hours'])
        absences = person.get('absences', [])
        if not isinstance(absences, list):
            c.fail(f'{label}: absences must be a list')
            absences = []
        for j, absence in enumerate(absences, start=1):
            where = f'{label} absence {j}'
            if not isinstance(absence, dict):
                c.fail(f'{where}: must be an object')
                continue
            c.text(f'{where}: kind', absence.get('kind'))
            first = c.date(f'{where}: first_day', absence.get('first_day'))
            last = c.date(f'{where}: last_day', absence.get('last_day'))
            if first and last and first > last:
                c.fail(f'{where}: first_day {first} is after last_day {last}')
            if bounds:
                for day in (first, last):
                    if day and not bounds[0] <= day <= bounds[1]:
                        c.fail(f'{where}: {day} is outside {work["month"]}')
            c.cite(where, absence.get('source'))
        if absences and 'paid_hours' not in person:
            c.fail(f'{label}: paid_hours missing; give them when there is any absence')
        inputs = person.get('inputs', [])
        if not isinstance(inputs, list):
            c.fail(f'{label}: inputs must be a list')
            inputs = []
        for j, item in enumerate(inputs, start=1):
            where = f'{label} input {j}'
            if not isinstance(item, dict):
                c.fail(f'{where}: must be an object')
                continue
            c.text(f'{where}: code', item.get('code'))
            if 'hours' not in item and 'amount' not in item:
                c.fail(f'{where}: hours or an amount as printed')
            for key in ('hours', 'amount'):
                if key in item:
                    c.decimal(f'{where}: {key}', item[key])
            c.cite(where, item.get('source'))
        change = person.get('contract_change')
        if change is not None:
            if not isinstance(change, dict):
                c.fail(f'{label}: contract_change must be an object')
            else:
                given = [k for k in ('date_start', 'date_end', 'renewal_date') if k in change]
                if not given:
                    c.fail(f'{label}: contract_change needs a start, end or renewal date')
                for key in given:
                    c.date(f'{label}: contract_change {key}', change[key])
                if 'parallel' in change and not isinstance(change['parallel'], bool):
                    c.fail(f'{label}: contract_change parallel must be true or false')
                c.cite(f'{label}: contract_change', change.get('source'))


def _other(c: Collector, work: dict[str, Any]) -> None:
    reason = work.get('reason')
    if reason not in OTHER_REASONS:
        c.fail(f'reason: {reason!r} is not one of {", ".join(OTHER_REASONS)}')
    if reason == 'duplicate' and not _text(work.get('duplicate_of')):
        c.fail('duplicate_of: a duplicate names its POSTED match')


KIND_VALIDATORS = {'invoice': _invoice, 'bank_statement': _bank, 'payroll': _payroll, 'other': _other}


def validate_document(data: Any, attachment: str) -> Collector:
    """Structure of results/<attachment>.json."""
    c = Collector()
    if not isinstance(data, dict):
        c.fail('not a JSON object in the results format')
        return c
    if data.get('attachment') != attachment:
        c.fail(f'attachment: {data.get("attachment")!r} must be {attachment!r}')
    kind = data.get('kind')
    if kind not in RESULT_KINDS:
        c.fail(f'kind: {kind!r} is not one of {", ".join(RESULT_KINDS)}')
        return c
    if 'cannot' in data:
        # The paper is set aside: nothing of it is booked, the other papers go on.
        _set_aside(c, data.get('cannot'))
        observations = data.get('observations', [])
        validate_observations(c, observations, subject=True)
        if not any(isinstance(o, dict) and o.get('audience') in ('client', 'review')
                   for o in (observations if isinstance(observations, list) else [])):
            c.fail('cannot: a paper set aside needs one client or review observation saying what is missing')
        return c
    work = data.get('work')
    if not isinstance(work, dict):
        c.fail('work: must be an object')
    else:
        KIND_VALIDATORS[kind](c, work)
    validate_observations(c, data.get('observations', []), subject=True)
    return c


def _set_aside(c: Collector, cannot: Any) -> None:
    if not isinstance(cannot, dict):
        c.fail('cannot: must be an object {"reason", "looked": [...]}; it sets the whole paper aside')
        return
    c.text('cannot.reason', cannot.get('reason'))
    looked = cannot.get('looked')
    if not isinstance(looked, list) or not looked or not all(_text(item) for item in looked):
        c.fail('cannot.looked: list where you looked (file and page)')


def validate_company(data: Any) -> Collector:
    c = Collector()
    if not isinstance(data, dict):
        c.fail('not a JSON object')
        return c
    # The facts sit under "facts" (company.md), where prompt.py, company_facts.py
    # and the stories read them.
    facts = data.get('facts', {})
    cannot = data.get('cannot', {})
    conflicts = data.get('conflicts', [])
    if not isinstance(facts, dict):
        c.fail('facts: must be an object {fact: {"value", "evidence"}}')
        facts = {}
    stray = sorted(fact for fact in COMPANY_FACTS if fact in data)
    if stray:
        c.fail(f'{", ".join(stray)}: put each fact under "facts", not at the top level')
    if not isinstance(cannot, dict):
        c.fail('cannot: must be an object {fact: {"reason", "looked"}}')
        cannot = {}
    if not isinstance(conflicts, list):
        c.fail('conflicts: must be a list')
        conflicts = []
    conflicted = set()
    for i, conflict in enumerate(conflicts):
        values = conflict.get('values') if isinstance(conflict, dict) else None
        fact = conflict.get('fact') if isinstance(conflict, dict) else None
        if fact not in COMPANY_FACTS:
            c.fail(f'conflicts[{i}].fact: {fact!r} is not one of {", ".join(COMPANY_FACTS)}')
            continue
        conflicted.add(fact)
        if not isinstance(values, list) or len(values) < 2:
            c.fail(f'conflicts {fact}: list every disagreeing value, at least two')
            continue
        for j, value in enumerate(values):
            if not isinstance(value, dict) or value.get('value') in (None, '', []):
                c.fail(f'conflicts {fact} value {j + 1}: missing value')
            else:
                _evidence(c, f'conflicts {fact} value {j + 1}', value.get('evidence'))
    for fact in COMPANY_FACTS:
        entry = facts.get(fact)
        if fact in cannot:
            why = cannot[fact]
            if not isinstance(why, dict) or not _text(why.get('reason')) or not why.get('looked'):
                c.fail(f'cannot {fact}: give the reason and where you looked')
            if entry is not None:
                c.fail(f'{fact}: both a value and cannot')
            continue
        if fact in conflicted:
            if entry is not None:
                c.fail(f'{fact}: sources disagree; list them in conflicts and choose none')
            continue
        if not isinstance(entry, dict) or entry.get('value') in (None, '', []):
            c.fail(f'{fact}: missing; give a value with evidence, list a conflict, or cannot with where you looked')
            continue
        if fact == 'vat_regime' and entry['value'] not in VAT_REGIMES:
            c.fail(f'vat_regime: {entry["value"]!r} is not one of {", ".join(VAT_REGIMES)}')
        if fact == 'managers' and not (isinstance(entry['value'], list) and all(_text(v) for v in entry['value'])):
            c.fail('managers: value must be a list of names')
        _evidence(c, fact, entry.get('evidence'))
    validate_observations(c, data.get('observations', []), require_source=False)
    return c


def _evidence(c: Collector, where: str, evidence: Any) -> None:
    """A STATEC filing id, or a file + page (which check.py verifies)."""
    if not _text(evidence) and not isinstance(evidence, dict):
        c.fail(f'{where}: evidence missing (a STATEC filing id, or file + page)')
        return
    parsed = parse_source(evidence)
    if parsed is not None:
        c.citations.append((where, *parsed))
    elif isinstance(evidence, dict):
        c.fail(f'{where}: evidence must be {{"file", "page"}} or a STATEC filing id')


def validate_reply(data: Any) -> Collector:
    c = Collector()
    if not isinstance(data, dict):
        c.fail('not a JSON object')
        return c
    if data.get('language') not in REPLY_LANGUAGES:
        c.fail(f'language: {data.get("language")!r} is not one of {", ".join(REPLY_LANGUAGES)}')
    c.text('subject', data.get('subject'))
    c.text('body', data.get('body'))
    # The question numbers behind each numbered request of the mail, and those kept out of it.
    requests, left_out = data.get('requests'), data.get('left_out')
    number = lambda value: isinstance(value, int) and not isinstance(value, bool) and value > 0  # noqa: E731
    if not isinstance(requests, list) or not all(
            isinstance(group, list) and group and all(number(n) for n in group) for group in requests):
        c.fail('requests: a list with, for each numbered request of the mail, the list of question numbers '
               'behind it, e.g. [[1,2],[3]]; [] when the mail asks nothing')
    if not isinstance(left_out, list) or not all(number(n) for n in left_out):
        c.fail('left_out: the list of question numbers kept out of the mail; [] when none')
    return c
