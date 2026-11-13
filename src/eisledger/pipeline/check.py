"""`check <id>`: test one result against its story's acceptance. Plain code, no model.

Design: FigCraft "Staged pipeline · proposal", cards "check · what it runs",
"The rules · one acceptance item each" and "What it prints". The session runs it in
its shell as often as it likes; the runner calls check_story() — the same function —
after the session ends, before it marks the story passed.

    $ check bank-march.pdf          one attachment (documents story)
    $ check documents               every attachment of the job
    $ check company | check reply

It reads only this job's folder (EISLEDGER_JOB_DIR, in the container /run/job): job.json,
results/, lists/, plus the attachments' page counts. No Odoo, Docker or network.

The one sum here, opening + lines = closing per bank statement page, is the
transcription check the design specifies (Decimal, exact); it is not an accounting figure.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any, Callable

from . import brief, papers
from . import results as fmt
from .pcn import job_directory, job_year, postable_leaves
from .story import STORY_IDS

SESSION_STORIES = ('company', 'documents', 'reply')
# lu_engine.py:127 LU_TIME_COMPONENT_CODES; used when lists/input_codes.json does not mark them.
TIME_CODES = frozenset({'LU_OVERTIME_BASE', 'LU_OVERTIME_PREMIUM', 'LU_SUNDAY_PREMIUM', 'LU_HOLIDAY_BASE',
                        'LU_HOLIDAY_PREMIUM', 'LU_NIGHT_PREMIUM', 'LU_UNEMPLOYMENT'})
# Names a client reply must never contain: models, the pipeline, internal files.
INTERNAL_NAMES = re.compile(
    r'\b(luna|sol|codex|jev|prd|prd\.json|progress\.json|note\.json|stor(?:y|ies)|needs_review|needs_client_input)\b',
    re.IGNORECASE)
# Our tools: a client reply does not name them.
REPLY_TOOLS = re.compile(r'\bodoo\b', re.IGNORECASE)
# A question title a model story made up as a label (missing_contract_details): not an
# item the client can recognise, and the reply prompt forbids quoting it.
LABEL_ITEM = re.compile(r'[a-z0-9]+(?:_[a-z0-9]+)+')
DATE_TEXT = re.compile(r'\b\d{4}-\d{2}-\d{2}\b|\b\d{1,2}[./-]\d{1,2}[./-]\d{2,4}\b')
CURRENCY = r'(?:€|EUR|USD|\$|£|GBP|CHF)'
FIGURE = re.compile(
    rf'{CURRENCY}\s?-?\d[\d.,\' ]*\d|{CURRENCY}\s?\d'          # € 1,171.00 · EUR 50
    rf'|-?\d[\d.,\' ]*\d\s?{CURRENCY}|\d\s?{CURRENCY}'          # 1.171,00 € · 50 EUR
    r'|-?\d[\d,.\']*[.,]\d+\s?%?|\d+\s?%')                     # 1171.00 · 12,5 % · 17%
PageCounter = Callable[[Path], 'int | None']


@dataclass
class CheckReport:
    ok: bool
    failures: list[dict[str, str]] = field(default_factory=list)   # {"file", "check"}
    accepted: list[str] = field(default_factory=list)

    def render(self, files: list[str]) -> str:
        lines = []
        for name in files:
            problems = [f['check'] for f in self.failures if f['file'] == name]
            if not problems:
                lines.append(f'ok {name}')
                continue
            lines.append(f'FAIL {name}')
            for problem in problems:
                lines.extend(f'  {part}' for part in problem.splitlines())
        return '\n'.join(lines)


# ---- reading the job -------------------------------------------------------------

def pdf_page_count(path: Path) -> int | None:
    """pdfinfo (poppler-utils), else the PDF's own page objects."""
    try:
        completed = subprocess.run(['pdfinfo', str(path)], capture_output=True, text=True, timeout=30, check=False)
        match = re.search(r'(?mi)^Pages:\s+(\d+)\s*$', completed.stdout)
        if completed.returncode == 0 and match:
            return int(match.group(1))
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        content = path.read_bytes()
    except OSError:
        return None
    pages = len(re.findall(rb'/Type\s*/Page(?![a-zA-Z])', content))
    counts = [int(n) for n in re.findall(rb'/Type\s*/Pages\b[^>]*?/Count\s+(\d+)', content)]
    counts += [int(n) for n in re.findall(rb'/Count\s+(\d+)[^>]*?/Type\s*/Pages\b', content)]
    best = max([pages, *counts])
    return best or None


