"""payroll · code · Odoo JSON-RPC (design: FigCraft "Payroll story · proposal", sections 4-7).

From the documents results of kind payroll, per month:
  0  new people -> hr.employee + hr.contract, each fact with its file + page and SHA-256;
     a missing wage / hours / start date leaves the contract out and asks the client
  1  contracts: an older contract overlapping a newer one is closed the day before the
     newer one starts (date_end + chatter evidence); documents showing both jobs in
     parallel keep it an issue; a documented end date is written
  2  ensure_period_cases for the month (payroll_setup.py ensure_period_cases)
  3  paid hours + input lines on the case's draft payslip, each with the attachment's
     path + SHA-256 (record_period_inputs; lu_engine.py lu_evidence_reference/_sha256)
  4  prepare_maximally: Odoo computes, finalizes only when nothing blocks
  5  every case issue -> an observation (client facts -> client; others -> review)

Odoo computes every figure; this module never computes pay. Amounts and hours are passed
as the printed decimal strings. Idempotent: employees are found again by CCSS number or
name, contracts by employee + start date, input lines by payslip + code.
"""
from __future__ import annotations

import calendar
import hashlib
import re
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from ..story import Observation, StoryContext, StoryOutcome

STORY = 'payroll'
CASE = 'eisledger.lu.payroll.case'
CCSS_RE = re.compile(r'^[0-9]{13}$')
MONTH_RE = re.compile(r'^(\d{4})-(\d{2})$')
SCHEMES = ('standard', 'apprentice', 'student_holiday', 'student_term', 'occasional',
           'pensioner', 'foreign_exempt')
MINIMUM_WAGE_STATUSES = ('not_applicable', 'adult_unqualified', 'adult_qualified',
                         'youth_17_18', 'youth_15_17')
# Facts without which Odoo has no contract to compute on (hr_contract.py, lu_engine.py).
CONTRACT_FACTS = ('date_start', 'wage', 'hours_per_month')
FACT_LABELS = {'date_start': 'start date', 'wage': 'monthly wage', 'hours_per_month': 'hours per month',
               'scheme': 'employment scheme', 'minimum_wage_status': 'minimum-wage status',
               'name': 'name', 'ccss_matricule': 'social-security (CCSS) number', 'tax_card': 'tax card'}
# Client explanations for issues that hold a slip without asking anything (info audience).
EXPLAINED = {
    'unsupported_partial_period': (
        "{name}'s payslip for {month} is not computed yet: a start or end date inside the month "
        'needs the official ACD daily withholding table, which is not yet in our payroll parameters.'),
    'statutory_parameters_unconfirmed': (
        "{name}'s payslip for {month} is only a draft: the official payroll parameters for {month} "
        'are not confirmed yet, so it is not finalized, declared or paid.'),
    'concurrent_employment_aggregation': (
        "{name}'s payslip for {month} is not computed yet: two employment contracts run at the same "
        'time and need one combined calculation.'),
}
MISSING_PARAMETER = {
    'unsupported_partial_period': 'missing official parameter: ACD daily withholding table (partial-period tax scale)',
    'statutory_parameters_unconfirmed': 'missing official parameters: CCSS / ACD parameter record for the month',
}


def run(ctx: StoryContext) -> StoryOutcome:
    if ctx.client is None:
        return StoryOutcome('passes', reason='mock mode: no Odoo', detail={'months': []})
    months = _months(ctx.results('payroll'))
    if not months:
        return StoryOutcome('passes', reason='no payroll results: nothing to do', detail={'months': []})
    message_id = _source_message_id(ctx)
    if not message_id:
        return StoryOutcome('blocked', reason='the job has no source Message-ID for the payroll cases')
    payroll = _Payroll(ctx, message_id)
    try:
        for month in sorted(months):
            payroll.month(month, months[month])
    except Exception as error:  # an Odoo/transport failure: retry the story
        return StoryOutcome('failed', payroll.observations, reason=f'Odoo call failed: {error}',
                            detail={'months': payroll.done})
    if payroll.blocked:
        return StoryOutcome('blocked', payroll.observations, reason='; '.join(payroll.blocked),
                            detail={'months': payroll.done})
    if payroll.uncovered:
        return StoryOutcome('failed', payroll.observations,
                            reason='open contracts without a payslip or a listed issue: '
                                   + ', '.join(payroll.uncovered), detail={'months': payroll.done})
    return StoryOutcome('passes', payroll.observations, detail={'months': payroll.done})


