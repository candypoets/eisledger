"""Print the Odoo records a live pipeline job left (run inside the agent image, on the Odoo network).

    python pipeline_live_odoo.py /run/secrets/odoo.json
"""
import json
import sys
from pathlib import Path

from eisledger.odoo import OdooClient, OdooCredentials

client = OdooClient(OdooCredentials.from_file(Path(sys.argv[1])), timeout=60)


def read(model, domain, fields, **kw):
    return client.execute_kw(model, 'search_read', [domain], {'fields': fields, **kw})


out = {
    'company': read('res.company', [], ['name', 'vat', 'company_registry', 'l10n_lu_vat_filing_regime',
                                        'fiscalyear_last_day', 'fiscalyear_last_month']),
    'moves': read('account.move', [('move_type', '!=', 'entry')],
                  ['name', 'move_type', 'state', 'ref', 'partner_id', 'invoice_date', 'amount_untaxed',
                   'amount_tax', 'amount_total', 'payment_state']),
    'move_lines': read('account.move.line', [('move_id.move_type', '=', 'in_invoice')],
                       ['move_id', 'name', 'account_id', 'tax_ids', 'debit', 'credit', 'display_type']),
    'statements': read('account.bank.statement', [], ['name', 'journal_id', 'balance_start',
                                                      'balance_end_real', 'balance_end', 'line_ids']),
    'statement_lines': read('account.bank.statement.line', [],
                            ['date', 'payment_ref', 'amount', 'is_reconciled', 'partner_id', 'journal_id']),
    'partners': read('res.partner', [('vat', '!=', False)], ['name', 'vat']),
    'bank_journals': read('account.journal', [('type', '=', 'bank')], ['name', 'code', 'bank_account_id', 'currency_id']),
    'bank_accounts': read('res.partner.bank', [], ['acc_number', 'sanitized_acc_number', 'partner_id']),
}
print(json.dumps(out, indent=1, default=str))