def page_count(path: Path) -> int | None:
    if not path.is_file():
        return None
    with path.open('rb') as handle:
        is_pdf = handle.read(5) == b'%PDF-'
    if is_pdf or path.suffix.lower() == '.pdf':
        return pdf_page_count(path)
    return 1   # images, spreadsheets, text: one page


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding='utf-8'))


class Job:
    def __init__(self, job_dir: Path, workspace: Path | None = None, counter: PageCounter = page_count):
        self.dir = Path(job_dir)
        self.job = _read_json(self.dir / 'job.json') if (self.dir / 'job.json').is_file() else {}
        if workspace is None:
            workspace = Path(os.getenv('EISLEDGER_WORKSPACE') or self.job.get('workspace') or self.dir)
        self.workspace = Path(workspace)
        self._counter = counter
        self._pages: dict[str, int | None] = {}
        self.attachments: dict[str, Path] = {}
        for item in (self.job.get('message') or {}).get('attachments') or []:
            name = Path(str(item.get('filename') or item.get('stored_path') or '')).name
            if name:
                self.attachments.setdefault(name, self.workspace / str(item.get('stored_path') or name))
        # A zip is not a paper; each file the runner unpacked from it is (papers.unpack).
        for name in papers.archives(self.dir):
            self.attachments.pop(name, None)
        for name in papers.members(self.dir):
            self.attachments.setdefault(name, self.dir / 'attachments' / name)
        self._lists: dict[str, Any] = {}

    def pages(self, name: str) -> int | None:
        if name == fmt.MAIL_SOURCE:
            return 1
        if name not in self._pages:
            path = self.attachments.get(name)
            # The runner's copy (runner.copy_attachments): a session cannot read the
            # workspace inbox (0700, runner uid), only jobs/<id>/attachments/.
            copy = self.dir / 'attachments' / name
            if path is not None and copy.is_file() and not copy.is_symlink():
                path = copy
            self._pages[name] = self._counter(path) if path is not None else None
        return self._pages[name]

    def result(self, name: str) -> Any:
        return _read_json(self.dir / 'results' / f'{name}.json')

    def has_result(self, name: str) -> bool:
        return (self.dir / 'results' / f'{name}.json').is_file()

    def list(self, name: str) -> Any:
        """lists/<name>.json, or None when code did not supply it."""
        if name not in self._lists:
            path = self.dir / 'lists' / f'{name}.json'
            try:
                self._lists[name] = _read_json(path) if path.is_file() else None
            except ValueError:
                self._lists[name] = None
        return self._lists[name]

    # The lists, in the shapes code writes at job start (several accepted).
    def pcn_leaves(self) -> set[str]:
        data = self.list('pcn_leaves')
        if isinstance(data, dict):
            data = data.get('leaves')
        if isinstance(data, list):
            return {str(item.get('code') if isinstance(item, dict) else item) for item in data}
        return set(postable_leaves(job_year(self.dir)))

    def taxes(self) -> dict[str, dict[str, Any]] | None:
        data = self.list('taxes')
        if not isinstance(data, list):
            return None
        return {str(t.get('id')): t for t in data if isinstance(t, dict)}

    def posted(self) -> set[str]:
        out = set()
        for item in self.list('posted') or []:
            values = ([item.get(k) for k in ('number', 'ref', 'name', 'reference')] if isinstance(item, dict) else [item])
            out |= {_norm(v) for v in values if v}
        return out

    def contracts(self) -> list[dict[str, Any]]:
        return [c for c in self.list('contracts') or [] if isinstance(c, dict)]

    def input_codes(self) -> tuple[set[str], set[str]] | None:
        data = self.list('input_codes')
        if isinstance(data, dict):
            data = data.get('codes')
        if not isinstance(data, list):
            return None
        codes, time = set(), set()
        for item in data:
            code = str(item.get('code') if isinstance(item, dict) else item)
            codes.add(code)
            marked = item.get('time') if isinstance(item, dict) else None
            if marked or (marked is None and code in TIME_CODES):
                time.add(code)
        return codes, time


