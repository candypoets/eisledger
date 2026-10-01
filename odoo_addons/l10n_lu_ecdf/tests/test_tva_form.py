import base64
from decimal import Decimal
from unittest.mock import patch

from odoo import tools
from odoo.tests.common import TransactionCase

from odoo.addons.l10n_lu_ecdf.services.tva_form import (
    build_tva_xml,
    normalize_tva_fields,
    validate_tva_xml,
)


class TestTvaForm(TransactionCase):
    def setUp(self):
        super().setUp()
        self.env['ir.config_parameter'].sudo().set_param('l10n_lu_ecdf.allocator_mode', 'local_test')
        self.env.company.currency_id = self.env.ref('base.EUR')

    def test_recompute_invalidates_artifacts_and_preserves_manual_values(self):
        declaration = self.env["lu.vat.declaration"].create({
            "period_start": "2026-01-01", "period_end": "2026-03-31",
        })
        manual = self.env["lu.vat.declaration.line"].create({
            "declaration_id": declaration.id, "field_id": "458",
            "amount": 216.36, "source": "manual",
        })
        declaration.write({
            "state": "locally_schema_validated",
            "xml_content": "<old/>", "xml_file": base64.b64encode(b"<old/>"),
            "xml_filename": "old.xml", "xml_sha256": "a" * 64,
            "generated_at": "2026-04-01 10:00:00",
            "validated_at": "2026-04-01 10:00:00",
            "pdf_file": base64.b64encode(b"old PDF"),
            "pdf_filename": "old.pdf", "pdf_sha256": "b" * 64,
            "pdf_generated_at": "2026-04-01 10:00:00",
        })
        with patch.object(type(declaration), "_report_definitions", return_value=({}, {})):
            declaration.action_compute()
        self.assertEqual(declaration.state, "draft")
        for field in (
            "xml_content", "xml_file", "xml_filename", "xml_sha256",
            "generated_at", "validated_at", "pdf_file", "pdf_filename",
            "pdf_sha256", "pdf_generated_at",
        ):
            self.assertFalse(declaration[field], field)
        self.assertTrue(manual.exists())
        self.assertEqual(manual.amount, 216.36)
        self.assertTrue(declaration.ecdf_field_values.filtered(lambda line: line.source == "computed"))

    def _build(self):
        return build_tva_xml(
            file_reference="ABCDEFX20260602T11120801",
            interface="ABCDEF",
            agent={"MatrNbr": "20210000000", "RCSNbr": "B123456", "VATNbr": "12345678"},
            declarer={"MatrNbr": "20210000000", "RCSNbr": "B123456", "VATNbr": "12345678"},
            year=2026,
            period=1,
            fields={"751": "287.56", "752": "48.89", "458": "216.36", "461": "48.89"},
        )

    def test_q1_2026_regression_values(self):
        _xml, fields = self._build()
        self.assertEqual(fields["752"], Decimal("48.89"))
        self.assertEqual(fields["409"], Decimal("287.56"))
        self.assertEqual(fields["410"], Decimal("48.89"))
        self.assertEqual(fields["093"], Decimal("265.25"))
        self.assertEqual(fields["105"], Decimal("-216.36"))

    def test_q1_2026_golden_xml(self):
        xml_content, _fields = self._build()
        with tools.file_open("l10n_lu_ecdf/tests/fixtures/tva_dect_model_1_q1_2026.xml") as fixture:
            self.assertEqual(xml_content.strip(), fixture.read().strip())

    def test_generation_is_deterministic(self):
        first, _fields = self._build()
        second, _fields = self._build()
        self.assertEqual(first, second)

    def test_local_semantic_validation(self):
        xml_content, _fields = self._build()
        self.assertEqual(
            validate_tva_xml(xml_content, "ABCDEFX20260602T11120801"),
            [],
        )

    def test_validator_rejects_wrong_rounded_total(self):
        xml_content, _fields = self._build()
        invalid = xml_content.replace(
            '<NumericField id="410">48,89</NumericField>',
            '<NumericField id="410">48,90</NumericField>',
        )
        errors = validate_tva_xml(invalid, "ABCDEFX20260602T11120801")
        self.assertTrue(any("field 410" in error for error in errors))

    def test_validator_rejects_unsupported_language(self):
        xml_content, _fields = self._build()
        invalid = xml_content.replace('language="FR"', 'language="IT"')
        errors = validate_tva_xml(invalid, "ABCDEFX20260602T11120801")
        self.assertIn("unsupported eCDF language", errors)

    def test_normalizer_uses_rounded_components(self):
        fields = normalize_tva_fields({"751": "20.65", "752": "3.51", "741": "3.01", "742": "0.51"})
        self.assertEqual(fields["752"], Decimal("3.51"))
        self.assertEqual(fields["742"], Decimal("0.51"))
        self.assertEqual(fields["410"], Decimal("4.02"))

    def test_input_change_detaches_current_artifacts_but_keeps_version(self):
        self.env.company.write({'l10n_lu_ecdf_matricule':'20210000000','l10n_lu_ecdf_file_prefix':'ABCDEF','l10n_lu_ecdf_interface':'ABCDEF'})
        declaration=self.env['lu.vat.declaration'].create({'period_start':'2026-01-01','period_end':'2026-03-31'})
        declaration.action_generate_xml()
        version=declaration.filing_version_id
        self.assertTrue(version)
        prior_xml=version.xml_content
        self.env['lu.vat.declaration.line'].create({'declaration_id':declaration.id,'field_id':'999','amount':1,'source':'manual'})
        self.assertFalse(declaration.xml_content)
        self.assertFalse(declaration.filing_version_id)
        self.assertEqual(version.xml_content,prior_xml)
        from odoo.exceptions import UserError
        with self.assertRaises(UserError):
            version.write({'xml_content':'changed'})

    def test_sales_and_refund_tax_tag_signs(self):
        account=self.env['account.account'].create({'name':'Test revenue','code':'TESTECDF','account_type':'income','company_id':self.env.company.id})
        other=self.env['account.account'].create({'name':'Test clearing','code':'TESTECDF2','account_type':'asset_current','company_id':self.env.company.id})
        journal=self.env['account.journal'].create({'name':'eCDF test','code':'ECDFT','type':'general','company_id':self.env.company.id})
        tag=self.env['account.account.tag'].search([('name','=','+701'),('applicability','=','taxes'),('country_id','=',self.env.ref('base.lu').id)],limit=1)
        if not tag:
            tag=self.env['account.account.tag'].create({'name':'+701','applicability':'taxes','country_id':self.env.ref('base.lu').id})
        for amount in (100,-20):
            move=self.env['account.move'].create({'journal_id':journal.id,'date':'2026-01-15','line_ids':[(0,0,{'name':'sale/refund','account_id':account.id,'credit':max(amount,0),'debit':max(-amount,0),'tax_tag_ids':[(6,0,tag.ids)]}),(0,0,{'name':'clearing','account_id':other.id,'debit':max(amount,0),'credit':max(-amount,0)})]})
            move.action_post()
            move.line_ids.filtered(lambda l:l.account_id==account).tax_tag_invert=True
        values=self.env['account.move.line']._get_lu_vat_tag_values('2026-01-01','2026-03-31',self.env.company.id)
        self.assertEqual(values['701'],80)


    def test_monthly_xml_pdf_snapshot_and_invalidation(self):
        import hashlib
        import json
        from odoo.exceptions import ValidationError
        self.env.company.write({'l10n_lu_ecdf_matricule':'20210000000', 'l10n_lu_ecdf_file_prefix':'ABCDEF', 'l10n_lu_ecdf_interface':'ABCDEF'})
        for year in range(2023, 2027):
            end = '%s-02-%s' % (year, 29 if year == 2024 else 28)
            declaration = self.env['lu.vat.declaration'].create({
                'filing_frequency':'monthly', 'period_start':'%s-02-01' % year, 'period_end':end})
            self.assertEqual(declaration.period_number, 2)
            self.env['lu.vat.declaration.line'].create({
                'declaration_id':declaration.id, 'field_id':'751', 'amount':100, 'source':'manual'})
            self.env['lu.vat.declaration.line'].create({
                'declaration_id':declaration.id, 'field_id':'752', 'amount':17, 'source':'manual'})
            declaration.action_generate_xml()
            declaration.action_validate_xml()
            version = declaration.filing_version_id
            self.assertIn('type="TVA_DECM"', version.xml_content)
            snapshot = json.loads(version.snapshot_json)
            self.assertEqual(snapshot['type'], 'TVA_DECM')
            self.assertEqual(Decimal(snapshot['fields']['105']), Decimal('17'))
            report = self.env.ref('l10n_lu_ecdf_base.action_report_filing_version')
            html, _ = report._render_qweb_html(report.report_name, version.ids)
            self.assertIn(version.snapshot_sha256.encode(), html)
            self.assertIn(version.xml_sha256.encode(), html)
            self.assertIn(b'TVA_DECM', html)
            pdf = b'%PDF-synthetic-renderer-test'
            with patch.object(type(report), '_render_qweb_pdf', return_value=(pdf, 'pdf')):
                declaration.action_generate_pdf()
            self.assertEqual(base64.b64decode(declaration.pdf_file), pdf)
            self.assertEqual(declaration.pdf_sha256, hashlib.sha256(pdf).hexdigest())
            self.assertIn('-M2-', declaration.pdf_filename)
            declaration.action_compute()
            self.assertFalse(declaration.pdf_file)
            self.assertFalse(declaration.xml_content)
            self.assertFalse(declaration.filing_version_id)
            self.assertTrue(version.exists())
            declaration.action_generate_xml()
            declaration.write({'filing_frequency':'quarterly', 'period_start':'%s-01-01' % year, 'period_end':'%s-03-31' % year})
            self.assertFalse(declaration.xml_content)
            self.assertFalse(declaration.filing_version_id)
            self.assertEqual(declaration.period_number, 1)
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self.env['lu.vat.declaration'].create({'filing_frequency':'monthly', 'period_start':'2024-02-01', 'period_end':'2024-02-28'})

    def test_quarterly_default_preserved(self):
        record=self.env['lu.vat.declaration'].create({'period_start':'2024-01-01','period_end':'2024-03-31'})
        self.assertEqual(record.filing_frequency,'quarterly')
        self.assertEqual(record.period_number,1)



    def test_annual_ledger_derivation_monthly_sources_and_exceptions(self):
        import json
        self.env.company.write({'l10n_lu_ecdf_matricule':'20210000000','l10n_lu_ecdf_file_prefix':'ABCDEF','l10n_lu_ecdf_interface':'ABCDEF'})
        income=self.env['account.account'].create({'name':'Annual test services','code':'ANTEST1','account_type':'income','company_id':self.env.company.id})
        clearing=self.env['account.account'].create({'name':'Annual test clearing','code':'ANTEST2','account_type':'asset_current','company_id':self.env.company.id})
        journal=self.env['account.journal'].create({'name':'Annual ledger test','code':'ANLT','type':'general','company_id':self.env.company.id})
        tag=self.env['account.account.tag'].search([('name','=','+701'),('country_id','=',self.env.ref('base.lu').id),('applicability','=','taxes')],limit=1)
        move=self.env['account.move'].create({'journal_id':journal.id,'date':'2024-01-15','line_ids':[(0,0,{'account_id':income.id,'credit':100,'tax_tag_ids':[(6,0,tag.ids)]}),(0,0,{'account_id':clearing.id,'debit':100})]})
        move.action_post()
        move.line_ids.filtered(lambda line:line.account_id==income).tax_tag_invert=True
        versions=[]
        for month in range(1,13):
            amount='17' if month==1 else '0'
            snapshot={'type':'TVA_DECM','year':2024,'period':month,'fields':{'103':amount,'104':'0','105':amount}}
            versions.append(self.env['ecdf.filing.version'].prepare_version('Synthetic month '+str(month),'lu.vat.declaration',1000+month,snapshot,'<synthetic/>',{'synthetic':True}))
        annual=self.env['lu.annual.vat.declaration'].create({'name':'Annual ledger test','year':2024,'source_mode':'ledger','filing_regime':'monthly','choice_fields_json':'{"999":1}','periodic_version_ids':[(6,0,versions)]})
        self.assertFalse(annual.action_prepare())
        self.assertEqual(annual.preparation_state,'needs_review')
        self.assertIn('unmapped_account',annual.exceptions_json)
        self.assertEqual(json.loads(annual.field_values_json)['701'],'100.00')
        annual.write({'adjustment_fields_json':'{"702":"17"}', 'source_evidence_json':'[{"reference":"synthetic posted tax supplement","sha256":"'+('a'*64)+'"}]'})
        annual.annual_mapping_json=json.dumps({'accounts':{str(income.id):{'fields':['004'],'sign':-1,'reason':'Synthetic service revenue classification'}}})
        self.assertTrue(annual.action_prepare(),annual.exceptions_json)
        self.assertEqual(annual.preparation_state,'prepared')
        snapshot=json.loads(annual.version_id.snapshot_json)
        self.assertEqual(snapshot['fields']['105'],'17.00')
        self.assertEqual(snapshot['reconciliation']['105']['difference'],'0.00')
        self.assertEqual(len(snapshot['periodic_snapshots']),12)
        self.assertEqual(snapshot['ledger_snapshot']['entries'][0]['move_id'],move.id)
        report=self.env.ref('l10n_lu_ecdf_base.action_report_filing_version')
        html,_=report._render_qweb_html(report.report_name,annual.version_id.ids)
        self.assertIn(annual.version_id.xml_sha256.encode(),html)
        self.assertIn(b'TVA_DECA',html)
        annual.periodic_version_ids=[(6,0,versions[:-1])]
        self.assertFalse(annual.version_id)
        self.assertFalse(annual.action_prepare())
        self.assertIn('Missing periodic',annual.exceptions_json)

    def test_annual_annex_simplified_and_cash_boundaries(self):
        import json
        self.env.company.write({'l10n_lu_ecdf_matricule':'20210000000','l10n_lu_ecdf_file_prefix':'ABCDEF','l10n_lu_ecdf_interface':'ABCDEF'})
        record=self.env['lu.annual.vat.declaration'].create({'name':'Annex test','year':2024,'filing_regime':'annual_only','choice_fields_json':'{"999":1}','expense_rows_json':'[{"411":"Synthetic costs","412":"30","413":"5.10"}]','source_evidence_json':'[{"reference":"synthetic","sha256":"'+('a'*64)+'"}]'})
        self.assertTrue(record.action_prepare(),record.exceptions_json)
        self.assertIn('<Table>',record.version_id.xml_content)
        self.assertEqual(json.loads(record.version_id.snapshot_json)['fields']['192'],'30.00')
        old=record.version_id
        record.write({'form_type':'TVA_DECAS','choice_fields_json':'{}','expense_rows_json':'[]','field_values_json':'{"751":"100","752":"17"}'})
        self.assertFalse(record.version_id)
        self.assertTrue(record.action_prepare(),record.exceptions_json)
        self.assertIn('type="TVA_DECAS"',record.version_id.xml_content)
        self.assertTrue(old.exists())
        from odoo.exceptions import UserError
        with self.assertRaisesRegex(UserError, 'Use Odoo cash-basis entries'):
            record.calculate_cash_workpaper(2024, [])

    def test_restored_annual_exports_native_invoice_amounts(self):
        import json
        from .invoice_rate_fixture import ordinary_invoice_case
        fixture = ordinary_invoice_case(self.env, 2024)
        env = fixture['env']
        sale, credit, outside, bill = (fixture[key] for key in ('sale','credit','outside','bill'))
        income = sale.invoice_line_ids.filtered(lambda line: line.display_type == 'product').account_id
        expense = bill.invoice_line_ids.filtered(lambda line: line.display_type == 'product').account_id
        mapping = {'accounts': {
            str(income.id): {'fields':['004'],'sign':-1,'reason':'Synthetic taxable goods activity'},
            str(expense.id): {'fields':[],'reason':'Expense detail supplied separately in synthetic annex'},
        }, 'tags': {
            '472': {'field':None,'reason':'Turnover already classified from income accounts'},
            '458': {'field':'077','reason':'Synthetic fully deductible purchase category'},
        }}
        annual = env['lu.annual.vat.declaration'].create({
            'name':'Native annual invoice export','year':2024,'source_mode':'ledger',
            'filing_regime':'annual_only','choice_fields_json':'{"999":1}',
            'annual_mapping_json':json.dumps(mapping),
        })
        self.assertTrue(annual.action_prepare(), annual.exceptions_json)
        snapshot = json.loads(annual.version_id.snapshot_json)
        expected_tax = sum((Decimal(str(move.amount_tax)) for move in (sale, outside)), Decimal(0)) - Decimal(str(credit.amount_tax))
        expected_base = sum((Decimal(str(move.amount_untaxed)) for move in (sale, outside)), Decimal(0)) - Decimal(str(credit.amount_untaxed))
        self.assertEqual(Decimal(snapshot['fields']['702']), expected_tax)
        self.assertEqual(Decimal(snapshot['fields']['701']), expected_base)
        self.assertEqual(Decimal(snapshot['fields']['077']), Decimal(str(bill.amount_tax)))
        self.assertFalse(json.loads(annual.version_id.validation_report)['tax_recalculated'])
        original = annual.version_id
        original_bytes = (original.xml_content, original.snapshot_json)
        self.assertTrue(annual.action_prepare(), annual.exceptions_json)
        self.assertEqual(annual.version_id, original)
        annual.write({'adjustment_fields_json':'{"077":"0.01"}',
                      'source_evidence_json':'[{"reference":"synthetic extra deduction","sha256":"'+('a'*64)+'"}]'})
        self.assertFalse(annual.version_id)
        self.assertFalse(annual.ledger_snapshot_json)
        self.assertFalse(annual.exceptions_json)
        self.assertTrue(annual.action_prepare(), annual.exceptions_json)
        self.assertNotEqual(annual.version_id, original)
        self.assertEqual((original.xml_content, original.snapshot_json), original_bytes)
        self.assertEqual(Decimal(json.loads(annual.version_id.snapshot_json)['fields']['077']), Decimal(str(bill.amount_tax)) + Decimal('0.01'))
