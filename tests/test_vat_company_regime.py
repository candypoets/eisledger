"""Exercise model default methods without an Odoo database."""
import ast
from pathlib import Path
from types import SimpleNamespace
import pytest
from eisledger.company import company_profile

ROOT = Path(__file__).resolve().parents[1] / "odoo_addons"


def method(path, class_name, name):
    tree = ast.parse((ROOT / path).read_text())
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == class_name)
    node = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == name)
    node.decorator_list = []
    return node


def test_country_alone_is_not_presented_as_registered_office(tmp_path):
    ledger = {'source': 'odoo', 'companies': [{'street': '', 'street2': '', 'zip': '', 'city': '',
        'country_id': [133, 'Luxembourg'], 'name': 'Evidenced SARL'}]}
    assert company_profile(tmp_path, {}, ledger)['registered_address'] is None
    ledger['companies'][0].update(street='45, Zone Artisanale', zip='L-3961', city='Ehlange-sur-Mess')
    assert company_profile(tmp_path, {}, ledger)['registered_address'] == '45, Zone Artisanale, L-3961 Ehlange-sur-Mess, Luxembourg'


@pytest.mark.parametrize("regime,periodic,expected", [
    ("unknown", False, False), ("unknown", True, False),
    ("annual_only", False, "annual_only"), ("annual_only", True, False),
    ("monthly", True, "monthly"), ("quarterly", True, "quarterly"),
])
def test_company_regime_default(regime, periodic, expected):
    node = method("l10n_lu_ecdf_base/models/res_company.py", "ResCompany", "_lu_vat_declaration_regime")
    namespace = {}
    exec(compile(ast.Module(body=[node], type_ignores=[]), "<model>", "exec"), namespace)
    company = SimpleNamespace(l10n_lu_vat_filing_regime=regime, ensure_one=lambda: None)
    assert namespace[node.name](company, periodic=periodic) == expected


@pytest.mark.parametrize("path,cls,field", [
    ("l10n_lu_ecdf/models/lu_vat_declaration.py", "LuVatDeclaration", "filing_frequency"),
    ("l10n_lu_ecdf/models/annual_vat.py", "LuAnnualVatDeclaration", "filing_regime"),
])
def test_creation_uses_requested_company_and_preserves_explicit_history(path, cls, field):
    class Parent:
        def create(self, values):
            self.created = values
            return []
    node = method(path, cls, "create")
    wrapper = ast.ClassDef(name="Model", bases=[ast.Name(id="Parent", ctx=ast.Load())],
                           keywords=[], body=[node], decorator_list=[])
    tree = ast.fix_missing_locations(ast.Module(body=[wrapper], type_ignores=[]))
    namespace = {"Parent": Parent}
    exec(compile(tree, "<model>", "exec"), namespace)
    companies = {
        1: SimpleNamespace(id=1, _lu_vat_declaration_regime=lambda **kw: "quarterly"),
        2: SimpleNamespace(id=2, _lu_vat_declaration_regime=lambda **kw: "monthly"),
    }
    class Env:
        company = companies[1]
        def __getitem__(self, key):
            assert key == "res.company"
            return SimpleNamespace(browse=lambda id: companies[id])
    instance = namespace["Model"]()
    instance.env = Env()
    values = [{"company_id": 2}, {"company_id": 2, field: "quarterly"}, {}]
    instance.create(values)
    assert [v[field] for v in instance.created] == ["monthly", "quarterly", "quarterly"]
    assert field not in values[0]


def test_vault_uses_odoo_regime_despite_conflicting_workspace(tmp_path):
    (tmp_path / "company").mkdir()
    (tmp_path / "company/profile.json").write_text('{"vat_filing_frequency":"quarterly"}')
    ledger = {"source": "odoo", "companies": [{"id": 1, "l10n_lu_vat_filing_regime": "monthly"}]}
    assert company_profile(tmp_path, {}, ledger)["vat_filing_frequency"] == "Monthly with annual return"
    ledger["companies"][0]["l10n_lu_vat_filing_regime"] = "unknown"
    assert company_profile(tmp_path, {}, ledger)["vat_filing_frequency"] == "Needs confirmation"
