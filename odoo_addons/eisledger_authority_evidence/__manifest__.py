{
    "name": "Eisledger Authority Evidence",
    "version": "17.0.1.0.2",
    "category": "Accounting/Accounting",
    "summary": "Immutable Odoo projections of archived authority correspondence",
    "author": "Eisledger",
    "license": "LGPL-3",
    "depends": ["hr"],
    "data": [
        "security/authority_evidence_security.xml",
        "security/ir.model.access.csv",
        "views/authority_document_views.xml",
    ],
    "installable": True,
    "application": False,
    "auto_install": False,
}