# ---------------------------------------------------------------- results

def _months(results: dict[str, dict[str, Any]]) -> dict[str, list[tuple[str, dict[str, Any]]]]:
    """month -> [(attachment, person)] in result order."""
    out: dict[str, list[tuple[str, dict[str, Any]]]] = {}
    for name, result in results.items():
        work = result.get('work') or {}
        month = work.get('month')
        if not isinstance(month, str) or not _period(month):
            continue
        attachment = result.get('attachment') or name
        bucket = out.setdefault(month, [])
        for person in work.get('people') or []:
            if isinstance(person, dict):
                bucket.append((attachment, person))
    return out


def _period(month: str) -> tuple[date, date] | None:
    match = MONTH_RE.match(month)
    if not match:
        return None
    year, number = int(match[1]), int(match[2])
    if not 1 <= number <= 12:
        return None
    return date(year, number, 1), date(year, number, calendar.monthrange(year, number)[1])


def _source_message_id(ctx: StoryContext) -> str | None:
    message = ctx.job.get('message') or {}
    for value in (message.get('external_message_id'), message.get('message_id'), ctx.job.get('mail')):
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _decimal(value: Any) -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        return None
    return number if number.is_finite() else None


def _date(value: Any) -> date | None:
    try:
        return date.fromisoformat(str(value)) if value else None
    except ValueError:
        return None


def _id(value: Any) -> int | None:
    if isinstance(value, (list, tuple)) and value:
        value = value[0]
    return value if isinstance(value, int) and not isinstance(value, bool) else None


# ---------------------------------------------------------------- evidence

class _Evidence:
    """file + page -> (reference, sha256) of the stored attachment."""

    def __init__(self, ctx: StoryContext):
        self.ctx = ctx
        self.rows = list((ctx.job.get('message') or {}).get('attachments') or [])
        self.cache: dict[str, tuple[str, str] | None] = {}

    def of(self, attachment: str, source: Any = None) -> tuple[str, str] | None:
        file = attachment
        page = None
        if isinstance(source, dict):
            file = source.get('file') or attachment
            page = source.get('page')
        found = self._file(str(file))
        if found is None:
            return None
        path, digest = found
        return (f'{path} p.{page}' if page else path), digest

    def where(self, attachment: str, source: Any = None) -> str:
        if isinstance(source, dict) and source.get('page'):
            return f'{source.get("file") or attachment} p.{source["page"]}'
        return attachment

    def _file(self, name: str) -> tuple[str, str] | None:
        if name in self.cache:
            return self.cache[name]
        found = None
        root = Path(self.ctx.workspace).resolve()
        for row in self.rows:
            stored = str(row.get('stored_path') or '')
            if name in (row.get('filename'), stored, Path(stored).name) and row.get('sha256'):
                found = (stored or name, str(row['sha256']))
                break
        if found is None:
            for candidate in (root / name, Path(self.ctx.job_dir) / name):
                resolved = candidate.resolve()
                if resolved.is_file() and (resolved.is_relative_to(root)
                                           or resolved.is_relative_to(Path(self.ctx.job_dir).resolve())):
                    relative = (str(resolved.relative_to(root)) if resolved.is_relative_to(root)
                                else str(resolved))
                    found = (relative, hashlib.sha256(resolved.read_bytes()).hexdigest())
                    break
        self.cache[name] = found
        return found


# ---------------------------------------------------------------- the story

