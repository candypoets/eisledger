"""jobs/<job_id>/lists/*.json: the reference lists code gives a job at its start.

Read once from Odoo (and the pinned PCN field list) before the first story, so
every session and every check sees the same lists. Mock mode (no Odoo client):
the Odoo lists are empty. Code only reads and counts here; no accounting figure
is produced.

pcn_leaves.json   {"year", "leaves": [{"code", "label"}]}   postable leaves of the year's chart
taxes.json        [{"id", "name", "type_tax_use", "description"}]
posted.json       [{"id", "name", "ref", "move_type", "partner", "date"}]
contracts.json    [{"employee_id", "name", "reference", "contract_id", "contract", "date_start", "date_end",
                    "status": "open"|"draft", "missing": [fact] (drafts only)}]
input_codes.json  [{"code", "name", "time"}]
accounts.json     [{"code", "pcn_leaf"}]   this company's accounts and the leaf each sits on
history.json      [{"partner", "partner_id", "vat", "leaves": {"<leaf>": count}}]
errors.json       [{"list", "error"}]   only when a list could not be read
"""
from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from typing import Any

LIST_NAMES = ('pcn_leaves', 'taxes', 'posted', 'contracts', 'input_codes', 'accounts', 'history',
              'payroll_accounts')
FORMS = Path(__file__).resolve().parents[3] / 'odoo_addons/l10n_lu_ecdf_base/resources/forms'
_INSTALLED_FORMS = Path('/opt/eisledger/odoo_addons/l10n_lu_ecdf_base/resources/forms')
INVOICE_TYPES = ['in_invoice', 'in_refund', 'out_invoice', 'out_refund']
# Input codes whose quantity is time: the session gives hours for these.
# Mirror of LU_TIME_COMPONENT_CODES (odoo_addons/eisledger_lu_payroll/models/lu_engine.py:128);
# the addon imports odoo, so it is copied here and pinned by tests/test_pipeline_lists.py.
TIME_CODES = frozenset({'LU_OVERTIME_BASE', 'LU_OVERTIME_PREMIUM', 'LU_SUNDAY_PREMIUM',
                        'LU_HOLIDAY_BASE', 'LU_HOLIDAY_PREMIUM', 'LU_NIGHT_PREMIUM',
                        'LU_UNEMPLOYMENT'})


def _forms_dir() -> Path:
    return FORMS if FORMS.is_dir() else _INSTALLED_FORMS


def pcn_year(job: dict[str, Any]) -> int:
    """The chart year: the job clock's year, else the newest pinned field list before it."""
    current = str((job.get('preparation_context') or {}).get('current_date') or '')
    years = sorted(int(m.group(1)) for path in _forms_dir().glob('CA_PLANCOMPTA-*.fieldlist')
                   if (m := re.fullmatch(r'CA_PLANCOMPTA-(\d{4})\.fieldlist', path.name)))
    if not years:
        raise FileNotFoundError('No pinned CA_PLANCOMPTA field list')
    wanted = int(current[:4]) if current[:4].isdigit() else years[-1]
    earlier = [year for year in years if year <= wanted]
    return earlier[-1] if earlier else years[0]


def pcn_leaves(year: int) -> list[dict[str, str]]:
    """Postable leaves, the same rule as annual_xml._pcn_leaf / pcn_tree postable."""
    root = ET.parse(_forms_dir() / f'CA_PLANCOMPTA-{year}.fieldlist').getroot()
    nodes: dict[str, str] = {}
    for line in root.findall('line'):
        code = line.get('num')
        if code and code.isdigit():
            nodes[code] = ' '.join((line.findtext('label/EN') or '').split())
    return [{'code': code, 'label': label} for code, label in nodes.items()
            if not code.startswith('106') and code != '142'
            and not any(other != code and other.startswith(code) for other in nodes)]


def _name(value: Any) -> str | None:
    if isinstance(value, (list, tuple)) and len(value) == 2:
        return value[1]
    return None


def _id(value: Any) -> int | None:
    if isinstance(value, (list, tuple)) and value and isinstance(value[0], int):
        return value[0]
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _taxes(client) -> list[dict[str, Any]]:
    rows = client.execute_kw('account.tax', 'search_read', [[('active', '=', True)]],
                             {'fields': ['name', 'type_tax_use', 'description'], 'order': 'id'})
    return [{'id': row['id'], 'name': row['name'], 'type_tax_use': row.get('type_tax_use'),
             'description': row.get('description') or None} for row in rows]


