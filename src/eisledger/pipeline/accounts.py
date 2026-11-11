"""PCN leaf -> tenant account (design: PCN tree page, "Stage 2 maps leaf -> tenant account").

An account is placed on a leaf by the same effective code the LU reports use
(account_context.py:16, annual_xml.py _pcn_leaf): lu_pcn_code, else the native
default lu_default_pcn_code, else the account code, where a code equals the leaf
or is the leaf followed by zeros. When no active account sits on the leaf, a new
account takes the first free leaf-plus-zeros code of 6, 7 or 8 digits
(account_context.py:120-124), e.g. 61223 -> 612230. The model never sees Odoo ids.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ACCOUNT_FIELDS = ['code', 'name', 'lu_pcn_code', 'lu_default_pcn_code', 'deprecated']

# Odoo account kind for a new account, by PCN class. Only the classes an invoice
# line may carry (purchases 2, 3, 6; sales 7) are created; anything else is left
# to a person rather than guessed.
ACCOUNT_TYPE_BY_CLASS = {'2': 'asset_fixed', '3': 'asset_current', '6': 'expense', '7': 'income'}


class LeafUnmapped(ValueError):
    """The leaf cannot be given an account by code; the reason is plain words."""


def effective_code(account: dict[str, Any]) -> str:
    return str(account.get('lu_pcn_code') or account.get('lu_default_pcn_code') or account.get('code') or '')


def resolves_to(code: str, leaf: str) -> bool:
    return code == leaf or (code.startswith(leaf) and set(code[len(leaf):]) == {'0'})


def placed_on_leaf(accounts: list[dict[str, Any]], leaf: str) -> list[dict[str, Any]]:
    """Active accounts on the leaf, explicit overrides first, then by code."""
    placed = [a for a in accounts if not a.get('deprecated') and resolves_to(effective_code(a), leaf)]
    return sorted(placed, key=lambda a: (a.get('lu_pcn_code') != leaf, str(a.get('code') or ''), a.get('id', 0)))


def free_code(accounts: list[dict[str, Any]], leaf: str) -> str | None:
    taken = {str(a.get('code') or '') for a in accounts}   # deprecated codes stay taken
    return next((code for code in (leaf.ljust(width, '0') for width in (6, 7, 8)) if code not in taken), None)


def leaf_labels(job_dir: Path) -> dict[str, str]:
    """Official labels from lists/pcn_leaves.json when code wrote it; tolerant of its shape."""
    path = Path(job_dir) / 'lists' / 'pcn_leaves.json'
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return {}
    rows = data.get('leaves', data) if isinstance(data, dict) else data
    labels = {}
    for row in rows if isinstance(rows, list) else []:
        if isinstance(row, dict) and row.get('code'):
            label = row.get('label')
            if isinstance(label, dict):
                label = label.get('EN') or label.get('FR')
            if label:
                labels[str(row['code'])] = str(label)
    return labels


class AccountMap:
    """Reads the tenant's accounts once per story run; creates a leaf account when needed."""

    def __init__(self, client: Any, labels: dict[str, str] | None = None):
        self.client = client
        self.labels = labels or {}
        self._accounts: list[dict[str, Any]] | None = None
        self.created: list[dict[str, Any]] = []

    def accounts(self) -> list[dict[str, Any]]:
        if self._accounts is None:
            self._accounts = list(self.client.execute_kw('account.account', 'search_read', [[]],
                {'fields': ACCOUNT_FIELDS, 'context': {'active_test': False}}))
        return self._accounts

    def account_for(self, leaf: str, account_type: str | None = None) -> int:
        """account_type: the kind of a new account when the caller knows it (payroll's six)."""
        leaf = str(leaf or '').strip()
        if not leaf.isdigit():
            raise LeafUnmapped(f'PCN leaf {leaf!r} is not a chart code')
        placed = placed_on_leaf(self.accounts(), leaf)
        if placed:
            return int(placed[0]['id'])
        account_type = account_type or ACCOUNT_TYPE_BY_CLASS.get(leaf[0])
        if not account_type:
            raise LeafUnmapped(f'PCN leaf {leaf} has no account and its class is not one an invoice line opens')
        code = free_code(self.accounts(), leaf)
        if not code:
            raise LeafUnmapped(f'PCN leaf {leaf} has no account and every leaf-plus-zeros code is taken')
        values = {'code': code, 'name': self.labels.get(leaf) or f'PCN {leaf}', 'account_type': account_type}
        new_id = int(self.client.execute_kw('account.account', 'create', [values]))
        row = {'id': new_id, **values, 'lu_pcn_code': False, 'lu_default_pcn_code': False, 'deprecated': False}
        self.accounts().append(row)
        self.created.append({'id': new_id, 'code': code, 'leaf': leaf})
        return new_id