def _norm(value: Any) -> str:
    return ' '.join(str(value).split()).casefold()


def _citations(job: Job, collector: fmt.Collector) -> list[str]:
    problems = []
    for where, file, page in collector.citations:
        if file != fmt.MAIL_SOURCE and file not in job.attachments:
            problems.append(f'{where}: cites {file!r}, which is not an attachment of this mail')
            continue
        count = job.pages(file)
        if count is None:
            problems.append(f'{where}: cannot count the pages of {file}')
        elif not 1 <= page <= count:
            problems.append(f'{where}: {file} p.{page} does not exist ({file} has {count} page{"s" * (count != 1)})')
    return problems


# ---- documents -------------------------------------------------------------------

def _money(value: Decimal) -> str:
    return f'{value:,}'


def _invoice_rules(job: Job, work: dict[str, Any]) -> list[str]:
    problems = []
    leaves = job.pcn_leaves()
    taxes = job.taxes()
    if taxes is None:
        problems.append('lists/taxes.json is missing: TAXES were not supplied to this job')
    direction = work.get('direction')
    for i, line in enumerate(work.get('lines') or [], start=1):
        if not isinstance(line, dict):
            continue
        pcn = str(line.get('pcn', ''))
        if pcn.isdigit() and pcn not in leaves:
            problems.append(f'line {i}: pcn {pcn} is not a postable leaf of the year\'s chart (descend with pcn {pcn[:-1] or pcn})'
                            if any(leaf.startswith(pcn) and leaf != pcn for leaf in leaves)
                            else f'line {i}: pcn {pcn} is not a postable leaf of the year\'s chart')
        tax_id = line.get('tax_id')
        if taxes is not None and tax_id not in (None, ''):
            tax = taxes.get(str(tax_id))
            if tax is None:
                problems.append(f'line {i}: tax_id {tax_id} is not in TAXES')
            elif direction in fmt.DIRECTIONS and tax.get('type_tax_use') != direction:
                problems.append(f'line {i}: tax_id {tax_id} ({tax.get("name", "")}) is a {tax.get("type_tax_use")} tax; '
                                f'this invoice is a {direction}')
    number = work.get('number')
    if number and _norm(number) in job.posted():
        problems.append(f'number {number} is already in POSTED: answer kind other, reason duplicate')
    return problems


