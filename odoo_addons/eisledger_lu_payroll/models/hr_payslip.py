from __future__ import annotations

import json

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from ..services.fingerprints import canonical_digest, canonical_json


class HrPayslip(models.Model):
    _inherit = "hr.payslip"

    lu_ruleset_id = fields.Many2one(
        "eisledger.lu.payroll.ruleset",
        string="Payroll knowledge version",
        domain="[('structure_id', '=', struct_id)]",
        copy=False,
        tracking=True,
    )
    lu_salary_rules_digest = fields.Char(readonly=True, copy=False)
    lu_source_message_id = fields.Char(
        string="Source Message-ID",
        copy=False,
        help="Exact preserved inbound Message-ID authorizing this payroll preparation.",
        tracking=True,
    )
    lu_request_key = fields.Char(
        string="Payroll request key",
        copy=False,
        help="Stable tenant-local idempotency key, normally Message-ID plus employee and period.",
        tracking=True,
    )
    lu_input_digest = fields.Char(readonly=True, copy=False)
    lu_output_digest = fields.Char(readonly=True, copy=False)
    lu_calculation_trace = fields.Text(readonly=True, copy=False)
    lu_correction_of_id = fields.Many2one(
        "hr.payslip",
        string="Corrects payslip",
        copy=False,
        domain="[('employee_id', '=', employee_id), ('state', 'in', ('done', 'cancel'))]",
        tracking=True,
    )
    lu_correction_ids = fields.One2many(
        "hr.payslip", "lu_correction_of_id", string="Corrections", readonly=True
    )

    _sql_constraints = [
        (
            "lu_request_key_company_unique",
            "unique(company_id, lu_request_key)",
            "A payroll request key can be processed only once within the company.",
        )
    ]

    @api.constrains("lu_correction_of_id", "employee_id", "company_id")
    def _check_correction(self):
        for slip in self.filtered("lu_correction_of_id"):
            original = slip.lu_correction_of_id
            if original == slip or original.lu_correction_of_id == slip:
                raise ValidationError(_("A payroll correction cannot be recursive."))
            if original.employee_id != slip.employee_id or original.company_id != slip.company_id:
                raise ValidationError(_("A payroll correction must retain employee and company."))

    def _is_luxembourg(self):
        self.ensure_one()
        return self.company_id.country_id.code == "LU"

    def _ensure_lu_history_mutable(self):
        if any(slip.state in {"done", "cancel"} and slip._is_luxembourg() for slip in self):
            raise UserError(_("Finalized Luxembourg payroll is immutable; create a correction."))

    def _optional_lu_ruleset(self):
        self.ensure_one()
        ruleset = self.lu_ruleset_id
        if ruleset:
            ruleset.ensure_applicable(
                self.date_from, self.date_to, self.company_id, self.struct_id
            )
        return ruleset

    def _lu_input_payload(self, ruleset, salary_rules_digest):
        self.ensure_one()
        knowledge_version = None
        if ruleset:
            knowledge_version = {
                "id": ruleset.id,
                "code": ruleset.code,
                "version": ruleset.version,
                "state": ruleset.state,
                "valid_from": ruleset.valid_from,
                "valid_to": ruleset.valid_to,
                "recorded_rules_digest": ruleset.rules_digest,
                "source_bundle_sha256": ruleset.source_bundle_sha256,
            }
        return {
            "schema_version": 1,
            "company_id": self.company_id.id,
            "employee_id": self.employee_id.id,
            "contract_id": self.contract_id.id,
            "structure_id": self.struct_id.id,
            "period": {"from": self.date_from, "to": self.date_to},
            "contract": {
                "wage": self.contract_id.wage,
                "schedule_pay": self.contract_id.schedule_pay,
                "currency": self.contract_id.currency_id.name,
            },
            "worked_days": sorted(
                (
                    {
                        "code": line.code,
                        "days": line.number_of_days,
                        "hours": line.number_of_hours,
                        "contract_id": line.contract_id.id,
                    }
                    for line in self.worked_days_line_ids
                ),
                key=lambda item: (item["code"] or "", item["contract_id"]),
            ),
            "inputs": sorted(
                (
                    {
                        "code": line.code,
                        "amount": line.amount,
                        "quantity": line.amount_qty,
                        "contract_id": line.contract_id.id,
                    }
                    for line in self.input_line_ids
                ),
                key=lambda item: (item["code"] or "", item["contract_id"]),
            ),
            "salary_rules_digest": salary_rules_digest,
            "knowledge_version": knowledge_version,
            "source_message_id": self.lu_source_message_id,
            "request_key": self.lu_request_key,
            "correction_of": self.lu_correction_of_id.number,
        }

    def _lu_output_payload(self):
        self.ensure_one()
        return {
            "schema_version": 1,
            "number": self.number,
            "lines": [
                {
                    "code": line.code,
                    "sequence": line.sequence,
                    "quantity": line.quantity,
                    "rate": line.rate,
                    "amount": line.amount,
                    "total": line.total,
                    "currency": line.currency_id.name,
                }
                for line in self.line_ids.sorted(
                    key=lambda item: (item.sequence, item.code or "", item.id)
                )
            ],
        }

    def compute_sheet(self):
        lu_inputs = {}
        for slip in self:
            if slip.state in {"done", "cancel"}:
                raise UserError(_("Finalized or cancelled payroll must be corrected with a new payslip."))
            if not slip._is_luxembourg():
                continue
            if not slip.lu_source_message_id or not slip.lu_request_key:
                raise UserError(_("Luxembourg payroll requires a source Message-ID and request key."))
            ruleset = slip._optional_lu_ruleset()
            salary_rules_digest = slip.struct_id.eisledger_rules_digest()
            input_payload = slip._lu_input_payload(ruleset, salary_rules_digest)
            lu_inputs[slip.id] = (ruleset, salary_rules_digest, input_payload)
            slip.write(
                {
                    "lu_salary_rules_digest": salary_rules_digest,
                    "lu_input_digest": canonical_digest(input_payload),
                    "lu_output_digest": False,
                    "lu_calculation_trace": False,
                }
            )

        result = super().compute_sheet()
        for slip in self:
            if slip.id not in lu_inputs:
                continue
            ruleset, salary_rules_digest, input_payload = lu_inputs[slip.id]
            output_payload = slip._lu_output_payload()
            trace = {
                "schema_version": 1,
                "salary_rules_digest": salary_rules_digest,
                "knowledge_version_id": ruleset.id if ruleset else None,
                "input_digest": canonical_digest(input_payload),
                "output_digest": canonical_digest(output_payload),
                "input": input_payload,
                "output": output_payload,
            }
            slip.write(
                {
                    "lu_output_digest": trace["output_digest"],
                    "lu_calculation_trace": canonical_json(trace),
                }
            )
        return result

    def action_payslip_done(self):
        for slip in self:
            if not slip._is_luxembourg():
                continue
            ruleset = slip._optional_lu_ruleset()
            if not slip.lu_input_digest or not slip.lu_output_digest:
                raise UserError(_("Compute the Luxembourg payslip before finalizing it."))
            salary_rules_digest = slip.struct_id.eisledger_rules_digest()
            if slip.lu_salary_rules_digest != salary_rules_digest:
                raise UserError(_("Salary rules changed after calculation; recompute the payslip."))
            if (
                canonical_digest(slip._lu_input_payload(ruleset, salary_rules_digest))
                != slip.lu_input_digest
            ):
                raise UserError(_("Payroll inputs changed after calculation; recompute the payslip."))
            if canonical_digest(slip._lu_output_payload()) != slip.lu_output_digest:
                raise UserError(_("Payroll output changed after calculation; recompute the payslip."))
        return super().action_payslip_done()

    def action_payslip_draft(self):
        self._ensure_lu_history_mutable()
        return super().action_payslip_draft()

    def write(self, values):
        protected = {
            "employee_id",
            "contract_id",
            "struct_id",
            "date_from",
            "date_to",
            "lu_ruleset_id",
            "lu_salary_rules_digest",
            "lu_source_message_id",
            "lu_request_key",
            "lu_input_digest",
            "lu_output_digest",
            "lu_calculation_trace",
            "lu_correction_of_id",
            "state",
        }
        if protected.intersection(values):
            final_to_cancel = (
                set(values) == {"state"}
                and values["state"] == "cancel"
                and all(slip.state == "done" for slip in self)
                and not any(slip.move_id for slip in self)
            )
            if not final_to_cancel:
                self._ensure_lu_history_mutable()
        return super().write(values)

    def unlink(self):
        self._ensure_lu_history_mutable()
        return super().unlink()