def _posted(client) -> list[dict[str, Any]]:
    rows = client.execute_kw('account.move', 'search_read',
                             [[('state', '=', 'posted'), ('move_type', 'in', INVOICE_TYPES)]],
                             {'fields': ['name', 'ref', 'move_type', 'partner_id', 'invoice_date'],
                              'order': 'invoice_date desc, id desc', 'limit': 5000})
    return [{'id': row['id'], 'name': row.get('name') or None, 'ref': row.get('ref') or None,
             'move_type': row['move_type'], 'partner': _name(row.get('partner_id')),
             'date': row.get('invoice_date') or None} for row in rows]


# hr.employee field holding the reference a contract prints for the person ("EMP-A"). The
# payroll story writes it; until Odoo has the field the column is empty.
EMPLOYEE_REFERENCE_FIELD = 'lu_employee_reference'
# What a draft contract may still miss: fact -> the hr.contract fields that state it.
DRAFT_CONTRACT_FIELDS = {'wage': ('wage',),
                         'hours': ('lu_standard_monthly_hours', 'lu_standard_weekly_hours'),
                         'scheme': ('lu_employment_scheme',),
                         'minimum_wage_status': ('lu_minimum_wage_status',)}


def _contracts(client) -> list[dict[str, Any]]:
    """Open contracts, and drafts with the facts each still misses (read, never judged here)."""
    available = client.execute_kw('hr.contract', 'fields_get', [], {'attributes': ['type']})
    extra = sorted({name for names in DRAFT_CONTRACT_FIELDS.values() for name in names if name in available})
    rows = client.execute_kw('hr.contract', 'search_read', [[('state', 'in', ['draft', 'open'])]],
                             {'fields': ['name', 'employee_id', 'date_start', 'date_end', 'state', *extra],
                              'order': 'employee_id, date_start'})
    references: dict[int, str] = {}
    employee_ids = sorted({_id(row.get('employee_id')) for row in rows} - {None})
    if employee_ids and EMPLOYEE_REFERENCE_FIELD in client.execute_kw(
            'hr.employee', 'fields_get', [], {'attributes': ['type']}):
        for employee in client.execute_kw('hr.employee', 'read', [employee_ids],
                                          {'fields': [EMPLOYEE_REFERENCE_FIELD]}):
            if employee.get(EMPLOYEE_REFERENCE_FIELD):
                references[employee['id']] = str(employee[EMPLOYEE_REFERENCE_FIELD])
    out = []
    for row in rows:
        employee_id = _id(row.get('employee_id'))
        item = {'employee_id': employee_id, 'name': _name(row.get('employee_id')),
                'reference': references.get(employee_id),
                'contract_id': row['id'], 'contract': row.get('name') or None,
                'date_start': row.get('date_start') or None, 'date_end': row.get('date_end') or None,
                'status': row.get('state') or 'open'}
        if item['status'] == 'draft':
            item['missing'] = [fact for fact, names in DRAFT_CONTRACT_FIELDS.items()
                               if not any(row.get(name) not in (None, False, '', 0, 0.0, 'unknown')
                                          for name in names)]
        out.append(item)
    return out


def _input_codes(client) -> list[dict[str, Any]]:
    rows = client.execute_kw('hr.rule.input', 'search_read', [[('code', '=like', 'LU\\_%')]],
                             {'fields': ['code', 'name'], 'order': 'code'})
    seen: dict[str, dict[str, Any]] = {}
    for row in rows:
        code = row.get('code')
        if isinstance(code, str) and code not in seen:
            seen[code] = {'code': code, 'name': row.get('name') or code,
                          'time': code in TIME_CODES}
    return list(seen.values())


def leaf_of_account(code: str | None, lu_pcn_code: str | None) -> str | None:
    """Inverse of 'leaf → account: lu_pcn_code, else leaf + zeros'."""
    if lu_pcn_code:
        return str(lu_pcn_code)
    if not code or not str(code).isdigit():
        return None
    return str(code).rstrip('0') or None


def _accounts(client) -> list[dict[str, Any]]:
    fields = ['code']
    if 'lu_pcn_code' in client.execute_kw('account.account', 'fields_get', [], {'attributes': ['type']}):
        fields.append('lu_pcn_code')
    rows = client.execute_kw('account.account', 'search_read', [[]], {'fields': fields, 'order': 'code'})
    return [{'code': row['code'], 'pcn_leaf': leaf_of_account(row.get('code'), row.get('lu_pcn_code'))}
            for row in rows if row.get('code')]


