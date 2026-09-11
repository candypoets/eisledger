# -*- coding: utf-8 -*-

import re
from collections import defaultdict
from decimal import Decimal

from odoo import api, models
from odoo.exceptions import UserError


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    @api.model
    def _get_lu_vat_tag_values(self, date_from, date_to, company_id=None):
        """Return Odoo Luxembourg tax-tag values using the tag sign."""
        domain = [
            ('date', '>=', date_from),
            ('date', '<=', date_to),
            ('parent_state', '=', 'posted'),
            ('tax_tag_ids', '!=', False),
        ]
        domain.append(('company_id', '=', company_id or self.env.company.id))
        domain += self._get_tax_exigible_domain()

        grid_values = defaultdict(lambda: Decimal("0"))
        move_lines = self.search(domain)

        for line in move_lines:
            balance = Decimal(str(line.balance))
            if line.tax_tag_invert:
                balance = -balance
            for tag in line.with_context(lang='en_US').tax_tag_ids:
                match = re.fullmatch(r"([+-])(\d{3})", (tag.name or "").strip())
                if not match:
                    if balance and tag.country_id.code == 'LU':
                        raise UserError('Unmapped nonzero Luxembourg tax tag on journal item %s (tag %s)' % (line.id, tag.id))
                    continue
                sign, field_id = match.groups()
                grid_values[field_id] += balance if sign == "+" else -balance

        return dict(grid_values)
