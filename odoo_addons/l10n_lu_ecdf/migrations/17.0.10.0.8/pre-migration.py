"""Archive obsolete report-scoped mappings without promoting them to accounts."""
def migrate(cr, version):
    cr.execute("ALTER TABLE lu_annual_vat_declaration ADD COLUMN IF NOT EXISTS legacy_annual_mapping_json text")
    cr.execute("UPDATE lu_annual_vat_declaration SET legacy_annual_mapping_json = annual_mapping_json WHERE legacy_annual_mapping_json IS NULL")
    cr.execute("ALTER TABLE lu_annual_vat_declaration ALTER COLUMN annual_mapping_json DROP NOT NULL")
