"""payroll · code · Odoo JSON-RPC (design: FigCraft "Payroll story · proposal", sections 4-7).

From the documents results of kind payroll:
  setup  the payroll journal is created when there is none; the six payroll accounts are
     filled from the PCN leaves every payroll result carries (accounts.py leaf -> account)
  notices  the two company values every payslip needs (accident-insurance factor, Mutualité
     des employeurs class) are read before any month. A notice in the mail is recorded in
     Odoo with its value in one call; else the client is asked once for the notices and no
     payslip of this mail is attempted
  0  new people, one per name across the attachments (contract + tax card) -> hr.employee +
     hr.contract, each fact with its file + page and SHA-256, and the reference the contract
     prints. Every input stated: the contract runs. Start date and hours stated but another
     fact missing: a draft contract keeps what is stated and the client is asked for the gap
     only. Nothing is guessed or defaulted; a draft computes no payslip. A later document
     stating the gap completes the draft and opens it
and per month the client states (a contract start date opens no month):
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

from ..accounts import AccountMap, LeafUnmapped, leaf_labels
from ..lists import PAYROLL_ACCOUNT_FIELDS
from ..results import SCHEMES
from ..story import Observation, StoryContext, StoryOutcome

STORY = 'payroll'
CASE = 'eisledger.lu.payroll.case'
CCSS_RE = re.compile(r'^[0-9]{13}$')
MONTH_RE = re.compile(r'^(\d{4})-(\d{2})$')
MINIMUM_WAGE_STATUSES = ('not_applicable', 'adult_unqualified', 'adult_qualified',
                         'youth_17_18', 'youth_15_17')
# Facts without which Odoo has no contract to compute on (hr_contract.py, lu_engine.py).
CONTRACT_FACTS = ('date_start', 'wage', 'hours', 'scheme')
HOURS_FIELDS = {'hours_per_month': 'lu_standard_monthly_hours', 'hours_per_week': 'lu_standard_weekly_hours'}
FACT_LABELS = {'date_start': 'start date', 'wage': 'monthly wage', 'hours': 'working hours (per week or per month)',
               'scheme': 'employment scheme', 'minimum_wage_status': 'minimum-wage status',
               'name': 'name', 'ccss_matricule': 'social-security (CCSS) number', 'tax_card': 'tax card'}
# What Odoo accepts for each payroll account (res_company.py account_requirements); a new
# account takes the first kind.
ACCOUNT_KINDS = {
    'gross_salary_expense': ('gross salary expense', ('expense', 'expense_direct_cost')),
    'employer_contribution_expense': ('employer contribution expense', ('expense', 'expense_direct_cost')),
    'net_salary_payable': ('net salary payable', ('liability_current', 'liability_payable')),
    'wage_withholding_payable': ('wage withholding payable', ('liability_current', 'liability_payable')),
    'social_security_payable': ('social-security payable', ('liability_current', 'liability_payable')),
    'benefit_clearing': ('benefit clearing', ('liability_current', 'liability_payable', 'asset_current')),
}
PAYROLL_JOURNAL = {'name': 'Payroll', 'code': 'PAY', 'type': 'general'}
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
# The two employer notices: company field, its evidence field, who may issue it (documents
# result authority -> Odoo authority; res_company.py PAYROLL_EVIDENCE), document type, fact.
NOTICES = {
    'accident_factor': {'field': 'lu_accident_factor', 'document': 'lu_accident_factor_document_id',
                        'authorities': {'aaa': 'aaa'}, 'type': 'accident_factor_notice', 'value_type': 'decimal',
                        'label': 'accident-insurance factor',
                        'ask': 'the notice of the Accident Insurance Association (AAA) stating your bonus-malus factor'},
    'mde_class': {'field': 'lu_mde_class', 'document': 'lu_mde_class_document_id',
                  'authorities': {'mutualite': 'other', 'ccss': 'ccss'}, 'type': 'mde_class_notice',
                  'value_type': 'text', 'label': 'Mutualité des employeurs class',
                  'ask': 'the notice of the Mutualité des employeurs stating your class'},
}
EMPLOYEE_REFERENCE_FIELD = 'lu_employee_reference'   # lists.py reads the same field
SETUP_ITEM = 'payroll setup'
MISSING_PARAMETER = {
    'unsupported_partial_period': 'missing official parameter: ACD daily withholding table (partial-period tax scale)',
    'statutory_parameters_unconfirmed': 'missing official parameters: CCSS / ACD parameter record for the month',
}


def run(ctx: StoryContext) -> StoryOutcome:
    if ctx.client is None:
        return StoryOutcome('passes', reason='mock mode: no Odoo', detail={'months': []})
    results = ctx.results('payroll')
    months = _months(results)
    if not results:
        return StoryOutcome('passes', reason='no payroll results: nothing to do', detail={'months': []})
    message_id = _source_message_id(ctx)
    if not message_id:
        return StoryOutcome('blocked', reason='the job has no source Message-ID for the payroll cases')
    payroll = _Payroll(ctx, message_id)
    try:
        payroll.setup(results)
        payroll.notices(results)
        payroll.new_people(results)
        payroll.complete_drafts(results)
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
            continue   # a contract or tax card: it sets up a person and opens no month
        attachment = result.get('attachment') or name
        bucket = out.setdefault(month, [])
        for person in work.get('people') or []:
            if isinstance(person, dict):
                bucket.append((attachment, person))
    return out


def _person_key(name: Any) -> str:
    return ' '.join(str(name or '').casefold().split())


def _reference(person: Any) -> str:
    """The reference a document prints for a person ("EMP-A"), at person level or inside new."""
    if not isinstance(person, dict):
        return ''
    new = person.get('new') if isinstance(person.get('new'), dict) else {}
    return str(person.get('reference') or new.get('reference') or '').strip()


def _client_fact(fact: str) -> str:
    """A contract fact as results.CLIENT_FACTS names it."""
    return {'hours_per_month': 'hours', 'hours_per_week': 'hours', 'ccss_matricule': 'ccss_number'}.get(fact, fact)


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
        from .. import papers
        self.members = papers.members(Path(ctx.job_dir))   # files the runner unpacked from a zip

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

    def row(self, attachment: str) -> dict[str, str] | None:
        """The stored attachment as Odoo's evidence ingestion names it."""
        for row in self.rows:
            stored = str(row.get('stored_path') or '')
            if attachment in (row.get('filename'), stored, Path(stored).name) and row.get('sha256') and stored:
                return {'filename': str(row.get('filename') or Path(stored).name), 'stored_path': stored,
                        'sha256': str(row['sha256']),
                        'content_type': str(row.get('content_type') or 'application/octet-stream')}
        return None

    def archive(self, row: dict[str, str], year: str) -> str | None:
        """Copy the original, unchanged, to archive/payroll_social/<year or undated>/ (workbench_help.py
        layout); Odoo's authority evidence names a document by its archive path. None when it cannot."""
        root = Path(self.ctx.workspace).resolve()
        source = (root / row['stored_path']).resolve()
        relative = f'archive/payroll_social/{year}/{Path(row["filename"]).name}'
        target = root / relative
        try:
            if not source.is_file() or not source.is_relative_to(root):
                return None
            data = source.read_bytes()
            if hashlib.sha256(data).hexdigest() != row['sha256']:
                return None
            current = root
            for part in Path(relative).parts:
                current = current / part
                if current.is_symlink():
                    return None
            if target.exists():
                return relative if hashlib.sha256(target.read_bytes()).hexdigest() == row['sha256'] else None
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        except OSError:
            return None
        return relative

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
        member = self.members.get(name)
        if found is None and member is not None:
            # A file inside an attached zip: the stored zip, the place inside it, and the
            # file's own fingerprint, checked against the runner's copy.
            copy = Path(self.ctx.job_dir) / 'attachments' / name
            parent = next((str(row.get('stored_path') or row.get('filename')) for row in self.rows
                           if member.get('parent') in (row.get('filename'), Path(str(row.get('stored_path') or '')).name)),
                          str(member.get('parent')))
            if copy.is_file() and hashlib.sha256(copy.read_bytes()).hexdigest() == member.get('sha256'):
                found = (f'{parent}!{member.get("member")}', str(member['sha256']))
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
        self.people: dict[str, int | None] = {}   # new person (by name) -> employee id, None when left out
        self.references: dict[str, int] = {}      # printed reference -> employee id, for people of this mail
        self.waiting: list[str] = []              # employer notices still missing: no payslip is attempted
        self._model_fields: dict[str, set[str]] = {}
        self._drafts_asked: set[int] = set()
        self.draft_people: set[int] = set()       # people of this mail whose contract is a draft: no month yet

    # ------------------------------------------------------------ helpers

    def call(self, model: str, method: str, args: list[Any], kwargs: dict[str, Any] | None = None) -> Any:
        return self.client.execute_kw(model, method, args, kwargs or {})

    def note(self, audience: str, item: str, text: str, source: str = '', about: str = '', fact: str = '') -> None:
        # The same person can come from two attachments (contract and tax card): say it once.
        if any((o.audience, o.item, o.text) == (audience, item, text) for o in self.observations):
            return
        self.observations.append(Observation(STORY, audience, item, text, source, about, fact))  # type: ignore[arg-type]

    def has_field(self, model: str, field: str) -> bool:
        if model not in self._model_fields:
            self._model_fields[model] = set(self.call(model, 'fields_get', [], {'attributes': ['type']}))
        return field in self._model_fields[model]

    def company(self) -> dict[str, Any]:
        if self._company is None:
            rows = self.call('res.company', 'search_read', [[]],
                             {'fields': ['lu_payroll_journal_id', 'resource_calendar_id',
                                         *(spec[key] for spec in NOTICES.values() for key in ('field', 'document')),
                                         *PAYROLL_ACCOUNT_FIELDS.values()], 'limit': 1})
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

    # ------------------------------------------------------------ setup

    def setup(self, results: dict[str, dict[str, Any]]) -> None:
        """The payroll journal when there is none; each empty payroll account from the results' PCN leaf."""
        company = self.company()
        if not company.get('id'):
            return
        if not _id(company.get('lu_payroll_journal_id')):
            domain = [('type', '=', 'general'), ('code', '=', PAYROLL_JOURNAL['code']),
                      ('company_id', '=', company['id'])]
            found = self.call('account.journal', 'search', [domain], {'limit': 1})
            journal_id = found[0] if found else self.call(
                'account.journal', 'create', [dict(PAYROLL_JOURNAL, company_id=company['id'])])
            self.call('res.company', 'write', [[company['id']], {'lu_payroll_journal_id': journal_id}])
            company['lu_payroll_journal_id'] = journal_id
            self.note('review', 'payroll setup', 'The company had no payroll journal; a miscellaneous journal '
                      f'"{PAYROLL_JOURNAL["name"]}" ({PAYROLL_JOURNAL["code"]}) was '
                      + ('linked.' if found else 'created.'), 'Odoo res.company')
        picks: dict[str, dict[str, str]] = {}
        for name, result in results.items():
            accounts = (result.get('work') or {}).get('accounts')
            for kind, leaf in (accounts.items() if isinstance(accounts, dict) else []):
                if kind in ACCOUNT_KINDS and isinstance(leaf, str) and leaf.strip():
                    picks.setdefault(kind, {}).setdefault(leaf.strip(), result.get('attachment') or name)
        account_map = AccountMap(self.client, leaf_labels(Path(self.ctx.job_dir)))
        for kind, (label, kinds) in ACCOUNT_KINDS.items():
            field = PAYROLL_ACCOUNT_FIELDS[kind]
            if _id(company.get(field)):
                continue   # already set: an earlier document's account stays
            leaves = picks.get(kind) or {}
            item = f'payroll setup · {label}'
            if not leaves:
                self.note('review', item, f'No payroll result names a PCN leaf for the {label} account; it '
                          'stays empty and payslips stay drafts.', 'documents results')
                continue
            if len(leaves) > 1:
                self.note('review', item, f'The payroll results name different PCN leaves for the {label} '
                          f'account ({", ".join(sorted(leaves))}); none was chosen.', ', '.join(leaves.values()))
                continue
            (leaf, attachment), = leaves.items()
            try:
                account_id = account_map.account_for(leaf, kinds[0])
            except LeafUnmapped as error:
                self.note('review', item, f'{error}; the {label} account stays empty.', attachment)
                continue
            current = self.call('account.account', 'read', [[account_id], ['account_type']])
            if current and current[0].get('account_type') not in kinds:
                self.note('review', item, f'The account on PCN leaf {leaf} is of kind '
                          f'{current[0].get("account_type")}, which Odoo does not accept as the {label} '
                          'account; it stays empty.', attachment)
                continue
            self.call('res.company', 'write', [[company['id']], {field: account_id}])
            company[field] = account_id
            self.note('review', item, f'The {label} account was set to the account on PCN leaf {leaf}.', attachment)

    # ------------------------------------------------------------ employer notices

    def notices(self, results: dict[str, dict[str, Any]]) -> None:
        """Both company values recorded, or recorded now from a notice in the mail, or asked once."""
        company = self.company()
        if not company.get('id'):
            return
        missing = [kind for kind, spec in NOTICES.items() if not company.get(spec['field'])]
        for kind in list(missing):
            if self.record_notice(kind, results):
                missing.remove(kind)
        if not missing:
            return
        self.waiting = missing
        asks = [NOTICES[kind]['ask'] for kind in missing]
        text = (f'To compute your payslips we need two notices your company received: {asks[0]}, and {asks[1]}. '
                'Please send both.' if len(asks) == 2 else
                f'To compute your payslips we need a notice your company received: {asks[0]}. Please send it.')
        self.note('client', SETUP_ITEM, text, 'Odoo res.company', about='company', fact='document')

    def record_notice(self, kind: str, results: dict[str, dict[str, Any]]) -> bool:
        """One Odoo call records the notice as evidence and writes its value; Odoo refuses a wrong one."""
        spec = NOTICES[kind]
        found = []
        for name, result in results.items():
            notice = (result.get('work') or {}).get('employer_notice')
            if isinstance(notice, dict) and notice.get(kind) not in (None, ''):
                found.append((result.get('attachment') or name, notice))
        if not found:
            return False
        item = f'{SETUP_ITEM} · {spec["label"]}'
        values = {str(notice[kind]).strip() for _a, notice in found}
        if len(values) > 1:
            self.note('review', item, f'The notices in this mail print different values for the {spec["label"]} '
                      f'({", ".join(sorted(values))}); none was recorded.', ', '.join(a for a, _n in found))
            return False
        attachment, notice = found[0]
        where = self.evidence.where(attachment, notice.get('source'))
        authority = spec['authorities'].get(str(notice.get('authority')))
        row = self.evidence.row(attachment)
        if authority is None or row is None:
            self.note('review', item, f'The notice {attachment} could not be recorded: '
                      + ('its authority does not issue this value.' if authority is None
                         else 'the attachment is not in the workspace.'), where)
            return False
        value = str(notice[kind]).strip()
        source = notice.get('source') if isinstance(notice.get('source'), dict) else {}
        dated = _date(notice.get('effective_from')) or _date(notice.get('issued_date'))
        archived = self.evidence.archive(row, str(dated.year) if dated else 'undated')
        if archived is None:
            self.note('review', item, f'The notice {attachment} could not be copied into the archive; nothing '
                      'was recorded.', where)
            return False
        payload = {'name': row['filename'], 'company_id': self.company()['id'], 'authority': authority,
                   'document_type': spec['type'], 'accounting_domain': 'payroll_social',
                   'source_message_id': self.message_id, 'archive_path': archived,
                   'source_sha256': row['sha256'], 'source_filename': row['filename'],
                   'source_mimetype': row['content_type'], 'received_at': self.received_at(),
                   'facts': [{'fact_key': kind, 'value_type': spec['value_type'],
                              f'value_{spec["value_type"]}': value,
                              'source_locator': f'p.{source["page"]}' if source.get('page') else attachment}]}
        for key in ('issued_date', 'effective_from'):
            if _date(notice.get(key)):
                payload[key] = str(notice[key])
        try:
            document_id = self.call('eisledger.authority.document', 'ingest_document', [payload])
            self.call('eisledger.authority.document', 'record_and_apply',
                      [[document_id], 'res.company', {spec['field']: value, spec['document']: document_id},
                       [self.company()['id']]])
        except Exception as error:   # Odoo refuses the value or the evidence: nothing is written
            self.note('review', item, f'Odoo did not accept the {spec["label"]} {value} printed on the notice; '
                      f'nothing was written ({" ".join(str(error).split())[:300]}).', where)
            return False
        self.company()[spec['field']] = value
        self.note('info', item, f'The {spec["label"]} was recorded from the notice you sent.', where)
        return True

    def received_at(self) -> str:
        message = self.ctx.job.get('message') or {}
        text = str(message.get('created_at') or '')
        try:
            from datetime import datetime, timezone
            moment = datetime.fromisoformat(text)
            if moment.tzinfo is not None:
                moment = moment.astimezone(timezone.utc).replace(tzinfo=None)
            return moment.strftime('%Y-%m-%d %H:%M:%S')
        except ValueError:
            return f'{date.today().isoformat()} 00:00:00'

    # ------------------------------------------------------------ one month

    def month(self, month: str, people: list[tuple[str, dict[str, Any]]]) -> None:
        start, end = _period(month)  # type: ignore[misc]
        employees: dict[int, list[tuple[str, dict[str, Any]]]] = {}
        new_ids: list[int] = []
        for attachment, person in people:
            employee_id = _id(person.get('employee_id'))
            new = person.get('new') if isinstance(person.get('new'), dict) else None
            reference = _reference(person)
            if employee_id is None and new is not None and _person_key(new.get('name')):
                # Created (or left out, with its question) once for the whole mail, in new_people.
                employee_id = self.people.get(_person_key(new.get('name')))
                if employee_id in self.draft_people:
                    continue   # the draft computes no payslip; its one question is already asked
                if employee_id is not None:
                    new_ids.append(employee_id)
            elif employee_id is None and reference:
                # Only a reference is printed: the employee holding it, found by code.
                employee_id = self.by_reference(reference)
                if employee_id is None:
                    self.ask_reference(reference, attachment)
            elif employee_id is None:
                self.note('review', f'{attachment} · {month}',
                          'A payroll entry names neither a known employee nor a new person; nothing was entered.',
                          attachment)
            if employee_id is not None:
                employees.setdefault(employee_id, []).append((attachment, person))
        if self.waiting:
            # No payslip is attempted, so no failure per payslip: the client is asked once (notices()).
            self.note('info', f'payroll {month}', f'The payslips for {month} are not computed yet: they wait for '
                      + ('these notices.' if len(self.waiting) > 1 else 'this notice.'), 'Odoo res.company')
            self.done.append({'month': month, 'cases': [], 'waiting': list(self.waiting)})
            return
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

    def new_people(self, results: dict[str, dict[str, Any]]) -> None:
        """One person per name across the mail's attachments (contract + tax card + timesheet)."""
        merged: dict[str, dict[str, Any]] = {}
        for name, result in results.items():
            work = result.get('work') or {}
            attachment = result.get('attachment') or name
            month = work.get('month') if isinstance(work.get('month'), str) and _period(work['month']) else None
            for person in work.get('people') or []:
                new = person.get('new') if isinstance(person, dict) else None
                if not isinstance(new, dict) or _id(person.get('employee_id')) is not None:
                    continue
                if not _person_key(new.get('name')) and _reference(person):
                    continue   # only a reference is printed: looked up in month(), never a new person
                key = _person_key(new.get('name')) or f'unnamed in {attachment}'
                entry = merged.setdefault(key, {'facts': {}, 'cannot': {}, 'conflicts': {}, 'month': None,
                                                'attachment': attachment, 'source': None, 'reference': None})
                entry['reference'] = entry['reference'] or _reference(person)
                if month and (entry['month'] is None or month < entry['month']):
                    entry['month'] = month
                source = person.get('source') or new.get('source') or {'file': attachment}
                for fact, value in new.items():
                    if fact in ('cannot', 'source', 'reference') or value in (None, ''):
                        continue
                    text = value if isinstance(value, dict) else str(value).strip()
                    if fact not in entry['facts']:
                        entry['facts'][fact] = text
                        if fact in ('date_start', 'wage') or entry['source'] is None:
                            # The contract is the evidence of the person; else the first document.
                            entry['attachment'], entry['source'] = attachment, source
                    elif (entry['facts'][fact] != text and not isinstance(text, dict)
                          and (_decimal(text) is None or _decimal(text) != _decimal(entry['facts'][fact]))):
                        entry['conflicts'].setdefault(fact, {entry['facts'][fact]}).add(text)
                for fact, reason in {**(person.get('cannot') or {}), **(new.get('cannot') or {})}.items():
                    entry['cannot'].setdefault(fact, reason)
        for key, entry in merged.items():
            self.people[key] = self.new_person(entry)

    def new_person(self, entry: dict[str, Any]) -> int | None:
        new, cannot, attachment = entry['facts'], entry['cannot'], entry['attachment']
        source = entry['source'] or {'file': attachment}
        where = self.evidence.where(attachment, source)
        evidence = self.evidence.of(attachment, source)
        name = str(new.get('name') or '').strip()
        item = ' · '.join(part for part in (name or 'new person', entry['month']) if part)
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
        missing, disagreeing = self.gaps(new, entry['conflicts'])
        if disagreeing:
            # Two documents disagree: none is chosen and nothing is written for this person.
            self.note('client', item, f'The documents give different values for {name}: '
                      + '; '.join(f'{FACT_LABELS.get(fact, fact.replace("_", " "))} '
                                  f'{" or ".join(sorted(entry["conflicts"][fact]))}' for fact in disagreeing)
                      + '. Please tell us which is right.', where, about=name, fact=_client_fact(disagreeing[0]))
            if missing:
                self.ask_contract(item, name, missing, cannot, where)
            return employee_id
        draft = bool(missing) and not ({'date_start', 'hours'} & set(missing))
        if missing and not draft and employee_id is None:
            # Without a start date or hours Odoo holds no contract, not even a draft: nothing is written.
            self.ask_contract(item, name, missing, cannot, where)
            return None
        printed = entry.get('reference')
        keep_reference = bool(printed) and self.has_field('hr.employee', EMPLOYEE_REFERENCE_FIELD)
        if employee_id is None:
            values: dict[str, Any] = {'name': name, 'lu_identity_evidence_reference': reference,
                                      'lu_identity_evidence_sha256': digest}
            if ccss:
                values['lu_ccss_matricule'] = ccss
            if keep_reference:
                values[EMPLOYEE_REFERENCE_FIELD] = printed
            employee_id = self.call('hr.employee', 'create', [values])
            self.note('info', item, f'{name} was added as a new employee from the payroll documents.', where)
        else:
            fields = ['lu_ccss_matricule', *([EMPLOYEE_REFERENCE_FIELD] if keep_reference else [])]
            current = (self.call('hr.employee', 'read', [[employee_id], fields]) or [{}])[0]
            update = {}
            if ccss and not current.get('lu_ccss_matricule'):
                update['lu_ccss_matricule'] = ccss
            if keep_reference and not current.get(EMPLOYEE_REFERENCE_FIELD):
                update[EMPLOYEE_REFERENCE_FIELD] = printed
            if update:
                self.call('hr.employee', 'write', [[employee_id], update])
        self._names[employee_id] = name
        if printed:
            self.references[_person_key(printed)] = employee_id
        # No CCSS number: Odoo's employee_ccss_matricule_missing issue asks (only DECSAL waits).
        if not missing:
            self.new_contract(item, employee_id, new, reference, digest, where)
        elif draft:
            if self.new_contract(item, employee_id, new, reference, digest, where, missing=missing):
                self.draft_people.add(employee_id)
                self.ask_gap(employee_id, name, missing, where)
        else:
            self.ask_contract(item, name, missing, cannot, where)
        return employee_id

    def gaps(self, new: dict[str, Any], conflicts: dict[str, set[str]]) -> tuple[list[str], list[str]]:
        """(facts a contract needs that are not stated and readable, facts the documents disagree on)."""
        missing = []
        for fact in CONTRACT_FACTS:
            if fact == 'hours':
                given = [new[key] for key in HOURS_FIELDS if new.get(key) not in (None, '')]
                ok = bool(given) and all((_decimal(value) or 0) > 0 for value in given)
            elif fact == 'date_start':
                ok = _date(new.get(fact)) is not None
            elif fact == 'wage':
                ok = (_decimal(new.get(fact)) or 0) > 0
            else:
                ok = new.get(fact) in SCHEMES
            if not ok:
                missing.append(fact)
        return missing, sorted(fact for fact in conflicts if fact in (*CONTRACT_FACTS, *HOURS_FIELDS))

    def ask_contract(self, item: str, name: str, missing: list[str], cannot: dict[str, Any], where: str) -> None:
        reasons = {**cannot, 'hours': cannot.get('hours') or cannot.get('hours_per_month')
                   or cannot.get('hours_per_week')}
        asked = ', '.join(FACT_LABELS[fact] + (f' ({reasons[fact]})' if reasons.get(fact) else '')
                          for fact in missing)
        self.note('client', item, f'To prepare the payslip of {name}, please send the employment contract '
                  f'showing the {asked}.', where, about=name, fact=_client_fact(missing[0]))

    def ask_gap(self, employee_id: int, name: str, missing: list[str], where: str) -> None:
        """The one question a draft contract leaves: only what is not stated, worded the same on every mail."""
        if employee_id in self._drafts_asked:
            return
        self._drafts_asked.add(employee_id)
        labels = [FACT_LABELS[fact] for fact in missing]
        listed = labels[0] if len(labels) == 1 else ', '.join(labels[:-1]) + ' and ' + labels[-1]
        self.note('client', name, f'Please tell us the {listed} of {name}: the documents we have do not state '
                  + ('it.' if len(labels) == 1 else 'them.'), where, about=name, fact=_client_fact(missing[0]))

    # ------------------------------------------------------------ references

    def by_reference(self, reference: str) -> int | None:
        key = _person_key(reference)
        if key in self.references:
            return self.references[key]
        if not self.has_field('hr.employee', EMPLOYEE_REFERENCE_FIELD):
            return None
        ids = self.call('hr.employee', 'search', [[(EMPLOYEE_REFERENCE_FIELD, '=', reference.strip())]],
                        {'limit': 2, 'context': {'active_test': False}})
        if len(ids) == 1:
            self.references[key] = ids[0]
            return ids[0]
        return None

    def ask_reference(self, reference: str, attachment: str) -> None:
        """One question per reference per mail; nothing is entered for it meanwhile."""
        fields = ['name', *([EMPLOYEE_REFERENCE_FIELD] if self.has_field('hr.employee', EMPLOYEE_REFERENCE_FIELD)
                            else [])]
        contracts = self.call('hr.contract', 'search_read', [[('state', 'in', ['draft', 'open'])]],
                              {'fields': ['employee_id'], 'order': 'employee_id'})
        ids = sorted({_id(row.get('employee_id')) for row in contracts} - {None})
        known = [row['name'] + (f' ({row[EMPLOYEE_REFERENCE_FIELD]})' if row.get(EMPLOYEE_REFERENCE_FIELD) else '')
                 for row in (self.call('hr.employee', 'read', [ids, fields]) if ids else [])]
        on_file = ''
        if known:
            on_file = ' We have ' + (known[0] if len(known) == 1 else ', '.join(known[:-1]) + ' and ' + known[-1]) \
                      + ' on file.'
        self.note('client', reference, f'Which employee is {reference}?{on_file}', attachment,
                  about=reference, fact='name')

    # ------------------------------------------------------------ draft contracts

    def complete_drafts(self, results: dict[str, dict[str, Any]]) -> None:
        """A known person whose contract is a draft: write what this mail states of the gap; open it when
        nothing is missing, else ask the same one question again."""
        stated: dict[int, dict[str, Any]] = {}
        sources: dict[int, tuple[str, Any]] = {}
        for name, result in results.items():
            attachment = result.get('attachment') or name
            for person in (result.get('work') or {}).get('people') or []:
                employee_id = _id(person.get('employee_id')) if isinstance(person, dict) else None
                if employee_id is None:
                    continue
                facts = person.get('facts') if isinstance(person.get('facts'), dict) else {}
                bucket = stated.setdefault(employee_id, {})
                for fact, value in facts.items():
                    if fact != 'source' and value not in (None, ''):
                        bucket.setdefault(fact, value)
                if facts or employee_id not in sources:
                    sources[employee_id] = (attachment, facts.get('source') or person.get('source'))
        for employee_id, facts in stated.items():
            drafts = self.call('hr.contract', 'search_read',
                               [[('employee_id', '=', employee_id), ('state', '=', 'draft')]],
                               {'fields': ['name', 'date_start', 'wage', 'lu_employment_scheme',
                                           *HOURS_FIELDS.values()], 'order': 'date_start, id', 'limit': 1})
            if not drafts:
                continue
            draft = drafts[0]
            attachment, source = sources[employee_id]
            where = self.evidence.where(attachment, source)
            name = self.name(employee_id)
            values: dict[str, Any] = {}
            if not draft.get('lu_employment_scheme') and facts.get('scheme') in SCHEMES:
                values['lu_employment_scheme'] = facts['scheme']
            if not (_decimal(draft.get('wage')) or 0) > 0 and (_decimal(facts.get('wage')) or 0) > 0:
                values['wage'] = str(facts['wage']).strip()
            status = facts.get('minimum_wage_status')
            if status in MINIMUM_WAGE_STATUSES:
                values.update(lu_minimum_wage_status=status, lu_minimum_wage_status_confirmed=True)
            missing = [fact for fact, field in (('wage', 'wage'), ('scheme', 'lu_employment_scheme'))
                       if not (values.get(field) or ((_decimal(draft.get(field)) or 0) > 0 if fact == 'wage'
                                                     else draft.get(field)))]
            if not missing:
                values['state'] = 'open'
            if values:
                self.call('hr.contract', 'write', [[draft['id']], values])
                evidence = self.evidence.of(attachment, source)
                cited = f'{evidence[0]} (SHA-256 {evidence[1]})' if evidence else where
                written = ', '.join(sorted(key for key in values if key != 'state'))
                self.call('hr.contract', 'message_post', [[draft['id']]],
                          {'body': f'Completed by the payroll story ({written or "nothing new"}); evidence: {cited}.'
                                   + (' The contract now runs.' if not missing else '')})
            if missing:
                self.ask_gap(employee_id, name, missing, where)
            else:
                self.note('info', name, f'The employment contract of {name} from {draft.get("date_start")} is now '
                          'complete and runs.', where)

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

    def new_contract(self, item: str, employee_id: int, new: dict[str, Any],
                     reference: str, digest: str, where: str, missing: list[str] | None = None) -> int | None:
        """Every value below is the printed one. With `missing` (never the start date or the hours) the
        contract is a draft: what is not stated stays empty, and a draft computes no payslip."""
        name = self._names.get(employee_id, item)
        date_start = _date(new.get('date_start'))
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
        status = new.get('minimum_wage_status')
        values: dict[str, Any] = {
            'name': f'{name} · from {date_start.isoformat()}', 'employee_id': employee_id,
            'date_start': date_start.isoformat(),
            'state': 'draft' if missing else 'open',
            'struct_id': company['structure_id'], 'journal_id': _id(company.get('lu_payroll_journal_id')),
            # Not stated: written as empty, so Odoo's own default never stands in for it.
            'lu_employment_scheme': new['scheme'] if new.get('scheme') in SCHEMES else False,
            # Hours exactly as printed, per month, per week or both; Odoo fills the other one.
            **{field: str(new[key]).strip() for key, field in HOURS_FIELDS.items() if new.get(key) not in (None, '')},
            'lu_payroll_evidence_reference': reference, 'lu_payroll_evidence_sha256': digest,
        }
        if (_decimal(new.get('wage')) or 0) > 0:
            values['wage'] = str(new['wage']).strip()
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
        if len([key for key in HOURS_FIELDS if new.get(key) not in (None, '')]) == 2:
            row = self.call('hr.contract', 'read', [[contract_id], ['lu_hours_disagree']])
            if row and row[0].get('lu_hours_disagree'):
                self.note('client', item, f'The contract of {name} prints {new["hours_per_week"]} hours a week and '
                          f'{new["hours_per_month"]} hours a month, which do not correspond. Please tell us '
                          'which is right.', where)
        if missing:
            self.note('info', item, f'A draft employment contract for {name} from {date_start.isoformat()} keeps '
                      'what the payroll documents state; it does not run until the rest is stated.', where)
        else:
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
            if base == 'employer_notice_missing':
                # Second guard: a payslip computed by another path still asks the client, once.
                self.note('client', SETUP_ITEM, issue.get('client_email_request') or fact, where,
                          about='company', fact='document')
                continue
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
