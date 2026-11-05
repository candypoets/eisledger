from __future__ import annotations

import hashlib
import json

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from ..models.payroll_batch_attempt import _LU_BATCH_INTERNAL


_LU_GENERATED_RUN_FIELDS = {
    "lu_last_batch_summary",
    "lu_last_batch_at",
    "lu_last_batch_attempt_id",
    "lu_batch_attempt_ids",
    "lu_expected_employee_ids",
    "lu_expected_roster_json",
    "lu_expected_roster_sha256",
    "lu_expected_roster_captured_at",
}
_LU_BATCH_DRIVER_FIELDS = {
    "company_id",
    "date_start",
    "date_end",
    "struct_id",
    "journal_id",
    "credit_note",
}


class HrPayslipRun(models.Model):
    _inherit = "hr.payslip.run"

    lu_is_luxembourg = fields.Boolean(
        compute="_compute_lu_is_luxembourg",
    )
    lu_source_message_id = fields.Char(
        string="Source Message-ID",
        copy=False,
        tracking=True,
        help=(
            "Exact preserved inbound Message-ID authorizing this Luxembourg "
            "payroll batch."
        ),
    )
    lu_last_batch_summary = fields.Text(
        string="Last Luxembourg batch summary",
        readonly=True,
        copy=False,
    )
    lu_last_batch_at = fields.Datetime(
        string="Last Luxembourg batch attempt",
        readonly=True,
        copy=False,
    )
    lu_expected_employee_ids = fields.Many2many(
        "hr.employee",
        "eisledger_lu_run_expected_employee_rel",
        "run_id",
        "employee_id",
        string="Expected payroll roster",
        readonly=True,
        copy=False,
        help=(
            "Employees with an open or closing company contract overlapping "
            "the period when the Luxembourg batch was created. The batch "
            "wizard processes this complete roster even if fewer employees "
            "were selected manually."
        ),
    )
    lu_expected_roster_json = fields.Text(
        string="Expected roster snapshot",
        readonly=True,
        copy=False,
    )
    lu_expected_roster_sha256 = fields.Char(
        string="Expected roster SHA-256",
        readonly=True,
        copy=False,
    )
    lu_expected_roster_captured_at = fields.Datetime(
        string="Expected roster captured at",
        readonly=True,
        copy=False,
    )

    @api.model_create_multi
    def create(self, values_list):
        if self.env.context.get("lu_batch_internal") is not _LU_BATCH_INTERNAL:
            if any(
                _LU_GENERATED_RUN_FIELDS.intersection(values)
                for values in values_list
            ):
                raise UserError(
                    _(
                        "Luxembourg payroll batch result fields are generated "
                        "by the batch workflow."
                    )
                )
        runs = super().create(values_list)
        for run in runs.filtered(
            lambda item: item.company_id.country_id.code == "LU"
        ):
            run._lu_capture_expected_roster()
        return runs

    @api.depends("company_id")
    def _compute_lu_is_luxembourg(self):
        for run in self:
            run.lu_is_luxembourg = run.company_id.country_id.code == "LU"

    def write(self, values):
        if (
            _LU_GENERATED_RUN_FIELDS.intersection(values)
            and self.env.context.get("lu_batch_internal") is not _LU_BATCH_INTERNAL
        ):
            raise UserError(
                _(
                    "Luxembourg payroll batch result fields are generated and "
                    "cannot be edited."
                )
            )
        if _LU_BATCH_DRIVER_FIELDS.intersection(values):
            used = self.filtered(
                lambda run: bool(
                    run.slip_ids
                    or run.lu_batch_attempt_ids
                    or run.lu_last_batch_at
                )
            )
            if used:
                raise UserError(
                    _(
                        "The company, period, structure, journal and operation "
                        "cannot change after a Luxembourg batch attempt."
                    )
                )
        if "lu_source_message_id" in values:
            for run in self:
                if (
                    run.lu_is_luxembourg
                    and run.lu_source_message_id
                    and (run.slip_ids or run.lu_last_batch_at)
                    and values["lu_source_message_id"] != run.lu_source_message_id
                ):
                    raise UserError(
                        _(
                            "The source Message-ID cannot be changed after this "
                            "Luxembourg batch has created payslips."
                        )
                    )
        return super().write(values)

    def _lu_roster_contracts(self):
        """Return the objective company-period roster source.

        A regular Luxembourg batch is company-wide.  We intentionally do not
        filter by the run's selected employees or salary structure: either
        would let an omitted or misconfigured active contract disappear from
        the completeness control.  A closing contract is included when it
        overlaps the period, even if its employee master record is archived.
        """

        self.ensure_one()
        if self.credit_note:
            return self.env["hr.contract"]
        return self.env["hr.contract"].with_context(active_test=False).search(
            [
                ("company_id", "=", self.company_id.id),
                ("state", "in", ("open", "close")),
                ("date_start", "<=", self.date_end),
                "|",
                ("date_end", "=", False),
                ("date_end", ">=", self.date_start),
            ],
            order="employee_id, id",
        )

    def _lu_roster_payload(self):
        self.ensure_one()
        contracts = self._lu_roster_contracts()
        employee_contracts = {}
        for contract in contracts:
            employee_contracts.setdefault(contract.employee_id.id, []).append(
                {
                    "contract_id": contract.id,
                    "date_start": fields.Date.to_string(contract.date_start),
                    "date_end": (
                        fields.Date.to_string(contract.date_end)
                        if contract.date_end
                        else None
                    ),
                    "state": contract.state,
                    "structure_id": contract.struct_id.id or None,
                    "schedule_pay": contract.schedule_pay,
                }
            )
        payload = {
            "schema_version": 1,
            "scope": (
                "selected_correction_employees"
                if self.credit_note
                else "all_overlapping_company_contracts"
            ),
            "run_id": self.id,
            "company_id": self.company_id.id,
            "date_from": fields.Date.to_string(self.date_start),
            "date_to": fields.Date.to_string(self.date_end),
            "credit_note": bool(self.credit_note),
            "employees": [
                {
                    "employee_id": employee_id,
                    "contract_ids": [
                        item["contract_id"]
                        for item in employee_contracts[employee_id]
                    ],
                    "contracts": employee_contracts[employee_id],
                }
                for employee_id in sorted(employee_contracts)
            ],
        }
        payload_json = json.dumps(
            payload,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        return contracts.mapped("employee_id"), payload_json, hashlib.sha256(
            payload_json.encode("utf-8")
        ).hexdigest()

    def _lu_capture_expected_roster(self):
        for run in self:
            if run.lu_expected_roster_json:
                continue
            employees, payload_json, digest = run._lu_roster_payload()
            run.with_context(lu_batch_internal=_LU_BATCH_INTERNAL).write(
                {
                    "lu_expected_employee_ids": [(6, 0, employees.ids)],
                    "lu_expected_roster_json": payload_json,
                    "lu_expected_roster_sha256": digest,
                    "lu_expected_roster_captured_at": fields.Datetime.now(),
                }
            )

    def _lu_expected_employees(self):
        self.ensure_one()
        if not self.lu_expected_roster_json:
            self._lu_capture_expected_roster()
        actual = hashlib.sha256(
            (self.lu_expected_roster_json or "").encode("utf-8")
        ).hexdigest()
        if actual != self.lu_expected_roster_sha256:
            raise UserError(
                _("The immutable Luxembourg expected-roster digest does not match.")
            )
        try:
            payload = json.loads(self.lu_expected_roster_json)
        except (TypeError, json.JSONDecodeError) as error:
            raise UserError(
                _("The immutable Luxembourg expected roster is invalid JSON.")
            ) from error
        expected_ids = sorted(
            item.get("employee_id") for item in payload.get("employees", [])
        )
        if expected_ids != sorted(self.lu_expected_employee_ids.ids):
            raise UserError(
                _("The immutable Luxembourg expected roster does not match its links.")
            )
        return self.lu_expected_employee_ids


class HrPayslipEmployees(models.TransientModel):
    _inherit = "hr.payslip.employees"

    @api.model
    def _lu_batch_request_key(self, run, employee):
        operation = "credit" if run.credit_note else "regular"
        components = (
            "eisledger-lu-payroll-batch-v1",
            str(run.company_id.id),
            str(employee.id),
            fields.Date.to_string(run.date_start),
            fields.Date.to_string(run.date_end),
            operation,
            run.lu_source_message_id,
        )
        digest = hashlib.sha256("\0".join(components).encode("utf-8")).hexdigest()
        return "lu-batch-v1:%s" % digest

    def _lu_existing_payslip(self, run, request_key):
        return self.env["hr.payslip"].search(
            [
                ("company_id", "=", run.company_id.id),
                ("lu_request_key", "=", request_key),
            ],
            limit=1,
        )

    def _lu_prepare_employee(self, run, employee):
        if employee.company_id != run.company_id:
            raise UserError(
                _(
                    "Employee %(employee)s belongs to another company.",
                    employee=employee.display_name,
                )
            )

        request_key = self._lu_batch_request_key(run, employee)
        existing = self._lu_existing_payslip(run, request_key)
        if existing:
            if (
                existing.employee_id != employee
                or existing.date_from != run.date_start
                or existing.date_to != run.date_end
                or existing.credit_note != run.credit_note
            ):
                raise UserError(
                    _(
                        "The deterministic payroll request key is already bound "
                        "to a different employee, period, or operation."
                    )
                )
            if existing.lu_source_message_id != run.lu_source_message_id:
                raise UserError(
                    _(
                        "The existing idempotent payslip has different source "
                        "provenance."
                    )
                )
            if existing.state in {"draft", "verify"}:
                existing.compute_sheet()
                return existing, "resumed"
            if existing.state == "done" and existing.lu_history_locked:
                return existing, "reused"
            if existing.state == "cancel":
                raise UserError(
                    _(
                        "A cancelled deterministic payroll request cannot be "
                        "reused; create a new batch with a new source instruction."
                    )
                )
            raise UserError(
                _(
                    "The existing deterministic payslip is neither mutable nor "
                    "an immutable finalized payroll result."
                )
            )

        payslip = self._lu_create_draft_payslip(run, employee, request_key)
        payslip.compute_sheet()
        return payslip, "prepared"

    def _lu_create_draft_payslip(self, run, employee, request_key):
        """Create the deterministic batch payslip without calculating it.

        Used by the batch itself and by ``record_period_inputs`` so evidenced
        month inputs can be written before the first calculation.
        """
        # Mirror payroll_account's batch-wizard context while calculating each
        # employee independently.
        payslip_model = self.env["hr.payslip"].with_context(
            default_journal_id=run.journal_id.id
        )
        slip_data = payslip_model.get_payslip_vals(
            run.date_start,
            run.date_end,
            employee.id,
            contract_id=False,
            struct_id=run.struct_id.ids or False,
        )["value"]
        contract_id = slip_data.get("contract_id")
        structure_id = slip_data.get("struct_id")
        if not contract_id:
            raise UserError(
                _(
                    "No payroll contract covers %(employee)s for this batch.",
                    employee=employee.display_name,
                )
            )
        if not structure_id:
            raise UserError(
                _(
                    "No salary structure is configured for %(employee)s.",
                    employee=employee.display_name,
                )
            )

        values = {
            "employee_id": employee.id,
            "name": slip_data.get("name"),
            "struct_id": structure_id,
            "contract_id": contract_id,
            "payslip_run_id": run.id,
            "input_line_ids": [
                (0, 0, line) for line in slip_data.get("input_line_ids", [])
            ],
            "worked_days_line_ids": [
                (0, 0, line) for line in slip_data.get("worked_days_line_ids", [])
            ],
            "date_from": run.date_start,
            "date_to": run.date_end,
            "credit_note": run.credit_note,
            "company_id": run.company_id.id,
            "lu_source_message_id": run.lu_source_message_id,
            "lu_request_key": request_key,
        }
        payslip = payslip_model.create(values)
        payslip._compute_name()
        return payslip

    def _lu_failure_text(self, error):
        message = " ".join(str(error).split())
        return message[:1000] or "Payroll calculation failed without a message."

    def _lu_summary(self, prepared, resumed, reused, failures):
        lines = [
            _("Prepared: %(count)s", count=prepared),
            _("Resumed: %(count)s", count=resumed),
            _("Already present: %(count)s", count=reused),
            _("Needs review or client input: %(count)s", count=len(failures)),
        ]
        if failures:
            lines.append("")
            lines.append(_("Employee exceptions:"))
            lines.extend(
                "- %s [ID %s]: %s" % (employee.display_name, employee.id, reason)
                for employee, reason in failures
            )
        return "\n".join(lines)

    def _lu_record_attempt(
        self,
        run,
        *,
        attempted_at,
        prepared,
        resumed,
        reused,
        failures,
        summary,
        employees,
    ):
        employee_ids = sorted(employees.ids)
        exceptions = [
            {
                "employee_id": employee.id,
                "request_key": self._lu_batch_request_key(run, employee),
                "reason": reason,
            }
            for employee, reason in failures
        ]
        audit_payload = {
            "schema_version": 1,
            "run_id": run.id,
            "company_id": run.company_id.id,
            "date_from": fields.Date.to_string(run.date_start),
            "date_to": fields.Date.to_string(run.date_end),
            "structure_id": run.struct_id.id,
            "journal_id": run.journal_id.id or None,
            "credit_note": bool(run.credit_note),
            "attempted_at": fields.Datetime.to_string(attempted_at),
            "attempted_by_id": self.env.user.id,
            "source_message_id": run.lu_source_message_id,
            "employee_ids": employee_ids,
            "prepared_count": prepared,
            "resumed_count": resumed,
            "reused_count": reused,
            "failure_count": len(exceptions),
            "summary": summary,
            "exceptions": exceptions,
        }
        payload_bytes = json.dumps(
            audit_payload,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        attempt = self.env[
            "eisledger.lu.payroll.batch.attempt"
        ].with_context(lu_batch_internal=_LU_BATCH_INTERNAL).create(
            {
                "run_id": run.id,
                "company_id": run.company_id.id,
                "date_from": run.date_start,
                "date_to": run.date_end,
                "structure_id": run.struct_id.id,
                "journal_id": run.journal_id.id or False,
                "credit_note": bool(run.credit_note),
                "attempted_at": attempted_at,
                "attempted_by_id": self.env.user.id,
                "source_message_id": run.lu_source_message_id,
                "employee_ids_snapshot": json.dumps(employee_ids),
                "prepared_count": prepared,
                "resumed_count": resumed,
                "reused_count": reused,
                "failure_count": len(exceptions),
                "summary": summary,
                "payload_sha256": hashlib.sha256(payload_bytes).hexdigest(),
                "exception_ids": [
                    (0, 0, exception) for exception in exceptions
                ],
            }
        )
        run.with_context(lu_batch_internal=_LU_BATCH_INTERNAL).write(
            {
                "lu_last_batch_summary": summary,
                "lu_last_batch_at": attempted_at,
                "lu_last_batch_attempt_id": attempt.id,
            }
        )
        return attempt

    def compute_sheet(self):
        active_id = self.env.context.get("active_id")
        run = self.env["hr.payslip.run"].browse(active_id).exists()
        if not run or not run.lu_is_luxembourg:
            return super().compute_sheet()

        self.ensure_one()
        expected_employees = run._lu_expected_employees()
        employees = self.employee_ids | expected_employees
        if not employees:
            raise UserError(_("You must select employee(s) to generate payslip(s)."))
        if not run.lu_source_message_id:
            raise UserError(
                _(
                    "Enter the exact preserved source Message-ID on the payroll "
                    "batch before generating Luxembourg payslips."
                )
            )

        prepared = 0
        resumed = 0
        reused = 0
        failures = []
        for employee in employees.sorted(key=lambda item: item.id):
            try:
                with self.env.cr.savepoint():
                    payslip, outcome = self._lu_prepare_employee(run, employee)
            except (UserError, ValidationError) as error:
                failures.append((employee, self._lu_failure_text(error)))
                continue
            if outcome == "prepared":
                prepared += 1
            elif outcome == "resumed":
                resumed += 1
            else:
                reused += 1
            if payslip.lu_exception_state != "none":
                failures.append(
                    (
                        employee,
                        self._lu_failure_text(
                            payslip.lu_exception_details
                            or payslip.lu_finalization_blockers
                            or _("Calculated payroll needs review.")
                        ),
                    )
                )

        summary = self._lu_summary(prepared, resumed, reused, failures)
        self._lu_record_attempt(
            run,
            attempted_at=fields.Datetime.now(),
            prepared=prepared,
            resumed=resumed,
            reused=reused,
            failures=failures,
            summary=summary,
            employees=employees,
        )
        notification = _(
            "Prepared %(prepared)s, resumed %(resumed)s, already present "
            "%(reused)s, needs review %(failed)s. See the payroll batch for details.",
            prepared=prepared,
            resumed=resumed,
            reused=reused,
            failed=len(failures),
        )
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Luxembourg payroll batch"),
                "message": notification,
                "type": "warning" if failures else "success",
                "sticky": bool(failures),
                "next": {"type": "ir.actions.act_window_close"},
            },
        }
