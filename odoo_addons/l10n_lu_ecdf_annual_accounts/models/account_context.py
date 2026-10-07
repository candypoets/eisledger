"""Resolve account classification against the same effective-year PCN as reports."""
from collections import Counter

from odoo import models
from ..services.annual_xml import pcn_presentations, pcn_resolutions, pcn_tree


HEADING_ACCOUNT_ROWS = 5


class AccountContext(models.Model):
    _inherit = 'account.account'

    def _lu_pcn_resolution(self, year):
        result = {}
        codes = {account.id: account.lu_pcn_code or account.lu_default_pcn_code or account.code for account in self}
        resolutions = pcn_resolutions(year, set(codes.values()))
        opposite = {account.id: self.env['lu.annual.accounts']._opposite_balance_pcn(account) for account in self}
        try:
            presentations = pcn_presentations(year, {r.get('resolved_code') for r in resolutions.values()} | set(filter(None, opposite.values())))
        except (OSError, ValueError, KeyError):
            presentations = None
        for account in self:
            selected = codes[account.id]
            basis = 'explicit_override' if account.lu_pcn_code else 'native_default' if account.lu_default_pcn_code else 'account_code'
            row = {**resolutions[selected], 'basis': basis}
            if presentations is None:
                row['annual_presentation'] = {'state': 'unknown', 'reason': 'pcn_profile_unavailable'}
            elif row.get('resolved_code'):
                # Where balances on this account appear in the abbreviated annual accounts.
                row['annual_presentation'] = {'state': 'resolved', 'lines': presentations.get(row['resolved_code'], [])}
                if opposite[account.id]:
                    row['annual_presentation']['opposite_partner_balances'] = {
                        'pcn_code': opposite[account.id], 'lines': presentations.get(opposite[account.id], []),
                        'meaning': 'Per-partner balances on the opposite side of this account are presented on these lines.'}
            result[account.id] = row
        return result

    def _lu_pcn_navigation(self, year, prefix, company, limit):
        """One level of the official chart with this company's accounts placed on it.

        Accounts are placed by the same effective PCN resolution reports use, so an
        explicit override appears under its classified leaf, not its code prefix.
        Navigation lists nodes and counts; it never chooses an account.
        """
        tree = pcn_tree(year)
        requested = prefix
        state = 'pcn_node' if prefix in tree or prefix == '' else 'not_a_pcn_node'
        while prefix and prefix not in tree:
            prefix = prefix[:-1]
        node = tree.get(prefix)
        Account = self.with_context(active_test=False)
        fields = Account._fields
        domain = ([('company_ids', 'in', [company.id])] if 'company_ids' in fields
                  else [('company_id', '=', company.id)] if 'company_id' in fields else None)
        if domain is None:
            return {'state': 'unknown', 'reason': 'native_account_company_scope_unavailable', 'year': year}
        accounts = Account.search(domain, order='code, id')
        resolved = accounts._lu_pcn_resolution(year)
        deprecated = {account.id for account in accounts if account.deprecated} if 'deprecated' in fields else set()

        def under(code, account):
            leaf = resolved[account.id].get('resolved_code')
            return bool(leaf) and leaf.startswith(code)

        def placed(code):
            return [a for a in accounts if under(code, a)]

        children_codes = node['children'] if node else sorted(c for c, n in tree.items() if n['parent'] is None)
        presentations = pcn_presentations(year, set(children_codes) | ({prefix} if prefix else set()))

        def lines(code):
            # A node feeding a few statement lines names them; a broad heading such as a
            # class feeds many, so only its count is given rather than an arbitrary first line.
            items = presentations.get(code, [])
            shown = [f"{item['form']} {item['field']} {item['label']}" for item in items] if len(items) <= 3 else []
            return shown, len(items)

        children = []
        for code in children_codes:
            members = placed(code)
            shown, count = lines(code)
            children.append({'code': code, 'label': tree[code]['label'], 'postable': tree[code]['postable'],
                'has_children': bool(tree[code]['children']),
                'tenant_accounts': sum(a.id not in deprecated for a in members),
                'deprecated_accounts': sum(a.id in deprecated for a in members),
                'annual_lines': shown, 'annual_line_count': count})
        here_resolved = [a for a in (placed(prefix) if prefix else accounts)
                         if a.id not in deprecated and resolved[a.id].get('resolved_code')]
        # Unresolved accounts cannot be placed on the tree; they are listed by the code
        # the caller asked for, with the resolver's reason, rather than guessed onto a node.
        unplaced = [a for a in accounts if not resolved[a.id].get('resolved_code') and a.id not in deprecated
                    and (a.lu_pcn_code or a.lu_default_pcn_code or a.code or '').startswith(requested)]
        # A leaf, or a four-digit menu parent, lists its accounts (up to the page limit);
        # a broader heading lists them only when few remain, keeping one view bounded.
        threshold = limit if len(prefix) >= 4 else min(limit, HEADING_ACCOUNT_ROWS)
        list_accounts = bool(node) and (not node['children'] or len(here_resolved) <= threshold)
        path = []
        cursor = node
        while cursor:
            path.insert(0, {'code': cursor['code'], 'label': cursor['label']['EN']})
            cursor = tree.get(cursor['parent']) if cursor['parent'] else None
        result = {'state': 'resolved', 'year': year, 'requested_prefix': requested, 'requested_prefix_state': state,
            'node': ({'code': prefix, 'label': node['label'], 'postable': node['postable'],
                      'annual_lines': lines(prefix)[0]} if node else None),
            'path': path, 'children': children,
            'tenant_accounts_here': len(here_resolved),
            'account_ids': [a.id for a in here_resolved][:limit] if list_accounts else [],
            'accounts_has_more': list_accounts and len(here_resolved) > limit,
            'unplaced_accounts': {'count': len(unplaced),
                'by_reason': dict(sorted(Counter(resolved[a.id].get('reason') or 'unknown' for a in unplaced).items())),
                'accounts': [{'id': a.id, 'code': a.code, 'name': a.name, 'account_type': a.account_type,
                              'reason': resolved[a.id].get('reason')} for a in unplaced][:limit],
                'has_more': len(unplaced) > limit,
                'scope': 'Company accounts whose code starts with the requested prefix and resolve to no PCN leaf '
                         '(unmapped code, or a heading needing allocation to a leaf such as 106*/142/4311).'}}
        if not list_accounts:
            result['next_step'] = 'Select a child code to narrow; accounts are listed at a leaf or when few remain.'
        elif node['postable'] and not here_resolved:
            # Information only: whether and how to classify remains the operator's decision.
            taken = {account.code for account in accounts}
            free = next((code for code in (prefix.ljust(width, '0') for width in (6, 7, 8)) if code not in taken), None)
            result['no_company_account'] = {
                'leaf': prefix, 'free_resolving_code': free,
                'native_options': 'No active company account resolves to this leaf. '
                    + ('A new account with code ' + free + ' (the leaf followed by zeros) resolves here; ' if free else
                       'Every leaf-plus-zeros code is already used, including by deprecated accounts; ')
                    + 'any account can instead carry lu_pcn_code ' + prefix + '.'}
        return result

    def _lu_account_menu(self, year, company):
        """Official chart menu for invoice lines: kind > group > parent, with account counts.

        Purchases list classes 2, 3 and 6, sales class 7, each down to four-digit
        PCN parents (or shallower leaves). Counts are active company accounts placed
        by effective PCN resolution. Labels are official; nothing is selected here.
        """
        tree = pcn_tree(year)
        Account = self.with_context(active_test=False)
        fields = Account._fields
        domain = ([('company_ids', 'in', [company.id])] if 'company_ids' in fields
                  else [('company_id', '=', company.id)] if 'company_id' in fields else None)
        if domain is None:
            return {'state': 'unknown', 'reason': 'native_account_company_scope_unavailable', 'year': year}
        if 'deprecated' in fields:
            domain = domain + [('deprecated', '=', False)]
        accounts = Account.search(domain)
        leaves = [row.get('resolved_code') for row in accounts._lu_pcn_resolution(year).values() if row.get('resolved_code')]

        def count(code):
            return sum(1 for leaf in leaves if leaf.startswith(code))

        def parents(code):
            rows = []
            for child in tree[code]['children']:
                if len(child) >= 4 or not tree[child]['children']:
                    rows.append([child, tree[child]['label']['EN'], count(child)])
                else:
                    rows.extend(parents(child))
            return rows

        def kinds(classes):
            return [[kind, tree[kind]['label']['EN'], count(kind),
                     [[group, tree[group]['label']['EN'], count(group), parents(group) if tree[group]['children'] else []]
                      for group in tree[kind]['children']]]
                    for cls in classes for kind in tree[cls]['children']]

        return {'state': 'resolved', 'year': year,
                'format': '[code, official EN label, active company accounts, children]; kind > group > parent',
                'purchase': kinds(('2', '3', '6')), 'sale': kinds(('7',)),
                'next': 'Reuse this saved menu for later lines. inspect --candidates purchase|sale --chart PARENT '
                        '--accounting-date DATE --save NEW_FILE lists the accounts under a parent; other classes '
                        '(1, 4, 5) are reachable with --chart.'}
