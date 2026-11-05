"""`pcn`: descend the official Luxembourg chart (PCN) one level at a time.

Design: FigCraft page "PCN tree · proposal". Plain read-only code, no model.

    $ pcn            the classes
    $ pcn 6 7        the children of 6 and of 7 (a batch: every line's next node)

One line per child, "code Label". A postable leaf also shows this tenant's
account(s) on it ("→ 612230") or "→ none yet", from jobs/<job_id>/lists/accounts.json.

The chart is read from the pinned CA_PLANCOMPTA-<year>.fieldlist shipped with the
l10n_lu_ecdf_base addon. annual_xml.pcn_tree (annual_xml.py:82) imports Odoo, which
the agent container does not have, so this is a small reader of the same file with
the same parent and postable-leaf rules (annual_xml.py:44 _pcn_leaf, :82 pcn_tree).
"""
from __future__ import annotations

import json
import os
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterable

SUPPORTED_YEARS = range(2023, 2027)   # profiles.load_profile accepts the same years
FORMS_RELATIVE = Path('odoo_addons/l10n_lu_ecdf_base/resources/forms')


def forms_directory() -> Path:
    """The pinned eCDF forms: EISLEDGER_PCN_FORMS, the repository, or the agent image."""
    candidates = []
    if os.getenv('EISLEDGER_PCN_FORMS'):
        candidates.append(Path(os.environ['EISLEDGER_PCN_FORMS']))
    candidates.append(Path(__file__).resolve().parents[3] / FORMS_RELATIVE)   # src checkout
    candidates.append(Path('/opt/eisledger') / FORMS_RELATIVE)                  # Dockerfile.agent
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    raise FileNotFoundError('PCN field lists not found; set EISLEDGER_PCN_FORMS')


def pcn_leaf(nodes: Iterable[str], code: str) -> tuple[str | None, str | None]:
    """annual_xml._pcn_leaf: the postable leaf an account code resolves to, or a problem.

    A code resolves to the longest chart node equal to it or to it plus trailing zeros
    (612230 → 61223). Headings, 106* and 142 are not postable.
    """
    nodes = list(nodes)
    code = str(code)
    candidates = [n for n in nodes if code == n or (code.startswith(n) and set(code[len(n):]) == {'0'})]
    if not candidates:
        return None, 'unmapped_code'
    node = max(candidates, key=len)
    if node.startswith('106') or node == '142' or any(n != node and n.startswith(node) for n in nodes):
        return None, 'leaf_allocation_or_unclosed_balance_required'
    return node, None


@lru_cache(maxsize=8)
def pcn_tree(year: int) -> dict[str, dict[str, Any]]:
    """Same shape as annual_xml.pcn_tree: code → level, label {EN, FR}, parent, children, postable."""
    if int(year) not in SUPPORTED_YEARS:
        raise ValueError(f'No official PCN for {year}; supported: {SUPPORTED_YEARS.start}-{SUPPORTED_YEARS.stop - 1}')
    root = ET.parse(forms_directory() / f'CA_PLANCOMPTA-{int(year)}.fieldlist').getroot()
    nodes: dict[str, dict[str, Any]] = {}
    for line in root.findall('line'):
        code = line.get('num')
        if not code or not code.isdigit():
            continue
        nodes[code] = {'code': code, 'level': int(line.get('level') or 0),
                       'label': {lang: ' '.join((line.findtext(f'label/{lang}') or '').split()) for lang in ('EN', 'FR')},
                       'parent': None, 'children': []}
    for code, node in nodes.items():
        parents = [other for other in nodes if other != code and code.startswith(other)]
        if parents:
            node['parent'] = max(parents, key=len)
            nodes[node['parent']]['children'].append(code)
    for node in nodes.values():
        node['children'].sort()
        _, problem = pcn_leaf(nodes, node['code'])
        node['postable'] = problem is None
    return nodes


def postable_leaves(year: int) -> list[str]:
    return sorted(code for code, node in pcn_tree(year).items() if node['postable'])


def account_leaf(account: dict[str, Any], nodes: Iterable[str]) -> str | None:
    """Leaf of a tenant account: lu_pcn_code override, else lu_default_pcn_code (bank/cash),
    else its own code, resolved like reports do (account_context.py:14-37, account_reporting.py:48-50)."""
    selected = account.get('lu_pcn_code') or account.get('lu_default_pcn_code') or account.get('code')
    if not selected:
        return None
    leaf, _ = pcn_leaf(nodes, str(selected))
    return leaf


# ---- job data --------------------------------------------------------------------

def job_directory() -> Path:
    """The job folder the tools may read: EISLEDGER_JOB_DIR, else the container mount."""
    if os.getenv('EISLEDGER_JOB_DIR'):
        return Path(os.environ['EISLEDGER_JOB_DIR'])
    if Path('/run/job').is_dir():
        return Path('/run/job')
    return Path.cwd()


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None


