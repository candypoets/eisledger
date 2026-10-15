{
    "name": "Luxembourg eCDF Annual Accounts",
    "version": "17.0.3.1.0",
    "category": "Accounting/Localizations/Account Charts",
    "summary": "Prepare and locally validate Luxembourg annual-account review PDFs",
    "author": "Eisledger",
    "license": "LGPL-3",
    "depends": ["account", "l10n_lu", "l10n_lu_ecdf_base"],
    "data": [
        "security/ir.model.access.csv",
        "report/annual_accounts_reports.xml",
        "report/profit_allocation_report.xml",
        "views/annual_accounts_views.xml",
        "views/profit_allocation_views.xml",
    ],
    "installable": True,
    "application": False,
    "auto_install": False,
}