def _history(client) -> list[dict[str, Any]]:
    """Partner → PCN leaf counts over posted invoice lines (counts only, no amounts)."""
    lines = client.execute_kw('account.move.line', 'search_read',
                              [[('parent_state', '=', 'posted'), ('move_id.move_type', 'in', INVOICE_TYPES),
                                ('display_type', '=', 'product'), ('partner_id', '!=', False)]],
                              {'fields': ['partner_id', 'account_id'], 'limit': 20000})
    account_ids = sorted({_id(line.get('account_id')) for line in lines} - {None})
    accounts = {}
    if account_ids:
        fields = ['code']
        available = client.execute_kw('account.account', 'fields_get', [], {'attributes': ['type']})
        if 'lu_pcn_code' in available:
            fields.append('lu_pcn_code')
        for row in client.execute_kw('account.account', 'read', [account_ids], {'fields': fields}):
            accounts[row['id']] = leaf_of_account(row.get('code'), row.get('lu_pcn_code'))
    counts: dict[int, Counter] = {}
    names: dict[int, str] = {}
    for line in lines:
        partner = _id(line.get('partner_id'))
        leaf = accounts.get(_id(line.get('account_id')))
        if partner is None or leaf is None:
            continue
        names[partner] = _name(line.get('partner_id')) or str(partner)
        counts.setdefault(partner, Counter())[leaf] += 1
    vats = {}
    if counts:
        for row in client.execute_kw('res.partner', 'read', [sorted(counts)], {'fields': ['vat']}):
            vats[row['id']] = row.get('vat') or None
    return [{'partner': names[partner], 'partner_id': partner, 'vat': vats.get(partner),
             'leaves': dict(counter.most_common())}
            for partner, counter in sorted(counts.items(), key=lambda item: names[item[0]])]


# kind -> res.company field (eisledger_lu_payroll res_company.py).
PAYROLL_ACCOUNT_FIELDS = {
    'gross_salary_expense': 'lu_salary_expense_account_id',
    'employer_contribution_expense': 'lu_employer_contribution_expense_account_id',
    'net_salary_payable': 'lu_net_salary_payable_account_id',
    'wage_withholding_payable': 'lu_withholding_payable_account_id',
    'social_security_payable': 'lu_social_security_payable_account_id',
    'benefit_clearing': 'lu_benefit_clearing_account_id',
}


def _payroll_accounts(client) -> dict[str, str]:
    """kind -> the PCN leaf of the payroll account the company already has (set ones only)."""
    rows = client.execute_kw('res.company', 'search_read', [[]],
                             {'fields': list(PAYROLL_ACCOUNT_FIELDS.values()), 'limit': 1})
    company = rows[0] if rows else {}
    ids = {kind: _id(company.get(field)) for kind, field in PAYROLL_ACCOUNT_FIELDS.items()}
    wanted = sorted({i for i in ids.values() if i is not None})
    if not wanted:
        return {}
    fields = ['code']
    if 'lu_pcn_code' in client.execute_kw('account.account', 'fields_get', [], {'attributes': ['type']}):
        fields.append('lu_pcn_code')
    leaves = {row['id']: leaf_of_account(row.get('code'), row.get('lu_pcn_code'))
              for row in client.execute_kw('account.account', 'read', [wanted], {'fields': fields})}
    return {kind: leaves[i] for kind, i in ids.items() if i is not None and leaves.get(i)}


READERS = {'taxes': _taxes, 'posted': _posted, 'contracts': _contracts,
           'input_codes': _input_codes, 'accounts': _accounts, 'history': _history,
           'payroll_accounts': _payroll_accounts}


def write_lists(job_dir: Path, job: dict[str, Any], client=None) -> dict[str, Any]:
    """Write lists/*.json once per job; an existing lists/ folder (resume) is kept."""
    folder = Path(job_dir) / 'lists'
    if folder.is_dir() and all((folder / f'{name}.json').exists() for name in LIST_NAMES):
        return load_lists(job_dir)
    folder.mkdir(parents=True, exist_ok=True)
    errors = []
    values: dict[str, Any] = {}
    try:
        year = pcn_year(job)
        values['pcn_leaves'] = {'year': year, 'leaves': pcn_leaves(year)}
    except (OSError, ET.ParseError, ValueError) as exc:
        values['pcn_leaves'] = {'year': None, 'leaves': []}
        errors.append({'list': 'pcn_leaves', 'error': type(exc).__name__})
    for name, reader in READERS.items():
        values[name] = {} if name == 'payroll_accounts' else []
        if client is None:
            continue
        try:
            values[name] = reader(client)
        except Exception as exc:  # an uninstalled module or missing field: an empty list
            errors.append({'list': name, 'error': type(exc).__name__})
    for name in LIST_NAMES:
        (folder / f'{name}.json').write_text(
            json.dumps(values[name], ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    if errors:
        (folder / 'errors.json').write_text(json.dumps(errors, indent=1) + '\n', encoding='utf-8')
    return values


def load_lists(job_dir: Path) -> dict[str, Any]:
    folder = Path(job_dir) / 'lists'
    return {name: json.loads((folder / f'{name}.json').read_text(encoding='utf-8'))
            for name in LIST_NAMES if (folder / f'{name}.json').exists()}