def _bank_rules(job: Job, name: str, work: dict[str, Any]) -> list[str]:
    problems = []
    leaves = job.pcn_leaves()
    count = job.pages(name)
    if count is None:
        problems.append(f'cannot count the pages of {name}')
    for page in work.get('pages') or []:
        if not isinstance(page, dict) or not isinstance(page.get('page'), int):
            continue
        number = page['page']
        if count is not None and number > count:
            problems.append(f'page {number}: {name} has {count} page{"s" * (count != 1)}')
        lines = page.get('lines') if isinstance(page.get('lines'), list) else []
        for j, line in enumerate(lines, start=1):
            if not isinstance(line, dict) or line.get('nature') not in fmt.BANK_LEAF_NATURES:
                continue
            pcn = str(line.get('pcn', ''))
            if pcn.isdigit() and pcn not in leaves:
                problems.append(f'page {number} line {j}: pcn {pcn} is not a postable leaf of the year\'s chart'
                                + (f' (descend with pcn {pcn[:-1] or pcn})'
                                   if any(leaf.startswith(pcn) and leaf != pcn for leaf in leaves) else ''))
            # A sign comparison on the printed amount, not arithmetic: a fee is money out.
            if line.get('nature') == 'bank_fee' and fmt.is_decimal(line.get('amount')) and not str(line['amount']).startswith('-'):
                problems.append(f'page {number} line {j}: a bank_fee is money out; this amount is not negative')
        amounts = [line.get('amount') for line in lines if isinstance(line, dict)]
        if not (fmt.is_decimal(page.get('opening')) and fmt.is_decimal(page.get('closing'))
                and all(fmt.is_decimal(a) for a in amounts)):
            continue   # the format messages already name the bad value
        opening, closing = Decimal(page['opening']), Decimal(page['closing'])
        movement = sum((Decimal(a) for a in amounts), Decimal('0'))
        if opening + movement != closing:
            problems.append(f'page {number}: opening {_money(opening)}\n+ lines {_money(movement)}\n'
                            f'!= closing {_money(closing)} ({_money(abs(opening + movement - closing))})')
    return problems


def _payroll_rules(job: Job, work: dict[str, Any]) -> list[str]:
    problems = []
    contracts = job.contracts()
    if job.list('contracts') is None:
        problems.append('lists/contracts.json is missing: CONTRACTS were not supplied to this job')
    known_ids = {str(c.get('employee_id')) for c in contracts}
    known_names = {_norm(c.get('name')): c.get('employee_id') for c in contracts if c.get('name')}
    known_refs = {_norm(c.get('reference')): c.get('employee_id') for c in contracts if c.get('reference')}
    drafts = {str(c.get('employee_id')) for c in contracts if c.get('status') == 'draft'}
    codes = job.input_codes()
    if codes is None:
        problems.append('lists/input_codes.json is missing: INPUT_CODES were not supplied to this job')
    problems += _payroll_account_rules(job, work.get('accounts'))
    for i, person in enumerate(work.get('people') or [], start=1):
        if not isinstance(person, dict):
            continue
        known, new = person.get('employee_id'), person.get('new')
        label = f'employee {known}' if known not in (None, '') else (
            f'new {new.get("name")}' if isinstance(new, dict) and new.get('name') else f'person {i}')
        if known not in (None, '') and str(known) not in known_ids and job.list('contracts') is not None:
            problems.append(f'{label}: not in CONTRACTS; a person without a contract is new')
        if isinstance(new, dict) and _norm(new.get('name', '')) in known_names:
            problems.append(f'{label}: is in CONTRACTS as employee_id {known_names[_norm(new["name"])]}')
        reference = person.get('reference') or (new.get('reference') if isinstance(new, dict) else None)
        if known in (None, '') and reference and _norm(reference) in known_refs:
            problems.append(f'{label}: reference {reference} is in CONTRACTS as employee_id '
                            f'{known_refs[_norm(reference)]}; give that employee_id, this is not a new person')
        if person.get('facts') is not None and known not in (None, '') and str(known) not in drafts:
            problems.append(f'{label}: facts are only for a person whose contract in CONTRACTS is a draft')
        for j, item in enumerate(person.get('inputs') or [], start=1):
            if not isinstance(item, dict) or codes is None:
                continue
            code = item.get('code')
            if code not in codes[0]:
                problems.append(f'{label} input {j}: code {code!r} is not in INPUT_CODES')
            elif code in codes[1]:
                hours = item.get('hours')
                if not fmt.is_decimal(hours) or Decimal(hours) <= 0:
                    problems.append(f'{label} input {j}: {code} is a time code; give hours > 0')
            elif 'amount' not in item:
                problems.append(f'{label} input {j}: {code} needs an amount as printed')
    return problems