def job_year(job_dir: Path | None) -> int:
    """lists/pcn_leaves.json "year", else job.json "pcn_year", else the latest pinned chart."""
    if job_dir is not None:
        leaves = _read_json(job_dir / 'lists' / 'pcn_leaves.json')
        if isinstance(leaves, dict) and str(leaves.get('year', '')).isdigit():
            return int(leaves['year'])
        job = _read_json(job_dir / 'job.json')
        if isinstance(job, dict) and str(job.get('pcn_year', '')).isdigit():
            return int(job['pcn_year'])
    return min(date.today().year, SUPPORTED_YEARS.stop - 1)


def tenant_accounts(job_dir: Path | None, year: int) -> dict[str, list[str]] | None:
    """leaf → account codes, from lists/accounts.json: [{"code", "pcn_leaf"}].

    An entry without pcn_leaf is resolved from lu_pcn_code / lu_default_pcn_code / code.
    None when the job has no accounts list (nothing is shown then).
    """
    if job_dir is None:
        return None
    data = _read_json(job_dir / 'lists' / 'accounts.json')
    if not isinstance(data, list):
        return None
    nodes = pcn_tree(year)
    out: dict[str, list[str]] = {}
    for account in data:
        if not isinstance(account, dict) or not account.get('code'):
            continue
        leaf = account.get('pcn_leaf') or account_leaf(account, nodes)
        if leaf:
            out.setdefault(str(leaf), []).append(str(account['code']))
    for codes in out.values():
        codes.sort()
    return out


# ---- descent ---------------------------------------------------------------------

@dataclass
class PcnChild:
    code: str
    label: str
    postable: bool
    heading: bool                         # has children: descend further
    accounts: list[str] | None = None     # this tenant's accounts on a postable leaf


@dataclass
class PcnLevel:
    code: str                             # '' for the classes
    label: str
    state: str                            # 'node' · 'leaf' · 'unknown'
    children: list[PcnChild] = field(default_factory=list)
    accounts: list[str] | None = None     # when the code itself is a leaf


def pcn_children(year: int, codes: Iterable[str] = (), accounts: dict[str, list[str]] | None = None) -> list[PcnLevel]:
    """The children of each code (the classes when no code is given). English labels."""
    tree = pcn_tree(year)

    def child(code: str) -> PcnChild:
        node = tree[code]
        return PcnChild(code=code, label=node['label']['EN'], postable=node['postable'],
                        heading=bool(node['children']),
                        accounts=(accounts.get(code, []) if accounts is not None and node['postable'] else None))

    codes = [str(c).strip() for c in codes]
    if not codes:
        classes = sorted((c for c, n in tree.items() if n['parent'] is None), key=lambda c: (len(c), c))
        return [PcnLevel(code='', label='classes', state='node', children=[child(c) for c in classes])]
    levels = []
    for code in codes:
        node = tree.get(code)
        if node is None:
            levels.append(PcnLevel(code=code, label='', state='unknown'))
        elif not node['children']:
            levels.append(PcnLevel(code=code, label=node['label']['EN'], state='leaf',
                                   accounts=(accounts.get(code, []) if accounts is not None and node['postable'] else None)))
        else:
            levels.append(PcnLevel(code=code, label=node['label']['EN'], state='node',
                                   children=[child(c) for c in node['children']]))
    return levels


def _arrow(accounts: list[str] | None) -> str:
    if accounts is None:
        return ''
    return ' → ' + (', '.join(accounts) if accounts else 'none yet')


def render(levels: list[PcnLevel]) -> str:
    blocks = []
    for level in levels:
        if level.state == 'unknown':
            blocks.append(f'{level.code} is not a PCN code of this year')
        elif level.state == 'leaf':
            blocks.append(f'{level.code} {level.label} is a leaf{_arrow(level.accounts)}')
        else:
            lines = []
            for c in level.children:
                note = '' if c.postable or c.heading else ' (not postable)'
                lines.append(f'{c.code} {c.label}{note}{_arrow(c.accounts) if c.postable else ""}')
            blocks.append('\n'.join(lines))
    return '\n\n'.join(blocks)


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if any(a in ('-h', '--help') for a in args):
        print('usage: pcn [CODE ...]   children of each code; no code: the classes')
        return 0
    job_dir = job_directory()
    year = job_year(job_dir)
    try:
        levels = pcn_children(year, args, tenant_accounts(job_dir, year))
    except (OSError, ValueError) as error:
        print(f'pcn: {error}', file=sys.stderr)
        return 2
    print(render(levels))
    return 1 if any(level.state == 'unknown' for level in levels) else 0


if __name__ == '__main__':
    raise SystemExit(main())
