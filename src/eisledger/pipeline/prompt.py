"""PROMPT.md + story reference: code fills every {field}; the model gets no other task text.

Templates live in agent_context/pipeline/. Filling is one pass over the template
only, so a "{field}" inside client text (mail body, file names) is never expanded.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from . import prd as prd_file
from .story import Observation

FIELD = re.compile(r'\{([a-z_]+)\}')
_REPO_CONTEXT = Path(__file__).resolve().parents[3] / 'agent_context' / 'pipeline'
_INSTALLED_CONTEXT = Path('/opt/eisledger/agent_context/pipeline')
REFERENCES = ('company', 'documents', 'reply')
LANGUAGES = {'en': 'English', 'fr': 'French', 'de': 'German', 'lb': 'Luxembourgish'}
COMPANY_FACTS = ('name', 'rcs', 'vat', 'vat_regime', 'fiscal_year', 'managers', 'company_size')


def context_dir() -> Path:
    return _INSTALLED_CONTEXT if _INSTALLED_CONTEXT.is_dir() else _REPO_CONTEXT


def template(name: str) -> str:
    return (context_dir() / name).read_text(encoding='utf-8').rstrip('\n')


from . import brief  # noqa: E402

def fill(text: str, values: dict[str, str]) -> str:
    """Replace every {field}; an unknown field is an error, never left for the model."""
    missing = sorted({name for name in FIELD.findall(text) if name not in values})
    if missing:
        raise KeyError('Unfilled prompt fields: ' + ', '.join(missing))
    return FIELD.sub(lambda match: values[match.group(1)], text)


def _compact(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'))


def _message(job: dict[str, Any]) -> dict[str, Any]:
    return job.get('message') or {}


def mail_body(job: dict[str, Any]) -> str:
    message = _message(job)
    return str(message.get('body') or message.get('body_text') or '').strip() or '(empty)'


def odoo_company_facts(client) -> dict[str, Any]:
    """The company facts Odoo already holds, as plain values (no evidence claims)."""
    if client is None:
        return {}
    from ..company import ODOO_COMPANY_FIELDS
    rows = client.execute_kw('res.company', 'search_read', [[]],
                             {'fields': list(ODOO_COMPANY_FIELDS), 'limit': 2})
    if len(rows) != 1:
        return {}
    row = rows[0]
    facts: dict[str, Any] = {}
    if row.get('name'):
        facts['name'] = row['name']
    if row.get('company_registry'):
        facts['rcs'] = row['company_registry']
    if row.get('vat'):
        facts['vat'] = row['vat']
    regime = row.get('l10n_lu_vat_filing_regime')
    if regime in ('annual', 'quarterly', 'monthly'):
        facts['vat_regime'] = regime
    elif regime == 'annual_only':
        facts['vat_regime'] = 'annual'
    if row.get('fiscalyear_last_day') and row.get('fiscalyear_last_month'):
        facts['fiscal_year'] = f'ends on day {row["fiscalyear_last_day"]} of month {row["fiscalyear_last_month"]}'
    return facts


def company_values(job: dict[str, Any], odoo_facts: dict[str, Any]) -> dict[str, str]:
    missing = [fact for fact in COMPANY_FACTS if fact not in odoo_facts]
    return {'odoo_facts': _compact(odoo_facts) if odoo_facts else '(none)',
            'missing_facts': ', '.join(missing) if missing else '(none)',
            'mail_body': mail_body(job)}


def company_summary(company: dict[str, Any]) -> str:
    facts = company.get('facts') if isinstance(company, dict) else None
    if not isinstance(facts, dict):
        return '(unknown)'
    summary = {}
    for fact in ('name', 'vat_regime', 'fiscal_year'):
        value = facts.get(fact)
        summary[fact] = value.get('value') if isinstance(value, dict) and 'value' in value else None
    return _compact(summary)


def _history_lines(history: list[dict[str, Any]]) -> str:
    lines = []
    for row in history or []:
        leaves = ' · '.join(f'{leaf} ×{count}' for leaf, count in (row.get('leaves') or {}).items())
        lines.append(f'{row.get("partner")}   {leaves}')
    return ('\n' + '\n'.join(lines)) if lines else '(no posted history)'


def documents_values(job: dict[str, Any], company: dict[str, Any], lists: dict[str, Any],
                     attachments: list[str]) -> dict[str, str]:
    return {'company': company_summary(company), 'mail_body': mail_body(job),
            'history': _history_lines(lists.get('history', [])),
            'contracts': _compact(lists.get('contracts', [])),
            'input_codes': _compact([row.get('code') for row in lists.get('input_codes', [])]),
            'payroll_accounts': _compact(lists.get('payroll_accounts') or {}) if lists.get('payroll_accounts')
                                else '(none set yet)',
            'taxes': _compact(lists.get('taxes', [])),
            'posted': _compact(lists.get('posted', [])),
            'attachments': _compact(attachments) if attachments else '(none)'}


def _lines(observations: list[Observation]) -> str:
    return '\n'.join(f'- {item.item}: {item.text}' + (f' ({item.source})' if item.source else '')
                     for item in observations) or '(none)'


def reply_values(job: dict[str, Any], company: dict[str, Any], observations: list[Observation],
                 stopped: str) -> dict[str, str]:
    message = _message(job)
    tenant = job.get('tenant') or {}
    language = LANGUAGES.get(tenant.get('reply_language') or '', None)
    facts = company.get('facts') if isinstance(company, dict) else None
    name = facts.get('name', {}).get('value') if isinstance(facts, dict) and isinstance(facts.get('name'), dict) else None
    return {'language': language or "the language of the client's mail",
            'company_name': str(name or tenant.get('legal_name') or '(unknown)'),
            'request': _compact({'subject': message.get('subject') or '', 'body': mail_body(job)}),
            'info': _lines([o for o in observations if o.audience == 'info']),
            # One numbered line per question (brief.py); the runner writes the same list to brief.json.
            'questions': brief.lines(brief.build(observations)),
            'stopped': stopped}


def story_text(item: dict[str, Any]) -> str:
    shown = {key: item[key] for key in ('id', 'goal', 'acceptance', 'tries', 'max_tries') if key in item}
    return json.dumps(shown, ensure_ascii=False, indent=1)


def build_prompt(prd: dict[str, Any], story_id: str, progress: list[dict[str, Any]],
                 reference_values: dict[str, str], *, footer: str = '') -> str:
    item = prd_file.story(prd, story_id)
    reference = fill(template(f'{story_id}.md'), reference_values) if story_id in REFERENCES else '(none)'
    text = fill(template('PROMPT.md'), {
        'preamble': template('preamble.md'), 'story_id': story_id, 'story': story_text(item),
        'progress': json.dumps(progress, ensure_ascii=False, indent=1) if progress else '(none yet)',
        'reference': reference})
    return text + ('\n\n' + footer if footer else '')

