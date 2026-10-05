"""Load the installed-addon calculation service offline, without an Odoo server."""
import importlib.util
from pathlib import Path

path = Path(__file__).resolve().parents[1] / 'odoo_addons/l10n_lu_ecdf_base/models/financial_summary_service.py'
spec = importlib.util.spec_from_file_location('native_financial_summary_service', path)
service = importlib.util.module_from_spec(spec)
spec.loader.exec_module(service)
build_financial_summary = service.build_financial_summary