class _Payroll:
    def __init__(self, ctx: StoryContext, message_id: str):
        self.ctx = ctx
        self.client = ctx.client
        self.message_id = message_id
        self.evidence = _Evidence(ctx)
        self.observations: list[Observation] = []
        self.done: list[dict[str, Any]] = []
        self.blocked: list[str] = []
        self.uncovered: list[str] = []
        self._company: dict[str, Any] | None = None
        self._names: dict[int, str] = {}

    # ------------------------------------------------------------ helpers

    def call(self, model: str, method: str, args: list[Any], kwargs: dict[str, Any] | None = None) -> Any:
        return self.client.execute_kw(model, method, args, kwargs or {})

    def note(self, audience: str, item: str, text: str, source: str = '') -> None:
        # The same person can come from two attachments (contract and tax card): say it once.
        if any((o.audience, o.item, o.text) == (audience, item, text) for o in self.observations):
            return
        self.observations.append(Observation(STORY, audience, item, text, source))  # type: ignore[arg-type]

    def company(self) -> dict[str, Any]:
        if self._company is None:
            rows = self.call('res.company', 'search_read', [[]],
                             {'fields': ['lu_payroll_journal_id', 'resource_calendar_id'], 'limit': 1})
            company = rows[0] if rows else {}
            structures = self.call('hr.payroll.structure', 'search',
                                   [[('code', '=', 'LU_MONTHLY'), ('company_id', '=', company.get('id'))]],
                                   {'limit': 2})
            company['structure_id'] = structures[0] if len(structures) == 1 else None
            self._company = company
        return self._company

    def name(self, employee_id: int) -> str:
        if employee_id not in self._names:
            rows = self.call('hr.employee', 'read', [[employee_id], ['name']])
            self._names[employee_id] = rows[0]['name'] if rows else f'employee {employee_id}'
        return self._names[employee_id]

    def contracts(self, start: date, end: date, employee_id: int | None = None) -> list[dict[str, Any]]:
        domain: list[Any] = [('state', 'in', ['open', 'close']), ('date_start', '<=', end.isoformat()),
                             '|', ('date_end', '=', False), ('date_end', '>=', start.isoformat())]
        if employee_id is not None:
            domain.append(('employee_id', '=', employee_id))
        return self.call('hr.contract', 'search_read', [domain],
                         {'fields': ['name', 'employee_id', 'date_start', 'date_end', 'state'],
                          'order': 'employee_id, date_start, id', 'context': {'active_test': False}})

    # ------------------------------------------------------------ one month

    def month(self, month: str, people: list[tuple[str, dict[str, Any]]]) -> None:
        start, end = _period(month)  # type: ignore[misc]
        employees: dict[int, list[tuple[str, dict[str, Any]]]] = {}
        new_ids: list[int] = []
        for attachment, person in people:
            employee_id = _id(person.get('employee_id'))
            if employee_id is None and isinstance(person.get('new'), dict):
                employee_id = self.new_person(month, attachment, person)
                if employee_id is not None:
                    new_ids.append(employee_id)
            elif employee_id is None:
                self.note('review', f'{attachment} · {month}',
                          'A payroll entry names neither a known employee nor a new person; nothing was entered.',
                          attachment)
            if employee_id is not None:
                employees.setdefault(employee_id, []).append((attachment, person))
        for employee_id, entries in employees.items():
            self.contract_change(month, start, end, employee_id, entries)
        self.close_overlaps(month, start, end, employees)

        setup = self.call(CASE, 'ensure_period_cases', [start.isoformat(), end.isoformat(), self.message_id],
                          {'employee_ids': sorted(set(new_ids))})
        for issue in setup.get('issues') or []:
            employee_id = _id(issue.get('employee_id'))
            item = f'{self.name(employee_id)} · {month}' if employee_id else f'payroll {month}'
            self.note('review', item, f'{issue.get("code")}: {issue.get("detail")}',
                      f'Odoo {CASE}.ensure_period_cases')
        if not setup.get('run_id'):
            self.blocked.append(f'payroll {month}: no payroll batch could be opened')
            self.done.append({'month': month, 'cases': []})
            return
        cases = {case['employee_id']: case['case_id'] for case in setup.get('cases') or []}

        for employee_id, entries in employees.items():
            case_id = cases.get(employee_id)
            if case_id is None:
                continue
            self.inputs(month, case_id, employee_id, entries)

        prepared = self.call(CASE, 'prepare_maximally', [sorted(cases.values())]) if cases else {'cases': []}
        by_case = {row.get('case_id'): row for row in prepared.get('cases') or []}
        employee_of = {case_id: employee_id for employee_id, case_id in cases.items()}
        tax_cards = {employee_id for employee_id, entries in employees.items()
                     if any((person.get('new') or {}).get('tax_card') for _a, person in entries)}
        rows = []
        for case_id, row in sorted(by_case.items(), key=lambda item: item[0] or 0):
            employee_id = employee_of.get(case_id)
            rows.append(self.outcome(month, employee_id, row, employee_id in tax_cards))
        self.done.append({'month': month, 'cases': rows})

        held = {row['employee_id'] for row in rows if row['payslip_id'] or row['issues']}
        for contract in self.contracts(start, end):
            employee_id = _id(contract.get('employee_id'))
            if employee_id not in held:
                label = f'{self.name(employee_id)} · {month}' if employee_id else f'contract {contract["id"]}'
                if label not in self.uncovered:
                    self.uncovered.append(label)
                    self.note('review', label, 'This open contract has no payslip and no listed issue for the month.',
                              f'Odoo hr.contract {contract["id"]}')

    # ------------------------------------------------------------ new people

    def new_person(self, month: str, attachment: str, person: dict[str, Any]) -> int | None:
        new = person['new']
        cannot = new.get('cannot') if isinstance(new.get('cannot'), dict) else {}
        source = person.get('source') or new.get('source') or {'file': attachment}
        where = self.evidence.where(attachment, source)
        evidence = self.evidence.of(attachment, source)
        name = str(new.get('name') or '').strip()
        item = f'{name or "new person"} · {month}'
        if not name:
            self.note('client', item, 'Please send the full name of the new employee shown in this payroll '
                      'document' + (f' ({cannot["name"]})' if cannot.get('name') else '') + '.', where)
            return None
        if evidence is None:
            self.note('review', item, f'The attachment {attachment} is not in the workspace; the new employee '
                      'was not created without its evidence.', where)
            return None
        reference, digest = evidence
        ccss = str(new.get('ccss_matricule') or '').strip()
        if ccss and not CCSS_RE.fullmatch(ccss):
            self.note('review', item, f'The social-security number {ccss!r} is not 13 digits; it was not entered.',
                      where)
            ccss = ''

        employee_id = self.find_employee(name, ccss, item, where)
        if employee_id is False:
            return None
        if employee_id is None:
            values: dict[str, Any] = {'name': name, 'lu_identity_evidence_reference': reference,
                                      'lu_identity_evidence_sha256': digest}
            if ccss:
                values['lu_ccss_matricule'] = ccss
            employee_id = self.call('hr.employee', 'create', [values])
            self.note('info', item, f'{name} was added as a new employee from the payroll documents.', where)
        elif ccss:
            current = self.call('hr.employee', 'read', [[employee_id], ['lu_ccss_matricule']])
            if current and not current[0].get('lu_ccss_matricule'):
                self.call('hr.employee', 'write', [[employee_id], {'lu_ccss_matricule': ccss}])
        self._names[employee_id] = name
        # No CCSS number: Odoo's employee_ccss_matricule_missing issue asks (only DECSAL waits).
        self.new_contract(item, employee_id, new, cannot, reference, digest, where)
        return employee_id

    def find_employee(self, name: str, ccss: str, item: str, where: str) -> int | None | bool:
        """The existing employee id, None for none, False when ambiguous."""
        context = {'context': {'active_test': False}}
        if ccss:
            ids = self.call('hr.employee', 'search', [[('lu_ccss_matricule', '=', ccss)]], dict(context, limit=2))
            if len(ids) == 1:
                return ids[0]
        ids = self.call('hr.employee', 'search', [[('name', '=', name)]], dict(context, limit=2))
        if len(ids) > 1:
            self.note('review', item, f'Odoo has more than one employee named {name}; none was chosen and '
                      'no new employee or contract was entered.', where)
            return False
        return ids[0] if ids else None

    def new_contract(self, item: str, employee_id: int, new: dict[str, Any], cannot: dict[str, Any],
                     reference: str, digest: str, where: str) -> int | None:
        name = self._names.get(employee_id, item)
        missing = [fact for fact in CONTRACT_FACTS if new.get(fact) in (None, '')]
        date_start = _date(new.get('date_start'))
        wage, hours = _decimal(new.get('wage')), _decimal(new.get('hours_per_month'))
        if 'date_start' not in missing and date_start is None:
            missing.append('date_start')
        if 'wage' not in missing and (wage is None or wage <= 0):
            missing.append('wage')
        if 'hours_per_month' not in missing and (hours is None or hours <= 0):
            missing.append('hours_per_month')
        if missing:
            asked = ', '.join(FACT_LABELS[fact] + (f' ({cannot[fact]})' if cannot.get(fact) else '')
                              for fact in missing)
            self.note('client', item, f'To prepare the payslip of {name}, please send the employment contract '
                      f'showing the {asked}.', where)
            return None
        existing = self.call('hr.contract', 'search_read',
                             [[('employee_id', '=', employee_id), ('date_start', '=', date_start.isoformat())]],
                             {'fields': ['id'], 'limit': 1, 'context': {'active_test': False}})
        if existing:
            return existing[0]['id']
        company = self.company()
        if not company.get('structure_id') or not _id(company.get('lu_payroll_journal_id')):
            self.note('review', item, 'The company has no single LU_MONTHLY payroll structure or no payroll '
                      'journal; the contract was not created.', 'Odoo res.company')
            return None
        scheme = new.get('scheme') or 'standard'
        if scheme not in SCHEMES:
            self.note('review', item, f'The employment scheme {scheme!r} is not a Luxembourg scheme in Odoo; the '
                      'contract was entered as standard.', where)
            scheme = 'standard'
        if not new.get('scheme'):
            self.note('client', item, f'Please confirm the employment scheme of {name} (standard, apprentice, '
                      'student, occasional, pensioner).', where)
        status = new.get('minimum_wage_status')
        values: dict[str, Any] = {
            'name': f'{name} · from {date_start.isoformat()}', 'employee_id': employee_id,
            'date_start': date_start.isoformat(), 'wage': str(new['wage']).strip(),
            'lu_standard_monthly_hours': str(new['hours_per_month']).strip(), 'state': 'open',
            'struct_id': company['structure_id'], 'journal_id': _id(company.get('lu_payroll_journal_id')),
            'lu_employment_scheme': scheme,
            'lu_payroll_evidence_reference': reference, 'lu_payroll_evidence_sha256': digest,
        }
        if _id(company.get('resource_calendar_id')):
            values['resource_calendar_id'] = _id(company['resource_calendar_id'])
        if status in MINIMUM_WAGE_STATUSES:
            values.update(lu_minimum_wage_status=status, lu_minimum_wage_status_confirmed=True)
        else:
            # Unknown status: Odoo computes a draft and its blocking issue asks the client.
            values['lu_minimum_wage_status'] = 'unknown'
        contract_id = self.call('hr.contract', 'create', [values])
        self.call('hr.contract', 'message_post', [[contract_id]],
                  {'body': f'Created by the payroll story from {reference} (SHA-256 {digest}).'})
        self.note('info', item, f'An employment contract for {name} from {date_start.isoformat()} was entered '
                  'from the payroll documents.', where)
        return contract_id

    # ------------------------------------------------------------ contracts

    def contract_change(self, month: str, start: date, end: date, employee_id: int,
                        entries: list[tuple[str, dict[str, Any]]]) -> None:
        for attachment, person in entries:
            change = person.get('contract_change')
            if not isinstance(change, dict) or person.get('new'):
                continue
            item = f'{self.name(employee_id)} · {month}'
            where = self.evidence.where(attachment, change.get('source'))
            evidence = self.evidence.of(attachment, change.get('source'))
            contracts = self.contracts(start, end, employee_id)
            date_end = _date(change.get('date_end'))
            if date_end and contracts:
                contract = contracts[-1]
                current = _date(contract.get('date_end'))
                if current == date_end:
                    pass
                elif current is not None:
                    self.note('review', item, f'The documents give the contract end {date_end.isoformat()}, Odoo '
                              f'has {current.isoformat()}; Odoo was not changed.', where)
                elif date_end < _date(contract['date_start']):
                    self.note('review', item, f'The documented end {date_end.isoformat()} is before the contract '
                              'start; Odoo was not changed.', where)
                else:
                    self.close(contract['id'], date_end, evidence, where)
                    self.note('info', item, f'The contract of {self.name(employee_id)} now ends on '
                              f'{date_end.isoformat()}, as the documents show.', where)
            renewal = _date(change.get('renewal_date')) or _date(change.get('date_start'))
            if renewal and not any(_date(c['date_start']) == renewal for c in contracts):
                self.note('client', item, f'The documents show a new contract or renewal for '
                          f'{self.name(employee_id)} from {renewal.isoformat()}; please send that contract '
                          '(wage and hours) so it can be entered.', where)

    def close_overlaps(self, month: str, start: date, end: date,
                       employees: dict[int, list[tuple[str, dict[str, Any]]]]) -> None:
        by_employee: dict[int, list[dict[str, Any]]] = {}
        for contract in self.contracts(start, end):
            employee_id = _id(contract.get('employee_id'))
            if employee_id is not None:
                by_employee.setdefault(employee_id, []).append(contract)
        for employee_id, contracts in by_employee.items():
            if len(contracts) < 2:
                continue
            item = f'{self.name(employee_id)} · {month}'
            entries = employees.get(employee_id, [])
            changes = [(a, p['contract_change']) for a, p in entries if isinstance(p.get('contract_change'), dict)]
            parallel = [(a, c) for a, c in changes if c.get('parallel') is True]
            ordered = sorted(contracts, key=lambda c: (c['date_start'], c['id']))
            newest = ordered[-1]
            newest_start = _date(newest['date_start'])
            for older in ordered[:-1]:
                older_end = _date(older.get('date_end'))
                if older_end is not None and older_end < newest_start:
                    continue   # sequential already
                if parallel:
                    attachment, change = parallel[0]
                    self.note('review', item, f'The documents show two jobs running in parallel (contracts '
                              f'{older["id"]} and {newest["id"]}); both stay open and the payslip waits for a '
                              'combined calculation, which the Luxembourg engine does not support yet.',
                              self.evidence.where(attachment, change.get('source')))
                    continue
                close_on = newest_start - timedelta(days=1)
                if close_on < _date(older['date_start']):
                    self.note('review', item, f'Contracts {older["id"]} and {newest["id"]} start on the same day; '
                              'neither was closed.', f'Odoo hr.contract {older["id"]}, {newest["id"]}')
                    continue
                if changes:
                    attachment, change = changes[0]
                    where = self.evidence.where(attachment, change.get('source'))
                    evidence = self.evidence.of(attachment, change.get('source'))
                else:
                    where = f'Odoo hr.contract {newest["id"]} from {newest_start.isoformat()}'
                    evidence = None
                self.close(older['id'], close_on, evidence, where,
                           because=f'the newer contract {newest["id"]} starts on {newest_start.isoformat()}')
                self.note('info', item, f'The older contract of {self.name(employee_id)} '
                          f'("{older.get("name")}", from {older["date_start"]}) was closed on {close_on.isoformat()}, '
                          f'the day before the newer contract starts on {newest_start.isoformat()}.', where)

    def close(self, contract_id: int, date_end: date, evidence: tuple[str, str] | None, where: str,
              because: str = '') -> None:
        self.call('hr.contract', 'write', [[contract_id], {'date_end': date_end.isoformat()}])
        cited = f'{evidence[0]} (SHA-256 {evidence[1]})' if evidence else where
        reason = f' because {because}' if because else ''
        self.call('hr.contract', 'message_post', [[contract_id]],
                  {'body': f'End date {date_end.isoformat()} set by the payroll story{reason}; evidence: {cited}.'})

    # ------------------------------------------------------------ inputs

    def inputs(self, month: str, case_id: int, employee_id: int, entries: list[tuple[str, dict[str, Any]]]) -> None:
        item = f'{self.name(employee_id)} · {month}'
        paid_hours = None
        lines: list[dict[str, Any]] = []
        codes: dict[str, str] = {}
        duplicates: set[str] = set()
        for attachment, person in entries:
            if person.get('paid_hours') not in (None, ''):
                if paid_hours is not None and str(person['paid_hours']).strip() != paid_hours:
                    self.note('review', item, 'Two documents give different paid hours for the month; none was '
                              'entered.', attachment)
                    paid_hours = ''
                elif paid_hours != '':
                    paid_hours = str(person['paid_hours']).strip()
            for entry in person.get('inputs') or []:
                if not isinstance(entry, dict):
                    continue
                code = entry.get('code')
                where = self.evidence.where(attachment, entry.get('source'))
                if code in codes:
                    duplicates.add(code)
                    self.note('review', item, f'{code} is given twice ({codes[code]} and {where}); a payslip holds '
                              'one line per code, so neither was entered.', where)
                    continue
                codes[code] = where
                evidence = self.evidence.of(attachment, entry.get('source'))
                line = {'code': code, 'name': entry.get('description') or code,
                        'amount': entry.get('amount'), 'hours': entry.get('hours'),
                        'evidence_reference': evidence[0] if evidence else where,
                        'evidence_sha256': evidence[1] if evidence else False}
                if evidence is None:
                    self.note('review', item, f'The source of {code} is not in the workspace; the line was entered '
                              'without its SHA-256.', where)
                if _decimal(entry.get('amount')) in (None, Decimal('0')) and entry.get('hours') not in (None, ''):
                    self.note('review', item, f'{code} has hours but no printed amount; the Luxembourg engine has '
                              'no hourly-rate operation, so the line has no effect until an amount is evidenced.',
                              where)
                lines.append(line)
        lines = [line for line in lines if line['code'] not in duplicates]
        if not lines and not paid_hours:
            return
        result = self.call(CASE, 'record_period_inputs', [[case_id]],
                           {'paid_hours': paid_hours or None, 'inputs': lines})
        for issue in result.get('issues') or []:
            self.note('review', item, f'{issue.get("code")}: {issue.get("detail")}',
                      codes.get(issue.get('input_code'), f'Odoo {CASE} {case_id}'))

    # ------------------------------------------------------------ outcomes

    def outcome(self, month: str, employee_id: int | None, row: dict[str, Any], tax_card_sent: bool) -> dict[str, Any]:
        name = self.name(employee_id) if employee_id else f'case {row.get("case_id")}'
        item = f'{name} · {month}'
        source = f'Odoo {CASE} {row.get("case_id")}'
        issues = row.get('issues') or []
        if row.get('outcome') == 'audit_failure':
            self.note('review', item, f'Odoo could not record the payroll attempt: {row.get("error")}', source)
            issues = issues or [{'code': 'audit_failure'}]
        for issue in issues:
            code = str(issue.get('code') or '')
            base = code.split('.')[0]
            category = issue.get('category')
            fact = issue.get('required_fact_or_document') or code
            where = f'{source} issue {code}'
            if category == 'client_document' and not (tax_card_sent and base == 'electronic_tax_card_missing'):
                self.note('client', item, issue.get('client_email_request') or fact, where)
                continue
            text = f'{code}: {fact}'
            if base in MISSING_PARAMETER:
                text = f'{code}: {MISSING_PARAMETER[base]}. {fact}'
            elif base == 'electronic_tax_card_missing':
                text = (f'{code}: the tax card was received with the payroll documents; record it as an ACD '
                        'authority projection and tax card in Odoo before finalization.')
            detail = issue.get('technical_details')
            if detail and detail != fact:
                text = f'{text} ({detail})'
            self.note('review', item, text, where)
            if base in EXPLAINED:
                self.note('info', item, EXPLAINED[base].format(name=name, month=month), where)
        if row.get('outcome') == 'finalized':
            self.note('info', item, f"{name}'s payslip for {month} was computed and finalized in Odoo.", source)
        elif row.get('payslip_id') and not issues:
            self.note('info', item, f"{name}'s payslip for {month} was computed in Odoo.", source)
        client_issue_ids = [i['id'] for i in issues if i.get('category') == 'client_document'
                            and isinstance(i.get('id'), int) and i['id'] > 0]
        return {'employee_id': employee_id, 'case_id': row.get('case_id'), 'outcome': row.get('outcome'),
                'payslip_id': row.get('payslip_id'), 'issues': [i.get('code') for i in issues],
                'client_issue_ids': client_issue_ids}
