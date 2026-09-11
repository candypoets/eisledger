"""Load pure addon services for offline engineering CLIs, without an Odoo server."""
import importlib
import sys
import types
from pathlib import Path


def load_services(*, include_annual=False):
    root=Path(__file__).resolve().parents[1]/'odoo_addons'
    if 'odoo' in sys.modules:
        raise RuntimeError('Use this loader only in an isolated offline process')
    for name,path in [('odoo',root),('odoo.addons',root)]+[(f'odoo.addons.{m}{s}',root/m/('services' if s else '')) for m in ('l10n_lu_ecdf_base','l10n_lu_ecdf','l10n_lu_ecdf_annual_accounts') for s in ('','.services')]:
        module=types.ModuleType(name);module.__path__=[str(path)];sys.modules[name]=module
    result = [importlib.import_module(n) for n in ('odoo.addons.l10n_lu_ecdf.services.tva_form','odoo.addons.l10n_lu_ecdf_annual_accounts.services.annual_xml')]
    if include_annual:
        result.append(importlib.import_module('odoo.addons.l10n_lu_ecdf.services.annual_tva'))
    return result