# PCN class of each payroll account: costs are class 6, what is owed is class 4
# (res_company.py account_requirements allows only those account kinds).
PAYROLL_ACCOUNT_CLASS = {'gross_salary_expense': '6', 'employer_contribution_expense': '6',
                         'net_salary_payable': '4', 'wage_withholding_payable': '4',
                         'social_security_payable': '4', 'benefit_clearing': '4'}


def _payroll_account_rules(job: Job, accounts: Any) -> list[str]:
    if not isinstance(accounts, dict):
        return []
    problems = []
    leaves = job.pcn_leaves()
    used = job.list('payroll_accounts')
    used = used if isinstance(used, dict) else {}
    for kind, pcn_class in PAYROLL_ACCOUNT_CLASS.items():
        pcn = accounts.get(kind)
        if not isinstance(pcn, str) or not pcn.isdigit():
            continue
        if used.get(kind) and pcn != str(used[kind]):
            problems.append(f'accounts.{kind}: this company already uses {used[kind]}; reuse it')
        elif not pcn.startswith(pcn_class):
            problems.append(f'accounts.{kind}: pcn {pcn} is not in class {pcn_class} (descend with pcn {pcn_class})')
        elif pcn not in leaves and not used.get(kind):
            problems.append(f'accounts.{kind}: pcn {pcn} is not a postable leaf of the year\'s chart'
                            + (f' (descend with pcn {pcn})' if any(leaf.startswith(pcn) for leaf in leaves) else ''))
    return problems


def _other_rules(job: Job, work: dict[str, Any]) -> list[str]:
    if work.get('reason') == 'duplicate' and work.get('duplicate_of') and _norm(work['duplicate_of']) not in job.posted():
        return [f'duplicate_of: {work["duplicate_of"]} is not in POSTED']
    return []


def check_document(job: Job, name: str) -> list[str]:
    if not job.has_result(name):
        return [f'results/{name}.json is missing: every attachment needs a result with its kind']
    try:
        data = job.result(name)
    except (OSError, ValueError) as error:
        return [f'results/{name}.json is not valid JSON: {error}']
    collector = fmt.validate_document(data, name)
    problems = list(collector.problems)
    problems += _citations(job, collector)
    if isinstance(data, dict) and isinstance(data.get('work'), dict) and not papers.is_set_aside(data):
        work, kind = data['work'], data.get('kind')
        if kind == 'invoice':
            problems += _invoice_rules(job, work)
        elif kind == 'bank_statement':
            problems += _bank_rules(job, name, work)
        elif kind == 'payroll':
            problems += _payroll_rules(job, work)
        elif kind == 'other':
            problems += _other_rules(job, work)
    return problems


# ---- company and reply -------------------------------------------------------------

def check_company(job: Job) -> list[str]:
    if not job.has_result('company'):
        return ['results/company.json is missing']
    try:
        data = job.result('company')
    except (OSError, ValueError) as error:
        return [f'results/company.json is not valid JSON: {error}']
    collector = fmt.validate_company(data)
    return collector.problems + _citations(job, collector)


def info_observations(job: Job) -> list[str]:
    """Texts of every info observation this job produced: results files and observations.json."""
    texts = []
    sources: list[Any] = []
    results_dir = job.dir / 'results'
    if results_dir.is_dir():
        for path in sorted(results_dir.glob('*.json')):
            if path.name == 'reply.json':
                continue
            try:
                data = _read_json(path)
            except (OSError, ValueError):
                continue
            if isinstance(data, dict):
                sources += data.get('observations') or []
    stored = job.dir / 'observations.json'
    if stored.is_file():
        try:
            data = _read_json(stored)
            sources += data if isinstance(data, list) else []
        except (OSError, ValueError):
            pass
    for obs in sources:
        if isinstance(obs, dict) and obs.get('audience') == 'info':
            texts.append(f'{obs.get("item", "")} {obs.get("text", "")}')
    return texts


