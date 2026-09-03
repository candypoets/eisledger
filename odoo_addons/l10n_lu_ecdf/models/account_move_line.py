# -*- coding: utf-8 -*-

import re
from collections import defaultdict
from decimal import Decimal

from odoo import api, models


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
        if company_id:
            domain.append(('company_id', '=', company_id))

        grid_values = defaultdict(lambda: Decimal("0"))
        move_lines = self.search(domain)

        for line in move_lines:
            balance = Decimal(str(line.balance))
            for tag in line.tax_tag_ids:
                match = re.fullmatch(r"([+-])(\d{3})", (tag.name or "").strip())
                if not match:
                    continue
                sign, field_id = match.groups()
                grid_values[field_id] += balance if sign == "+" else -balance

        return {field_id: float(value) for field_id, value in grid_values.items()}

    @api.model
    def _get_lu_vat_grid_values(self, date_from, date_to, company_id=None):
        """Backward-compatible signed-tag view used by older scripts."""
        values = self._get_lu_vat_tag_values(date_from, date_to, company_id)
        return {f"+{field_id}": amount for field_id, amount in values.items()}
