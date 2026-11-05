"""Write the company story's checked VAT filing regime into Odoo (Close page, section 4).

Deterministic orchestration: the value and its evidence come from results/company.json,
already accepted by check. Odoo keeps an established regime; a different evidenced
value is kept for review, never overwritten.
"""
from __future__ import annotations

import json
from pathlib import Path

from .story import Observation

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
    evidence = json.dumps(fact.get('evidence'), ensure_ascii=False)[:500]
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
