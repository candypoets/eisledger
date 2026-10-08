"""Stage pre-upgrade stored classifications for post-upgrade comparison.

Before 17.0.6.0.16 the effective values were stored computes, so a stored
value may be either a native default or an explicit choice. The post-migration
keeps only values that differ from the native default as reviewable overrides.
"""
def migrate(cr, version):
    # Databases that never stored these classifications have nothing to stage.
    cr.execute("""SELECT count(*) FROM information_schema.columns WHERE table_name = 'account_account'
        AND column_name IN ('lu_annual_vat_fields', 'lu_vat_purchase_category')""")
    if cr.fetchone()[0] != 2:
        return
    cr.execute("""ALTER TABLE account_account
        ADD COLUMN IF NOT EXISTS lu_premigration_staged boolean,
        ADD COLUMN IF NOT EXISTS lu_premigration_annual_vat varchar,
        ADD COLUMN IF NOT EXISTS lu_premigration_category varchar""")
    cr.execute("""UPDATE account_account SET
        lu_premigration_staged = true,
        lu_premigration_annual_vat = lu_annual_vat_fields,
        lu_premigration_category = lu_vat_purchase_category
        WHERE lu_premigration_staged IS NULL
          AND (coalesce(lu_annual_vat_fields, '') <> '' OR lu_vat_purchase_category IS NOT NULL)""")
