from __future__ import annotations

from odoo import _, api, models
from odoo.exceptions import AccessError, UserError


def _require_payroll_configuration_manager(recordset):
    """Enforce the effective (not merely view-level) configuration boundary."""

    if not recordset.env.user.has_group("payroll.group_payroll_manager"):
        raise AccessError(
            _("Only payroll managers may modify payroll calculation configuration.")
        )


class HrPayrollStructure(models.Model):
    _inherit = "hr.payroll.structure"

    @api.model_create_multi
    def create(self, values_list):
        _require_payroll_configuration_manager(self)
        return super().create(values_list)

    def write(self, values):
        _require_payroll_configuration_manager(self)
        return super().write(values)

    def unlink(self):
        _require_payroll_configuration_manager(self)
        payslips = self.env["hr.payslip"].sudo()
        contracts = self.env["hr.contract"].sudo()
        rulesets = self.env["eisledger.lu.payroll.ruleset"].sudo()
        structures = self.env["hr.payroll.structure"].sudo()
        for structure in self:
            is_luxembourg = (
                structure.company_id.country_id.code == "LU"
                or structure.lu_use_statutory_engine
                or rulesets.search_count(
                    [("structure_id", "=", structure.id)], limit=1
                )
            )
            if not is_luxembourg:
                continue
            references = (
                payslips.search_count([("struct_id", "=", structure.id)], limit=1)
                or contracts.search_count([("struct_id", "=", structure.id)], limit=1)
                or structures.search_count([("parent_id", "=", structure.id)], limit=1)
                or rulesets.search_count(
                    [("structure_id", "=", structure.id)], limit=1
                )
            )
            if references:
                raise UserError(
                    _(
                        "A referenced Luxembourg payroll structure cannot be deleted; "
                        "archive or replace it instead."
                    )
                )
        return super().unlink()


class HrSalaryRule(models.Model):
    _inherit = "hr.salary.rule"

    @api.model_create_multi
    def create(self, values_list):
        # hr.payslip.line inherits hr.salary.rule's implementation.  Payslip
        # calculation must remain available to officers, while configuration
        # records themselves remain manager-maintained.
        if self._name == "hr.salary.rule":
            _require_payroll_configuration_manager(self)
        return super().create(values_list)

    def write(self, values):
        if self._name == "hr.salary.rule":
            _require_payroll_configuration_manager(self)
        return super().write(values)

    def unlink(self):
        if self._name == "hr.salary.rule":
            _require_payroll_configuration_manager(self)
        return super().unlink()


class HrSalaryRuleCategory(models.Model):
    _inherit = "hr.salary.rule.category"

    @api.model_create_multi
    def create(self, values_list):
        _require_payroll_configuration_manager(self)
        return super().create(values_list)

    def write(self, values):
        _require_payroll_configuration_manager(self)
        return super().write(values)

    def unlink(self):
        _require_payroll_configuration_manager(self)
        return super().unlink()


class HrRuleInput(models.Model):
    _inherit = "hr.rule.input"

    @api.model_create_multi
    def create(self, values_list):
        _require_payroll_configuration_manager(self)
        return super().create(values_list)

    def write(self, values):
        _require_payroll_configuration_manager(self)
        return super().write(values)

    def unlink(self):
        _require_payroll_configuration_manager(self)
        return super().unlink()


class HrContract(models.Model):
    _inherit = "hr.contract"

    def unlink(self):
        lu_contracts = self.filtered(
            lambda contract: contract.company_id.country_id.code == "LU"
        )
        if lu_contracts and self.env["hr.payslip"].sudo().search_count(
            [("contract_id", "in", lu_contracts.ids)], limit=1
        ):
            raise UserError(
                _(
                    "A contract referenced by Luxembourg payroll cannot be deleted; "
                    "close or archive it instead."
                )
            )
        return super().unlink()


class HrPayslipRun(models.Model):
    _inherit = "hr.payslip.run"

    def unlink(self):
        protected = self.filtered(
            lambda run: run.company_id.country_id.code == "LU"
            and (run.slip_ids or run.state == "close" or run.lu_last_batch_at)
        )
        if protected:
            raise UserError(
                _(
                    "A used or closed Luxembourg payroll batch cannot be deleted; "
                    "retain it as orchestration evidence."
                )
            )
        return super().unlink()
