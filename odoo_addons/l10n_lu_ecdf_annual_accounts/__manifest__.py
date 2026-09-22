{
    "name": "Luxembourg eCDF Annual Accounts",
    "version": "17.0.3.0.1",
    "category": "Accounting/Localizations/Account Charts",
    "summary": "Prepare and locally validate Luxembourg annual-account review PDFs",
    "author": "Eisledger",
    "license": "LGPL-3",
    "depends": ["account", "l10n_lu", "l10n_lu_ecdf_base"],
    "data": [
        "security/workforce_evidence.xml",
        "security/ir.model.access.csv",
        "report/annual_accounts_reports.xml",
        "views/annual_accounts_views.xml",
    ],
    "installable": True,
    "application": False,
    "auto_install": False,
}
