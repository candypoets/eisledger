"""Preserve pre-upgrade effective values; historical intent cannot be inferred."""
def migrate(cr, version):
    cr.execute("""ALTER TABLE account_account
        ADD COLUMN IF NOT EXISTS lu_annual_vat_override varchar,
        ADD COLUMN IF NOT EXISTS lu_annual_vat_override_set boolean,
        ADD COLUMN IF NOT EXISTS lu_purchase_category_override varchar,
        ADD COLUMN IF NOT EXISTS lu_purchase_category_override_set boolean,
        ADD COLUMN IF NOT EXISTS lu_reporting_reason text,
        ADD COLUMN IF NOT EXISTS lu_reporting_review_required boolean""")
    cr.execute("""UPDATE account_account SET
        lu_annual_vat_override = lu_annual_vat_fields,
        lu_annual_vat_override_set = true,
        lu_purchase_category_override = lu_vat_purchase_category,
        lu_purchase_category_override_set = true,
        lu_reporting_review_required = true,
        lu_reporting_reason = 'Preserved pre-upgrade stored classification; original override/default intent unavailable. Reassess before clearing review.'
        WHERE lu_annual_vat_override_set IS NULL
          AND (coalesce(lu_annual_vat_fields, '') <> '' OR lu_vat_purchase_category IS NOT NULL)""")
