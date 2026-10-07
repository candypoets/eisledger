"""Separate native defaults from explicit pre-upgrade classifications.

A staged value equal to the current native default stays a default, so later
default improvements still apply. A differing value is preserved as an explicit
override flagged for reassessment, because its original intent is unknown.
"""
from odoo import SUPERUSER_ID, api
from odoo.addons.l10n_lu_ecdf_base.services.account_reporting import default_classification

REASON = ('Preserved pre-upgrade classification that differs from the native default; '
          'original override intent unavailable. Reassess before clearing review.')


def migrate(cr, version):
    cr.execute("""SELECT 1 FROM information_schema.columns
        WHERE table_name = 'account_account' AND column_name = 'lu_premigration_staged'""")
    if not cr.fetchone():
        return
    cr.execute("""SELECT id, lu_premigration_annual_vat, lu_premigration_category
        FROM account_account WHERE lu_premigration_staged""")
    staged = cr.fetchall()
    env = api.Environment(cr, SUPERUSER_ID, {'active_test': False})
    accounts = {account.id: account for account in env['account.account'].browse([row[0] for row in staged])}
    for account_id, annual, category in staged:
        account = accounts[account_id]
        default_annual, default_category = default_classification(
            account.code, account.account_type, account.tag_ids.mapped('name'))
        annual_override = sorted((annual or '').split()) != sorted((default_annual or '').split())
        category_override = (category or False) != (default_category or False)
        cr.execute("""UPDATE account_account SET
            lu_default_annual_vat_fields = %s, lu_default_purchase_category = %s,
            lu_annual_vat_override = %s, lu_annual_vat_override_set = %s,
            lu_purchase_category_override = %s, lu_purchase_category_override_set = %s,
            lu_annual_vat_fields = %s, lu_vat_purchase_category = %s,
            lu_reporting_review_required = CASE WHEN %s THEN true ELSE lu_reporting_review_required END,
            lu_reporting_reason = CASE WHEN %s THEN %s ELSE lu_reporting_reason END
            WHERE id = %s""", (
            default_annual or None, default_category or None,
            annual if annual_override else None, annual_override,
            category if category_override else None, category_override,
            annual if annual_override else (default_annual or None),
            category if category_override else (default_category or None),
            annual_override or category_override, annual_override or category_override, REASON,
            account_id))
    cr.execute("""ALTER TABLE account_account
        DROP COLUMN lu_premigration_staged,
        DROP COLUMN lu_premigration_annual_vat,
        DROP COLUMN lu_premigration_category""")
    env.invalidate_all()