class HrPayslipInput(models.Model):
    _inherit = "hr.payslip.input"

    def _check_lu_history(self):
        self.payslip_id._ensure_lu_history_mutable()

    @api.model_create_multi
    def create(self, values_list):
        payslips = self.env["hr.payslip"].browse(
            [values["payslip_id"] for values in values_list if values.get("payslip_id")]
        )
        payslips._ensure_lu_history_mutable()
        return super().create(values_list)

    def write(self, values):
        self._check_lu_history()
        return super().write(values)

    def unlink(self):
        self._check_lu_history()
        return super().unlink()


class HrPayslipWorkedDays(models.Model):
    _inherit = "hr.payslip.worked_days"

    def _check_lu_history(self):
        self.payslip_id._ensure_lu_history_mutable()

    @api.model_create_multi
    def create(self, values_list):
        payslips = self.env["hr.payslip"].browse(
            [values["payslip_id"] for values in values_list if values.get("payslip_id")]
        )
        payslips._ensure_lu_history_mutable()
        return super().create(values_list)

    def write(self, values):
        self._check_lu_history()
        return super().write(values)

    def unlink(self):
        self._check_lu_history()
        return super().unlink()


class HrPayslipLine(models.Model):
    _inherit = "hr.payslip.line"

    def _check_lu_history(self):
        self.slip_id._ensure_lu_history_mutable()

    @api.model_create_multi
    def create(self, values_list):
        payslips = self.env["hr.payslip"].browse(
            [values["slip_id"] for values in values_list if values.get("slip_id")]
        )
        payslips._ensure_lu_history_mutable()
        return super().create(values_list)

    def write(self, values):
        self._check_lu_history()
        return super().write(values)

    def unlink(self):
        self._check_lu_history()
        return super().unlink()
