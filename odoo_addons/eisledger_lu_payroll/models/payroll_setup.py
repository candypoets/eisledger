"""Small RPC adapter over existing payroll identities, diagnostics and attempts."""
import json
from decimal import Decimal, InvalidOperation

from odoo import Command, api, fields, models
from odoo.exceptions import UserError, ValidationError

from .payroll_case import _ISSUE_CODE_RE


def _lu_input_rules():
    """Input code treatments, reserved result codes and the SHA-256 pattern.

    Imported lazily: lu_engine imports this module.
    """
    from .lu_engine import LU_COMPONENT_TREATMENTS, LU_RESULT_RULES, SHA256_RE
    return LU_COMPONENT_TREATMENTS, LU_RESULT_RULES, SHA256_RE


class PayrollSetupError(ValidationError):
    def __init__(self, code, detail):
        super().__init__(detail)
        self.payroll_issue_code = code


class PayrollSetup(models.Model):
    _inherit = "eisledger.lu.payroll.case"

    @api.model
    def ensure_period_cases(self, date_from, date_to, source_message_id,
                            employee_ids=None, structure_id=None, journal_id=None):
        """Ensure regular cases, never calculate/post. Resume original source identity.

        Explicit employees supplement the native contract roster (including employees
        awaiting contract configuration). Conflicting historical runs are not guessed.
        """
        start, end = fields.Date.to_date(date_from), fields.Date.to_date(date_to)
        if not start or not end or end < start:
            raise ValidationError("An ordered explicit payroll period is required.")
        if (not isinstance(source_message_id, str) or not source_message_id.strip()
                or source_message_id != source_message_id.strip()
                or any(c in source_message_id for c in '\r\n\x00')):
            raise ValidationError("An exact normalized source Message-ID is required.")
        company = self.env.company
        # Serialize this adapter's setup calls; no infrastructure credentials needed.
        self.env.cr.execute("SELECT id FROM res_company WHERE id = %s FOR UPDATE", [company.id])
        result = {"cases": [], "issues": [], "run_id": None}

        def issue(code, detail, employee=None):
            result["issues"].append({"category": "agent_action", "code": code,
                                     "detail": detail, "employee_id": employee})

        employees = self.env['hr.employee'].with_context(active_test=False).browse(employee_ids or []).exists()
        if set(employees.ids) != set(employee_ids or []) or any(e.company_id != company for e in employees):
            raise ValidationError("Every supplied employee must exist in the assigned company.")
        runs = self.env['hr.payslip.run'].search([
            ('company_id', '=', company.id), ('date_start', '=', start),
            ('date_end', '=', end), ('credit_note', '=', False)])
        if len(runs) > 1:
            issue('period_run_conflict', 'Multiple regular runs exist; reconcile their identities explicitly.')
            return result
        run = runs
        structure = (self.env['hr.payroll.structure'].browse(structure_id).exists() if structure_id
                     else run.struct_id if run else self.env['hr.payroll.structure'].search([
                         ('company_id', '=', company.id), ('code', '=', 'LU_MONTHLY')]))
        journal = (self.env['account.journal'].browse(journal_id).exists() if journal_id
                   else run.journal_id if run else company.lu_payroll_journal_id)
        if len(structure) != 1 or structure.company_id != company:
            issue('salary_structure_configuration', 'Select one evidenced company payroll structure.')
        if not journal or journal.company_id != company or journal.type != 'general':
            issue('payroll_journal_configuration', 'Configure the company payroll general journal.')
        if result['issues']:
            return result
        if run and (run.struct_id != structure or run.journal_id != journal or not run.lu_source_message_id):
            issue('period_run_conflict', 'Existing run configuration/source differs; do not replace its identity.')
            return result
        if not run:
            # Do not create a new source identity beside pre-existing unlinked cases/slips.
            for model, first, last in [('eisledger.lu.payroll.case', 'date_from', 'date_to'),
                                       ('hr.payslip', 'date_from', 'date_to')]:
                if self.env[model].search_count([('company_id', '=', company.id),
                                               (first, '=', start), (last, '=', end)]):
                    issue('period_history_conflict', 'Existing payroll history requires explicit run reconciliation.')
                    return result
            run = self.env['hr.payslip.run'].create({
                'name': 'LU %s – %s' % (start, end), 'company_id': company.id,
                'date_start': start, 'date_end': end, 'struct_id': structure.id,
                'journal_id': journal.id, 'lu_source_message_id': source_message_id})
        result['run_id'] = run.id
        # Preserve the run's captured roster; explicit cases supplement it.
        roster = run._lu_roster_contracts().mapped('employee_id')
        employees |= roster | run.lu_expected_employee_ids
        if not employees:
            issue('period_employees_unconfigured', 'No period employees are configured; inspect retained employment evidence.')
        for employee in employees.sorted('id'):
            try:
                with self.env.cr.savepoint():
                    cases = self.search([('company_id', '=', company.id), ('employee_id', '=', employee.id),
                                         ('date_from', '=', start), ('date_to', '=', end)])
                    if len(cases) > 1:
                        raise PayrollSetupError('employee_case_conflict', 'Multiple cases require explicit correction/history selection.')
                    if cases:
                        if cases.payslip_run_id != run:
                            raise PayrollSetupError('employee_case_conflict', 'Existing case has another or missing run; preserve its identity.')
                        cases._validate_linked_run()
                    else:
                        slips = self.env['hr.payslip'].search([
                            ('company_id', '=', company.id), ('employee_id', '=', employee.id),
                            ('date_from', '=', start), ('date_to', '=', end)])
                        key = self.env['hr.payslip.employees']._lu_batch_request_key(run, employee)
                        if any(s.payslip_run_id != run or s.lu_request_key != key for s in slips) or len(slips) > 1:
                            raise PayrollSetupError('employee_history_conflict', 'Existing slips require explicit history reconciliation.')
                        cases = self.create({'company_id': company.id, 'employee_id': employee.id,
                                             'date_from': start, 'date_to': end, 'payslip_run_id': run.id,
                                             'structure_id': structure.id, 'journal_id': journal.id,
                                             'source_message_id': run.lu_source_message_id, 'request_key': key})
                    # Finish ORM diagnostics before exposing the case ID: an
                    # exception must not return an ID rolled back by this savepoint.
                    diagnostic = cases._contract_setup_issue() if employee in roster else None
                    result['cases'].append({'case_id': cases.id, 'employee_id': employee.id,
                                             'source_message_id': cases.source_message_id})
                    if employee not in roster:
                        issue('employment_contract_configuration', 'No active period contract in Odoo; inspect retained evidence before asking the client.', employee.id)
                    elif diagnostic:
                        result['issues'].append(diagnostic)
            except (UserError, ValidationError) as error:
                issue(getattr(error, 'payroll_issue_code', 'case_setup_conflict'), str(error), employee.id)
        return result

    def _contract_setup_issue(self):
        """Inspect the contract used by native payroll, without changing it.

        payroll_account relates hr.payslip.journal_id to contract_id.journal_id;
        a company/run journal alone cannot configure that related field.
        Match get_payslip_vals' current-contract / explicit period-context selection.
        """
        self.ensure_one()
        contract = self.payslip_id.contract_id if self.payslip_id else (
            self.employee_id._get_contracts(date_from=self.date_from, date_to=self.date_to)[:1]
            if self.env.context.get('contract') else self.employee_id.contract_id)
        diagnostic = {'category': 'agent_action', 'employee_id': self.employee_id.id,
                      'case_id': self.id, 'model': 'hr.contract', 'record_id': contract.id or False}
        if (not contract or contract.company_id != self.company_id
                or contract.employee_id != self.employee_id
                or contract.state not in ('open', 'close')
                or contract.date_start > self.date_to
                or (contract.date_end and contract.date_end < self.date_from)):
            return dict(diagnostic, code='employment_contract_configuration',
                        detail='The native payroll contract is absent or does not cover this employee/company/period; inspect retained employment evidence.')
        if not contract.journal_id or contract.journal_id != self.journal_id:
            return dict(diagnostic, code='contract_journal_configuration', field='journal_id',
                        actual_id=contract.journal_id.id or False, expected_id=self.journal_id.id,
                        detail=('hr.contract(%s).journal_id=%s; expected payroll case/run journal %s. '
                                'The payslip journal comes from its contract. Configure and read back '
                                'this contract using the evidenced company journal; do not create another run.')
                               % (contract.id, contract.journal_id.id or False, self.journal_id.id))
        return None

    def record_period_inputs(self, paid_hours=None, inputs=None):
        """Write evidenced month inputs on this case's draft payslip; never calculate.

        ``paid_hours`` (decimal string or number) goes to ``lu_paid_hours``.
        Each input is ``{code, name?, amount?, hours?, evidence_reference,
        evidence_sha256}`` with an amount copied as printed; the code's fixed
        tax/social treatment comes from ``LU_COMPONENT_TREATMENTS``. A line
        that cannot be written is returned as an issue; the other lines are
        still written. The draft payslip is created (uncalculated) with the
        batch's deterministic request key, so ``prepare_maximally`` resumes it.
        """
        treatments, reserved, sha256_re = _lu_input_rules()
        self.ensure_one()
        result = {'case_id': self.id, 'payslip_id': None, 'paid_hours': None,
                  'written': [], 'issues': []}
        try:
            payslip = self._period_inputs_payslip()
        except (UserError, ValidationError) as error:
            result['issues'].append({'code': getattr(error, 'payroll_issue_code', 'period_inputs_payslip'),
                                     'detail': str(error)})
            return result
        result['payslip_id'] = payslip.id
        if paid_hours not in (None, ''):
            hours = self._period_input_decimal(paid_hours)
            if hours is None or hours < 0:
                result['issues'].append({'code': 'paid_hours_invalid',
                                         'detail': 'Paid hours %r are not a non-negative decimal.' % (paid_hours,)})
            else:
                payslip.write({'lu_paid_hours': float(hours)})
                result['paid_hours'] = str(hours)
        seen = set()
        for item in inputs or []:
            code = item.get('code') if isinstance(item, dict) else None
            if not isinstance(code, str) or code not in treatments or code in reserved:
                result['issues'].append({'code': 'input_code_unsupported', 'input_code': code,
                                         'detail': 'Input code %r is not a Luxembourg pay-component code.' % (code,)})
                continue
            if code in seen:
                result['issues'].append({'code': 'input_code_duplicate', 'input_code': code,
                                         'detail': 'Input code %s is given twice for this payslip; '
                                                   'a payslip holds one line per code.' % code})
                continue
            seen.add(code)
            amount = self._period_input_decimal(item.get('amount', '0') or '0')
            hours = self._period_input_decimal(item.get('hours', '0') or '0')
            if amount is None or hours is None or amount < 0 or hours < 0:
                result['issues'].append({'code': 'input_value_invalid', 'input_code': code,
                                         'detail': 'Input %s has a non-decimal or negative amount or hours.' % code})
                continue
            digest = item.get('evidence_sha256') or False
            if digest and not sha256_re.fullmatch(digest):
                result['issues'].append({'code': 'input_evidence_invalid', 'input_code': code,
                                         'detail': 'Input %s evidence digest is not a lowercase SHA-256.' % code})
                continue
            values = {'name': item.get('name') or code, 'amount': float(amount),
                      'lu_component_hours': float(hours),
                      'lu_evidence_reference': item.get('evidence_reference') or False,
                      'lu_evidence_sha256': digest}
            line = payslip.input_line_ids.filtered(lambda existing: existing.code == code)[:1]
            if line:
                line.write(values)
            else:
                payslip.write({'input_line_ids': [Command.create(
                    dict(values, code=code, contract_id=payslip.contract_id.id))]})
            result['written'].append(code)
        return result

    def _period_inputs_payslip(self):
        """The case's mutable payslip, created uncalculated when absent."""
        self.ensure_one()
        run = self._validate_linked_run()
        payslip = self.payslip_id
        wizard = self.env['hr.payslip.employees']
        if not payslip:
            diagnostic = self._contract_setup_issue()
            if diagnostic:
                raise PayrollSetupError(diagnostic['code'], diagnostic['detail'])
            key = wizard._lu_batch_request_key(run, self.employee_id)
            payslip = wizard._lu_existing_payslip(run, key)
            if not payslip:
                payslip = wizard.create({'employee_ids': [Command.set(self.employee_id.ids)]}
                                        )._lu_create_draft_payslip(run, self.employee_id, key)
        self._assert_prepared_payslip(payslip)
        if payslip.state not in ('draft', 'verify') or payslip.lu_history_locked:
            raise PayrollSetupError('period_inputs_finalized',
                                    'The payslip is finalized; month inputs change only through a correction.')
        return payslip

    @api.model
    def _period_input_decimal(self, value):
        if isinstance(value, bool):
            return None
        try:
            number = Decimal(str(value).strip())
        except (InvalidOperation, ValueError):
            return None
        return number if number.is_finite() else None

    def _prepare_current_payslip(self):
        diagnostic = self._contract_setup_issue()
        if diagnostic:
            raise PayrollSetupError(diagnostic['code'], diagnostic['detail'])
        return super()._prepare_current_payslip()

    def record_missing_fact(self, code, required_fact, client_request, investigation,
                            source_message_id, affected_output='payslip_calculation',
                            required_document_type=None, replaces_issue_code=None):
        """Append an agent-attributed source-gap decision, never certify absence.

        investigation describes searched records/archive and why the fact is absent.
        Exact retries reuse the current observation; resolve explicitly on new evidence.
        """
        self.ensure_one()
        for value in (required_fact, client_request, investigation, source_message_id, affected_output):
            if not isinstance(value, str) or not value.strip():
                raise ValidationError('A precise fact, request, investigation and source identity are required.')
        if not isinstance(code, str) or not _ISSUE_CODE_RE.fullmatch(code):
            raise ValidationError('A stable issue code is required.')
        self.env.cr.execute('SELECT id FROM eisledger_lu_payroll_case WHERE id = %s FOR UPDATE', [self.id])
        self.invalidate_recordset(['latest_attempt_id', 'attempt_ids'])
        self._validate_linked_run()
        details = json.dumps({'source_gap': True, 'investigation': investigation,
                              'source_message_id': source_message_id,
                              'replaces_issue_code': replaces_issue_code}, sort_keys=True)
        value = self._issue_values('client_document', code, affected_output, required_fact,
                                   client_request, details, required_document_type=required_document_type,
                                   blocks_finalization=True)
        values = self._current_issue_values()
        if value in values:
            return self.inspect()
        if replaces_issue_code:
            replaced = [v for v in values if v['code'] == replaces_issue_code]
            if not replaced or any(v['category'] != 'agent_action' for v in replaced):
                raise ValidationError('The investigated setup issue must be a current agent_action.')
            values = [v for v in values if v['code'] != replaces_issue_code]
        if any(v['code'] == code for v in values):
            raise ValidationError('Resolve the previous issue before recording changed facts under this code.')
        self._create_attempt('failed', self.payslip_id, self._matching_authority_documents(), values + [value])
        return self.inspect()

    def _current_issue_values(self):
        if not self.latest_attempt_id:
            return []
        return json.loads(self.latest_attempt_id.payload_json)['issues']

    def resolve_missing_fact(self, code, source_message_id, resolution):
        """Append resolution evidence; calculation/preparation must still be rerun."""
        self.ensure_one()
        if not source_message_id or not resolution or not str(resolution).strip():
            raise ValidationError('Supply the new source Message-ID and evidence/application note.')
        self.env.cr.execute('SELECT id FROM eisledger_lu_payroll_case WHERE id = %s FOR UPDATE', [self.id])
        self.invalidate_recordset(['latest_attempt_id', 'attempt_ids'])
        values = self._current_issue_values()
        retained = [v for v in values if not (v['code'] == code and self._is_source_gap(v))]
        if len(values) == len(retained):
            raise ValidationError('No current explicitly recorded source gap matches this code.')
        retained.append(self._issue_values('agent_action', 'source_gap_resolved.' + code[:108],
                        'payslip_calculation', 'Rerun preparation with the supplied evidence', False,
                        json.dumps({'source_message_id': source_message_id, 'resolution': resolution}),
                        blocks_finalization=True))
        self._create_attempt('failed', self.payslip_id, self._matching_authority_documents(), retained)
        return self.inspect()

    @api.model
    def _is_source_gap(self, value):
        try:
            return json.loads(value.get('technical_details') or '{}').get('source_gap') is True
        except (ValueError, TypeError, AttributeError):
            return False
