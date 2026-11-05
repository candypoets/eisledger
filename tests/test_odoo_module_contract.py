"""Every repository Odoo model the agent tooling uses must be installed in tenants."""
import ast
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
ADDONS = ROOT / 'odoo_addons'
# Installed by bootstrap outside the managed list (database creation and update).
IMPLICIT = {'eisledger_company_seed', 'l10n_lu_ecdf_base'}


def managed_modules():
    lines = (ROOT / 'docker/odoo-bootstrap/modules.txt').read_text().splitlines()
    return [line.strip() for line in lines if line.strip() and not line.lstrip().startswith('#')]


def manifest(module):
    return ast.literal_eval((ADDONS / module / '__manifest__.py').read_text())


def installed_closure():
    pending, seen = [*managed_modules(), *IMPLICIT], set()
    while pending:
        module = pending.pop()
        if module in seen or not (ADDONS / module).is_dir():
            continue  # Odoo core modules ship with the pinned image.
        seen.add(module)
        pending.extend(manifest(module).get('depends', []))
    return seen


def repository_models():
    """New model names (``_name``) defined by each repository addon."""
    owners = {}
    for module in (path.parent.name for path in ADDONS.glob('*/__manifest__.py')):
        for source in (ADDONS / module).rglob('*.py'):
            for node in ast.walk(ast.parse(source.read_text())):
                if not isinstance(node, ast.ClassDef):
                    continue
                values = {target.id: statement.value for statement in node.body
                          if isinstance(statement, ast.Assign) for target in statement.targets
                          if isinstance(target, ast.Name)}
                name = values.get('_name')
                if isinstance(name, ast.Constant) and isinstance(name.value, str):
                    inherit = values.get('_inherit')
                    inherited = ({inherit.value} if isinstance(inherit, ast.Constant) else
                                 {item.value for item in getattr(inherit, 'elts', [])
                                  if isinstance(item, ast.Constant)})
                    if name.value not in inherited:
                        owners.setdefault(name.value, module)
    return owners


def referenced_names():
    """String literals in orchestrator/agent code and model-like tokens in agent guidance."""
    names = set()
    for source in (ROOT / 'src/eisledger').glob('*.py'):
        names.update(node.value for node in ast.walk(ast.parse(source.read_text()))
                     if isinstance(node, ast.Constant) and isinstance(node.value, str))
    for guide in [*(ROOT / 'skills').rglob('*.md'), *(ROOT / 'agent_context').glob('*.md')]:
        names.update(re.findall(r'[a-z][a-z0-9_]*(?:\.[a-z0-9_]+)+', guide.read_text()))
    return names


def test_managed_modules_exist_and_are_installable():
    for module in managed_modules():
        assert manifest(module).get('installable', True), module


def test_every_used_repository_model_is_installed():
    owners, installed = repository_models(), installed_closure()
    used = referenced_names() & set(owners)
    assert 'eisledger.currency.rates' in used  # The FX workflow is covered.
    missing = sorted(f'{model} ({owners[model]})' for model in used if owners[model] not in installed)
    assert not missing, 'Used models whose addon bootstrap does not install: ' + ', '.join(missing)


def test_images_bake_the_addons_and_never_mount_host_copies():
    dockerfile = (ROOT / 'Dockerfile.odoo').read_text()
    assert 'COPY odoo_addons /opt/eisledger-addons' in dockerfile
    assert 'FROM odoo AS bootstrap' in dockerfile
    entrypoint = (ROOT / 'docker/odoo-bootstrap/entrypoint.sh').read_text()
    assert '/mnt/extra-addons' not in entrypoint
    assert '/opt/eisledger-odoo-modules.txt' in entrypoint
    compose = (ROOT / 'compose.yaml').read_text()
    assert '/mnt/extra-addons' not in compose and 'ODOO_HOST_ADDONS' not in compose
    assert '--addons-path=/opt/eisledger-addons,' in compose
    assert "'--db-filter=^acct_tnt_[a-f0-9]{20}$$'" in compose


def test_bank_reconciliation_modules_are_managed_in_dependency_order():
    modules = managed_modules()
    reconcile = ['account_statement_base', 'account_reconcile_model_oca',
                 'account_reconcile_oca', 'eisledger_bank_reconcile']
    assert all(module in modules for module in reconcile)
    # Every repository dependency of a managed module is listed before it.
    for position, module in enumerate(modules):
        for dependency in manifest(module).get('depends', []):
            if dependency in modules:
                assert modules.index(dependency) < position, (dependency, module)
    assert manifest('eisledger_bank_reconcile')['depends'] == ['account_reconcile_oca', 'eisledger_currency_rates']
