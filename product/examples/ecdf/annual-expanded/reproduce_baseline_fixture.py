assert env.cr.dbname=='eisledger_annual_f077ef0y_upgrade'
env.company.write({'name':'SYNTHETIC ANNUAL MIGRATION','l10n_lu_ecdf_matricule':'20210000000','l10n_lu_ecdf_file_prefix':'ABCDEF','l10n_lu_ecdf_interface':'ABCDEF'})
record=env['lu.annual.vat.declaration'].create({'name':'BASELINE-ANNUAL-PRESERVATION','year':2024,'filing_regime':'annual_only','field_values_json':'{"004":"100","701":"100","077":"3"}','source_evidence_json':'[{"reference":"synthetic","sha256":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"}]'})
version=record.action_prepare()
assert version
print('BASELINE_ANNUAL',record.id,version,record.version_id.xml_sha256,record.version_id.snapshot_sha256,flush=True)
env.cr.commit()
