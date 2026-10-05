{
    "external_dependencies": {"python": ["xmlschema"]},
    "name": "Luxembourg eCDF Base",
    "version": "17.0.6.0.10",
    "category": "Accounting/Localizations",
    "summary": "Shared eCDF envelope and company configuration",
    "author": "Eisledger",
    "license": "LGPL-3",
    "depends": ["account", "l10n_lu"],
    "data": ["views/res_company_views.xml", "security/ir.model.access.csv", "security/filing_version.xml", "report/filing_version.xml", "report/working_draft.xml"],
    "installable": True,
    "application": False,
    "auto_install": False,
}