def _figures(text: str) -> list[str]:
    return [m.group(0).strip() for m in FIGURE.finditer(DATE_TEXT.sub(' ', text))]


def _digits(figure: str) -> str:
    return re.sub(r'\D', '', figure).lstrip('0') or '0'


def _value(figure: str) -> Decimal | None:
    """The figure's magnitude, for comparing spellings of one Odoo number
    (Odoo's -468.0 and a reply's 468.00 EUR or 468,00 €). A lone separator before
    exactly three digits is a thousands separator; otherwise the last one is decimal."""
    number = re.sub(r"[^\d.,']", '', figure).replace("'", '')
    if not number or not number[0].isdigit():
        return None
    separators = [i for i, ch in enumerate(number) if ch in '.,']
    if separators:
        last = separators[-1]
        kinds = {number[i] for i in separators}
        if len(kinds) == 1 and (len(separators) > 1 or len(number) - last - 1 == 3):
            number = re.sub(r'[.,]', '', number)          # 1,171 · 1.171.000: thousands only
        else:
            number = re.sub(r'[.,]', '', number[:last]) + '.' + number[last + 1:]
    try:
        return abs(Decimal(number)).normalize()
    except ArithmeticError:
        return None


def _allowed(figure: str, digits: set[str], values: set[Decimal]) -> bool:
    value = _value(figure)
    return _digits(figure) in digits or (value is not None and value in values)


def client_observations(job: Job) -> list[dict[str, Any]]:
    out = []
    results_dir = job.dir / 'results'
    paths = sorted(results_dir.glob('*.json')) if results_dir.is_dir() else []
    stored = job.dir / 'observations.json'
    for path in [*paths, *([stored] if stored.is_file() else [])]:
        if path.name == 'reply.json':
            continue
        try:
            data = _read_json(path)
        except (OSError, ValueError):
            continue
        items = data.get('observations') if isinstance(data, dict) else data
        out += [o for o in items or [] if isinstance(o, dict) and o.get('audience') == 'client']
    return out


def check_reply(job: Job) -> list[str]:
    if not job.has_result('reply'):
        return ['results/reply.json is missing']
    try:
        data = job.result('reply')
    except (OSError, ValueError) as error:
        return [f'results/reply.json is not valid JSON: {error}']
    collector = fmt.validate_reply(data)
    problems = list(collector.problems)
    if problems:
        return problems
    expected = ((job.job.get('tenant') or {}).get('reply_language') or '').lower()
    if expected in fmt.REPLY_LANGUAGES and data['language'] != expected:
        problems.append(f'language: the client writes {expected}; the reply is {data["language"]}')
    text = f'{data["subject"]}\n{data["body"]}'
    questions = reply_brief(job)
    for match in sorted({m.group(0).lower() for m in INTERNAL_NAMES.finditer(text)}
                        | {m.group(0).lower() for m in REPLY_TOOLS.finditer(text)}):
        problems.append(f'names {match!r}: no model, story, tool or internal code in a client reply')
    for label in sorted({str(q.get('item') or '').strip() for q in questions}):
        if LABEL_ITEM.fullmatch(label) and re.search(rf'(?<![\w-]){re.escape(label)}(?![\w-])', text):
            problems.append(f'label {label!r}: an internal label; say it in plain words')
    # Figures the reply may quote: Odoo's and the documents', as the info lines and
    # the numbered questions state them.
    sources = info_observations(job) + [f'{q.get("item", "")} {q.get("text", "")}' for q in questions]
    figures = [f for line in sources for f in _figures(line)]
    digits = {_digits(f) for f in figures}
    values = {v for v in map(_value, figures) if v is not None}
    for figure in dict.fromkeys(_figures(text)):
        if not _allowed(figure, digits, values):
            problems.append(f'figure {figure!r} is not in the info lines; only figures from the info lines and the numbered questions may be quoted')
    # Every question is behind exactly one request of the mail, or kept out of it on purpose.
    known = {q['n'] for q in questions}
    given = [n for group in data['requests'] for n in group] + list(data['left_out'])
    for n in sorted(set(given) - known):
        problems.append(f'question {n} does not exist; the numbered questions are '
                        + (f'1 to {max(known)}' if known else 'none'))
    for n in sorted(n for n in set(given) & known if given.count(n) > 1):
        problems.append(f'question {n} is given more than once; one request, or left_out')
    for n in sorted(known - set(given)):
        problems.append(f'question {n} is behind no request and not in left_out')
    return problems


