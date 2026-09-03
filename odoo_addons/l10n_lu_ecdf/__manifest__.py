# -*- coding: utf-8 -*-
{
    'name': "Luxembourg eCDF TVA Declaration",
    'version': "17.0.3.0.0",
    'category': "Accounting/Localizations/Account Charts",
    'summary': "Generate and locally validate quarterly TVA_DECT XML and review PDF",
    'description': """
Luxembourg eCDF TVA Declaration
===============================

Generate deterministic quarterly TVA_DECT model 1 XML from Odoo's Luxembourg
tax tags, preserve generation evidence, and run local structural and semantic
validation before expert review.
    """,
    'author': "Eisledger",
    'license': "LGPL-3",
    'depends': ['account', 'l10n_lu', 'l10n_lu_ecdf_base'],
    'data': [
        'security/ir.model.access.csv',
        'report/tva_review_report.xml',
        'views/lu_vat_declaration_views.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
}
