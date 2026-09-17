"""Run the real diagnostic body on small records; native ORM tests remain separate."""
import ast
from datetime import date
from pathlib import Path
from types import SimpleNamespace as NS

import pytest


def method(path, cls, name, namespace=None):
    tree = ast.parse(Path(path).read_text())
    target = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == cls)
    function = next(n for n in target.body if isinstance(n, ast.FunctionDef) and n.name == name)
    function.decorator_list = []
    namespace = namespace or {}
    exec(compile(ast.Module(body=[function], type_ignores=[]), path, 'exec'), namespace)
    return namespace[name]


ROOT = Path(__file__).resolve().parents[1]
SETUP = ROOT / 'odoo_addons/eisledger_lu_payroll/models/payroll_setup.py'
DIAGNOSE = method(str(SETUP), 'PayrollSetup', '_contract_setup_issue')


def case(journal=3):
    employee = NS(id=2)
    contract = NS(id=7, company_id=1, employee_id=employee, state='open',
                  date_start=date(2025, 1, 1), date_end=False,
                  journal_id=NS(id=journal) if journal else False)
    employee.contract_id = contract
    return NS(id=9, employee_id=employee, company_id=1, payslip_id=False,
              date_from=date(2025, 1, 1), date_to=date(2025, 1, 31),
              journal_id=NS(id=3), env=NS(context={}), ensure_one=lambda: None)


@pytest.mark.parametrize('journal', [False, 8])
def test_missing_or_mismatched_actual_contract_journal_is_exact_agent_action(journal):
    record = case(journal)
    # Odoo empty recordsets have an .id even though falsy.
    if journal is False:
        class Empty:
            id = False
            def __bool__(self): return False
        record.employee_id.contract_id.journal_id = Empty()
    result = DIAGNOSE(record)
    assert result['code'] == 'contract_journal_configuration'
    assert result['category'] == 'agent_action'
    assert (result['model'], result['record_id'], result['field']) == ('hr.contract', 7, 'journal_id')
    assert result['expected_id'] == 3 and result['actual_id'] == journal


def test_matching_contract_needs_no_changes():
    assert DIAGNOSE(case()) is None


@pytest.mark.parametrize('field,value', [('company_id', 2), ('state', 'draft'),
    ('date_start', date(2025, 2, 1)), ('date_end', date(2024, 12, 31))])
def test_wrong_scope_or_period_never_passes_as_configured(field, value):
    record = case()
    setattr(record.employee_id.contract_id, field, value)
    assert DIAGNOSE(record)['code'] == 'employment_contract_configuration'


def test_existing_slip_contract_is_checked_instead_of_employees_current_contract():
    record = case()
    record.payslip_id = NS(contract_id=case(8).employee_id.contract_id)
    record.payslip_id.contract_id.employee_id = record.employee_id
    assert DIAGNOSE(record)['actual_id'] == 8


def test_explicit_period_context_selects_native_period_contract():
    record = case()
    record.env.context = {'contract': True}
    contract = case(8).employee_id.contract_id
    contract.employee_id = record.employee_id
    class Contracts:
        def __getitem__(self, _slice): return contract
    def select(**kwargs):
        assert kwargs == {'date_from': record.date_from, 'date_to': record.date_to}
        return Contracts()
    record.employee_id._get_contracts = select
    assert DIAGNOSE(record)['actual_id'] == 8


def test_evidence_discovery_shares_company_validation_specification():
    path = ROOT / 'odoo_addons/eisledger_lu_payroll/models/res_company.py'
    tree = ast.parse(path.read_text())
    value = next(n.value for n in tree.body if isinstance(n, ast.Assign)
                 and any(isinstance(t, ast.Name) and t.id == 'PAYROLL_EVIDENCE' for t in n.targets))
    specifications = ast.literal_eval(value)
    describe = method(str(path), 'ResCompany', '_evidence_application_contract',
                      {'PAYROLL_EVIDENCE': specifications})
    contract = describe(None)
    assert len(contract['links']) == 6
    ccss = contract['links'][0]
    assert ccss['facts']['seculine_id'] == 'lu_seculine_id'
    assert 'ccss_employer_registration' in ccss['document_types']
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef))
    check = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == '_check_lu_authority_evidence')
    assert any(isinstance(n, ast.Name) and n.id == 'PAYROLL_EVIDENCE' for n in ast.walk(check))