def reply_brief(job: Job) -> list[dict[str, Any]]:
    """The numbered questions the reply session was given (brief.json), else rebuilt the same way."""
    stored = brief.load(job.dir)
    if stored is not None:
        return stored
    try:
        rows = _read_json(job.dir / 'observations.json')
    except (OSError, ValueError):
        rows = []
    return brief.build([row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else [])


# ---- entry points ----------------------------------------------------------------

def check_story(story_id: str, job_dir: Path | str, attachment: str | None = None, *,
                workspace: Path | None = None, counter: PageCounter = page_count) -> CheckReport:
    """The story's acceptance, in code. documents: every attachment, or just `attachment`."""
    if story_id not in SESSION_STORIES:
        known = 'a code story; the runner checks its outcome' if story_id in STORY_IDS else 'not a story'
        raise ValueError(f'{story_id!r} is {known}; check runs for {", ".join(SESSION_STORIES)}')
    job = Job(Path(job_dir), workspace, counter)
    if story_id == 'documents':
        if attachment is not None and attachment not in job.attachments:
            raise ValueError(f'{attachment!r} is not an attachment of this mail')
        files = {name: check_document(job, name) for name in ([attachment] if attachment else job.attachments)}
    elif story_id == 'company':
        files = {'company.json': check_company(job)}
    else:
        files = {'reply.json': check_reply(job)}
    if story_id == 'documents' and attachment is None:
        for name in stray_results(job):
            files[name] = [f'results/{name} is not the result of a paper of this mail: only results/<paper>.json '
                           'belong in results/; move working files to work/']
    report = CheckReport(ok=True)
    for name, problems in files.items():
        if problems:
            report.failures += [{'file': name, 'check': p} for p in problems]
        else:
            report.accepted.append(name)
    report.ok = not report.failures
    return report


RESULT_FILES = ('company.json', 'reply.json', 'note.json')


def stray_results(job: Job) -> list[str]:
    """JSON files in results/ that are no paper's result: a session's working files."""
    folder = job.dir / 'results'
    if not folder.is_dir():
        return []
    return sorted(path.name for path in folder.glob('*.json')
                  if path.name not in RESULT_FILES and path.name[:-len('.json')] not in job.attachments)


def files_checked(story_id: str, job_dir: Path | str, attachment: str | None = None) -> list[str]:
    if story_id == 'documents':
        job = Job(Path(job_dir))
        return [attachment] if attachment else [*job.attachments, *stray_results(job)]
    return [f'{story_id}.json']


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1 or args[0] in ('-h', '--help'):
        print('usage: check <story | attachment>   stories: ' + ', '.join(SESSION_STORIES), file=sys.stderr)
        return 2
    job_dir = job_directory()
    target = args[0]
    story, attachment = (target, None) if target in STORY_IDS else ('documents', target)
    try:
        report = check_story(story, job_dir, attachment)
    except (OSError, ValueError) as error:
        print(f'check: {error}', file=sys.stderr)
        return 2
    files = files_checked(story, job_dir, attachment)
    print(report.render(files) if files else 'ok (no attachments)')
    return 0 if report.ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
