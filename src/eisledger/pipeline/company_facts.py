"""Write the company story's checked VAT filing regime into Odoo (Close page, section 4),
and turn every fact it could not establish into a question to the client.

Deterministic orchestration: the value and its evidence come from results/company.json,
already accepted by check. Odoo keeps an established regime; a different evidenced
value is kept for review, never overwritten.
"""
from __future__ import annotations

import json
from pathlib import Path

from .story import Observation, source_text

# results.VAT_REGIMES → res.company.l10n_lu_vat_filing_regime (l10n_lu_ecdf_base res_company.py:13-17)
ODOO_REGIME = {'annual': 'annual_only', 'quarterly': 'quarterly', 'monthly': 'monthly'}


def apply(client, job_dir: Path) -> list[Observation]:
    if client is None:
        return []
    path = Path(job_dir) / 'results' / 'company.json'
    if not path.is_file():
        return []
    fact = (json.loads(path.read_text()).get('facts') or {}).get('vat_regime')
    if not isinstance(fact, dict) or fact.get('value') not in ODOO_REGIME:
        return []
    wanted = ODOO_REGIME[fact['value']]
    evidence = source_text(fact.get('evidence'))[:500]
    companies = client.execute_kw('res.company', 'search_read', [[]],
                                  {'fields': ['id', 'l10n_lu_vat_filing_regime']})
    if len(companies) != 1:
        return [Observation('company', 'review', 'VAT filing regime',
                            'Expected exactly one Odoo company; the regime was not written.', evidence)]
    current = companies[0].get('l10n_lu_vat_filing_regime')
    if current == wanted:
        return []
    if current not in (None, False, 'unknown'):
        return [Observation('company', 'review', 'VAT filing regime',
                            f'Odoo has {current}; the evidence says {wanted}. Odoo was left unchanged.',
                            evidence)]
    client.execute_kw('res.company', 'write', [[companies[0]['id']],
                                                {'l10n_lu_vat_filing_regime': wanted}])
    return [Observation('company', 'info', 'VAT filing regime',
                        f'Recorded the VAT filing regime as {fact["value"]}.', evidence)]


# What the client is asked for, per fact of results.COMPANY_FACTS.
ASK = {'name': 'the legal name of the company',
       'rcs': 'the RCS number (an RCS extract shows it)',
       'vat': 'the VAT number (the VAT registration certificate shows it)',
       'vat_regime': 'how often VAT returns are filed: monthly, quarterly or annual',
       'fiscal_year': 'the first and last day of the financial year',
       'managers': 'the names of the managers',
       'company_size': 'the company size: micro, small, medium or large'}
LABEL = {'name': 'legal name', 'rcs': 'RCS number', 'vat': 'VAT number', 'vat_regime': 'VAT filing frequency',
         'fiscal_year': 'financial year', 'managers': 'managers', 'company_size': 'company size'}


def client_questions(job_dir: Path) -> list[Observation]:
    """One client question per fact answered cannot, and per fact whose sources disagree.
    The rest of the job does not wait for the answer."""
    path = Path(job_dir) / 'results' / 'company.json'
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return []
    out = []
    for fact in ASK:
        if fact in (data.get('cannot') or {}):
            out.append(Observation('company', 'client', LABEL[fact], f'Please send {ASK[fact]}.',
                                   'results/company.json cannot'))
    for conflict in data.get('conflicts') or []:
        fact = conflict.get('fact') if isinstance(conflict, dict) else None
        if fact in ASK:
            out.append(Observation('company', 'client', LABEL[fact],
                                   f'Your documents disagree on {ASK[fact]}: please confirm the right one.',
                                   'results/company.json conflicts'))
    return out
