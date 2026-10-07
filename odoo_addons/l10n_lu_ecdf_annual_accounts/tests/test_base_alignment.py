"""Exercise presentation against posted native Odoo balances, never client data."""
import json
from datetime import date
from decimal import Decimal
from uuid import uuid4
from unittest.mock import patch

from odoo.tests import tagged
from odoo.tests.common import TransactionCase
from odoo.exceptions import UserError


@tagged('post_install', '-at_install')
class TestBaseAlignment(TransactionCase):
    def setUp(self):
        super().setUp()
        self.env['ir.config_parameter'].sudo().set_param('l10n_lu_ecdf.allocator_mode', 'local_test')

    def _case(self, native_default_bank=False):
        company=self.env['res.company'].create({'name':'SYNTHETIC year-end '+uuid4().hex,
            'country_id':self.env.ref('base.lu').id,'currency_id':self.env.ref('base.EUR').id,
            'l10n_lu_ecdf_matricule':'20210000000','l10n_lu_ecdf_file_prefix':'ABCDEF','l10n_lu_ecdf_interface':'ABCDEF'})
        env=self.env(context={**self.env.context,'allowed_company_ids':company.ids})
        env['account.chart.template'].try_loading('lu',company,install_demo=False)
        def account(code,kind):
            found=env['account.account'].search([('company_id','=',company.id),('code','=',code)],limit=1)
            return found or env['account.account'].create({'name':'SYNTHETIC '+code,'code':code,'account_type':kind,'company_id':company.id})
        bank=account('513100','asset_cash'); capital=account('101000','equity'); revenue=account('702100','income')
        if native_default_bank:
            bank=env['account.journal'].search([('company_id','=',company.id),('type','=','bank')],limit=1).default_account_id
        unaffected=env['account.account'].search([('company_id','=',company.id),('account_type','=','equity_unaffected')],limit=1)
        retained=account('141200','equity')
        journal=env['account.journal'].create({'name':'SYNTHETIC year-end entries','code':'SYEA','type':'general','company_id':company.id})
        def entry(day,debit,credit,amount):
            move=env['account.move'].create({'journal_id':journal.id,'date':day,'line_ids':[
                (0,0,{'account_id':debit.id,'debit':amount}), (0,0,{'account_id':credit.id,'credit':amount})]})
            move.action_post(); return move
        entry('2023-01-01',bank,capital,100)
        prior=entry('2023-06-01',bank,revenue,100)
        current=entry('2024-06-01',bank,revenue,100)
        record=env['lu.annual.accounts'].create({'period_start':'2024-01-01','period_end':'2024-12-31',
            'small_entity_confirmed':True,'average_staff_confirmed':True,
            'xml_source_evidence_json':json.dumps([{'reference':'synthetic company facts','sha256':'a'*64}])})
        return env,record,entry,bank,revenue,unaffected,retained,prior,current

    def test_opposite_partner_balances_use_official_credit_and_debit_balance_leaves(self):
        env,record,entry,bank,revenue,*_=self._case()
        company=record.company_id
        def account(code,kind):
            found=env['account.account'].search([('company_id','=',company.id),('code','=',code)],limit=1)
            return found or env['account.account'].create({'name':'SYNTHETIC '+code,'code':code,'account_type':kind,
                'reconcile':True,'company_id':company.id})
        receivable=account('401100','asset_receivable'); payable=account('441110','liability_payable')
        self.assertEqual((receivable.account_type, payable.account_type), ('asset_receivable', 'liability_payable'))
        partners=env['res.partner'].create([{'name':'SYNTHETIC invoiced customer'},{'name':'SYNTHETIC prepaid customer'},
                                            {'name':'SYNTHETIC prepaid supplier'}])
        journal=env['account.journal'].search([('company_id','=',company.id),('code','=','SYEA')])
        def move(day,lines):
            created=env['account.move'].create({'journal_id':journal.id,'date':day,'line_ids':[(0,0,line) for line in lines]})
            created.action_post()
        move('2024-03-01',[{'account_id':receivable.id,'partner_id':partners[0].id,'debit':1000},
                           {'account_id':revenue.id,'credit':1000}])
        # Customer payment received before its invoice is posted: a correct credit balance.
        move('2024-04-01',[{'account_id':bank.id,'debit':500},
                           {'account_id':receivable.id,'partner_id':partners[1].id,'credit':500}])
        move('2024-05-01',[{'account_id':payable.id,'partner_id':partners[2].id,'debit':200},
                           {'account_id':bank.id,'credit':200}])
        rows={row['code']:row for row in record._ledger_profile_inputs()}
        self.assertEqual(Decimal(rows['401100']['current']), Decimal('1000'))
        self.assertEqual(rows['401100']['odoo_ending_current'], '500.0')
        self.assertEqual((rows['401100-opposite']['pcn_code'], Decimal(rows['401100-opposite']['current'])), ('4015', Decimal('-500')))
        self.assertEqual((rows['441110-opposite']['pcn_code'], Decimal(rows['441110-opposite']['current'])), ('44113', Decimal('200')))
        self.assertNotIn('441110', [code for code,row in rows.items() if Decimal(row['current'])])
        record.action_compute()
        issues=[issue for issue in record.working_draft_values()['issues'] if issue['kind']=='opposite_partner_balances_presented']
        self.assertEqual({row['pcn_code'] for row in issues[0]['rows']}, {'4015','44113'})
        record.action_prepare_xml_package()
        forms=json.loads(record.filing_version_id.snapshot_json)['forms']
        self.assertEqual(forms['CA_PLANCOMPTA']['0578'], '500.00')
        self.assertEqual(forms['CA_BILANABR']['453'], '500.00')
        self.assertEqual(forms['CA_BILANABR']['201'], forms['CA_BILANABR']['405'])
        self.assertEqual(env['account.move'].search_count([('journal_id','=',journal.id)]), 6)

    def test_account_resolution_names_annual_presentation_and_opposite_balance_lines(self):
        env,record,*_=self._case()
        company=record.company_id
        def account(code,kind):
            found=env['account.account'].search([('company_id','=',company.id),('code','=',code)],limit=1)
            return found or env['account.account'].create({'name':'SYNTHETIC '+code,'code':code,'account_type':kind,
                'reconcile':kind=='asset_receivable','company_id':company.id})
        receivable=account('401100','asset_receivable'); suspense=account('485000','liability_current')
        resolved=(receivable|suspense)._lu_pcn_resolution(2024)
        customer=resolved[receivable.id]['annual_presentation']
        self.assertEqual([line['field'] for line in customer['lines']], ['203'])
        self.assertIn('Debtors', customer['lines'][0]['label'])
        self.assertEqual(customer['opposite_partner_balances']['pcn_code'], '4015')
        self.assertIn('Creditors', customer['opposite_partner_balances']['lines'][0]['label'])
        parked=resolved[suspense.id]['annual_presentation']
        self.assertEqual([line['field'] for line in parked['lines']], ['403'])
        self.assertIn('Deferred income', parked['lines'][0]['label'])
        self.assertNotIn('opposite_partner_balances', parked)

    def test_chart_navigation_walks_official_pcn_with_company_accounts_placed(self):
        env,record,*_=self._case()
        company=record.company_id
        Account=env['account.account']
        override=Account.create({'name':'SYNTHETIC office support','code':'618890','account_type':'expense',
            'company_id':company.id,'lu_pcn_code':'61348'})
        stray=Account.create({'name':'SYNTHETIC unmapped','code':'999990','account_type':'expense','company_id':company.id})
        navigate=lambda prefix, limit=10: Account._lu_pcn_navigation(2024, prefix, company, limit)
        root=navigate('')
        self.assertEqual([child['code'] for child in root['children']], list('1234567'))
        self.assertIsNone(root['node']); self.assertEqual(root['account_ids'], [])
        self.assertGreaterEqual(root['unplaced_accounts']['count'], 1)
        nines=navigate('9')
        self.assertEqual(nines['requested_prefix_state'], 'not_a_pcn_node')
        self.assertIn(stray.id, [a['id'] for a in nines['unplaced_accounts']['accounts']])
        self.assertTrue(all(a['code'].startswith('9') for a in nines['unplaced_accounts']['accounts']))
        self.assertEqual(next(a for a in nines['unplaced_accounts']['accounts'] if a['id']==stray.id)['reason'], 'unmapped_code')
        classes={child['code']:child for child in root['children']}
        self.assertTrue(classes['6']['tenant_accounts'] and classes['6']['label']['FR'].startswith('Classe 6'))
        self.assertEqual(classes['6']['annual_lines'], [])
        self.assertGreater(classes['6']['annual_line_count'], 3)
        external=navigate('61')
        self.assertEqual(external['path'], [{'code':'6','label':'Class 6. CHARGES ACCOUNTS'},{'code':'61','label':'Other external charges'}])
        self.assertEqual([c['code'] for c in external['children']], ['611','612','613','614','615','616','617','618','619'])
        self.assertTrue(all(c['annual_lines'] and c['annual_lines'][0].startswith('CA_COMPPABR') for c in external['children']))
        self.assertEqual(external['account_ids'], [])
        # Placement follows the effective PCN resolution reports use, not the code prefix.
        resolution=(Account.search([('company_id','=',company.id)]))._lu_pcn_resolution(2024)
        fees=navigate('6134')
        if fees['tenant_accounts_here'] <= 5:
            self.assertIn(override.id, fees['account_ids'])
        else:
            self.assertEqual(fees['account_ids'], [])
        self.assertIn('61348', [c['code'] for c in fees['children'] if c['tenant_accounts']])
        self.assertEqual(fees['tenant_accounts_here'], sum(1 for row in resolution.values() if (row.get('resolved_code') or '').startswith('6134')))
        self.assertNotIn(override.id, navigate('6188')['account_ids'])
        leaf=navigate('61348')
        self.assertTrue(leaf['node']['postable'] and not leaf['children'])
        self.assertIn(override.id, leaf['account_ids'])
        # An empty leaf states the native options; the suggested code really resolves there.
        # The standard chart covers every class-6 leaf, so retire 6132's accounts to empty it.
        empty='6132'
        Account.browse(navigate(empty)['account_ids']).write({'deprecated': True})
        self.assertEqual(navigate(empty)['account_ids'], [])
        hint=navigate(empty)['no_company_account']
        self.assertEqual(hint['leaf'], empty)
        self.assertNotIn(hint['free_resolving_code'], Account.search([('company_id','=',company.id)]).mapped('code'))
        self.assertTrue(hint['free_resolving_code'].startswith('6132'))
        created=Account.create({'name':'SYNTHETIC new leaf account','code':hint['free_resolving_code'],'account_type':'expense','company_id':company.id})
        self.assertIn(created.id, navigate(empty)['account_ids'])
        self.assertNotIn('no_company_account', navigate(empty))
        approximate=navigate('613999')
        self.assertEqual((approximate['requested_prefix_state'], approximate['node']['code']), ('not_a_pcn_node', '613'))
        # Full candidate path: a leaf returns account rows with their reporting consequences.
        workbench=env['eisledger.accounting.workbench']
        # The production single-tenant guard is satisfied by the test's own company only.
        with patch.object(type(workbench), '_company', lambda self: company):
            value=workbench.inspect({'candidate_context':{'direction':'purchase',
                'chart_prefix':'61348','sections':['accounts'],'accounting_date':'2024-12-31'},'limit':10})['candidate_context']
        row=next(r for r in value['accounts']['records'] if r['id']==override.id)
        self.assertEqual(row['selection_basis'], 'chart_node')
        self.assertEqual(row['pcn_resolution']['resolved_code'], '61348')
        self.assertTrue(row['pcn_resolution']['annual_presentation']['lines'])
        self.assertEqual(value['chart']['node']['code'], '61348')

    def test_account_menu_and_tax_menu_describe_the_native_choices(self):
        env,record,*_=self._case()
        company=record.company_id
        menu=env['account.account']._lu_account_menu(2026, company)
        self.assertLess(len(json.dumps(menu, separators=(',', ':')).encode()), 28 * 1024)
        kinds={kind[0]: kind for kind in menu['purchase']}
        self.assertEqual(set(kinds), {'20','21','22','23','30','31','32','36','37','60','61','62','63','64','65','67','68'})
        self.assertEqual([kind[0][0] for kind in menu['sale']], ['7'] * len(menu['sale']))
        groups={group[0]: group for group in kinds['61'][3]}
        parents={parent[0]: parent for parent in groups['613'][3]}
        self.assertEqual(parents['6134'][1], 'Professional fees')
        self.assertGreaterEqual(parents['6134'][2], 3)
        self.assertEqual(kinds['61'][2], sum(group[2] for group in kinds['61'][3]))
        workbench=env['eisledger.accounting.workbench']
        legal=env['account.account'].search([('company_id','=',company.id),('code','=','613410')])
        taxes=workbench._candidate_tax_menu(company, 'purchase', 'in_invoice', {}, legal.ids, 10)
        self.assertEqual(taxes['state'], 'observed')
        by_effect={' | '.join(f['vat_return_effect']): f for f in taxes['families']}
        domestic=next(f for e, f in by_effect.items() if 'Invoiced by other taxable persons' in e)
        self.assertIn(17.0, domestic['rates'])
        # Taxes differing only by rate share a family; business and non-business imports do not.
        names={family['family']: {t[1] for t in family['taxes']} for family in taxes['families']}
        self.assertTrue(any({'17% IC G', '14% IC G'} <= group for group in names.values()))
        self.assertFalse(any({'17% EC G', '17% EC(P) G'} <= group for group in names.values()))
        listed=workbench._candidate_tax_menu(company, 'purchase', 'in_invoice', {'family': domestic['family'], 'rate': 17}, legal.ids, 10)
        rows={row['name']: row for row in listed['family']['taxes']}
        self.assertTrue({'17% G', '17% S'} <= set(rows))
        self.assertTrue(all(row['rate'] == 17 for row in rows.values()))
        self.assertTrue(rows['17% G']['template'].endswith('lu_2015_tax_AB-PA-17'))
        self.assertTrue(any('17% IC G' in m for m in rows['17% G']['fiscal_position_mappings']))
        self.assertTrue(any(not row['active'] for row in rows.values()))
        with self.assertRaises(UserError):
            workbench._candidate_tax_menu(company, 'purchase', 'in_invoice', {'family': 'ffffffff'}, [], 10)
        sales=workbench._candidate_tax_menu(company, 'sale', 'out_invoice', {}, [], 10)
        self.assertTrue(sales['families'] and all(row['direction'] == 'sale' for row in [sales]))

    def test_zero_balance_custom_account_without_pcn_leaf_is_a_completion_gap(self):
        env,record,entry,bank,revenue,*_=self._case()
        company=record.company_id
        Account=env['account.account']
        clearing=Account.create({'name':'SYNTHETIC processor clearing','code':'484001','account_type':'asset_current',
                                 'reconcile':True,'company_id':company.id})
        resolving=Account.create({'name':'SYNTHETIC classified custom','code':'618891','account_type':'expense',
                                  'company_id':company.id,'lu_pcn_code':'61348'})
        entry('2024-07-01',clearing,revenue,50); entry('2024-07-02',bank,clearing,50)
        entry('2024-07-03',resolving,revenue,10); entry('2024-07-04',bank,resolving,10)
        standard=env['account.account'].search([('company_id','=',company.id),('code','=','513002')])
        if standard:
            entry('2024-07-05',standard,revenue,5); entry('2024-07-06',bank,standard,5)
        self.assertFalse(clearing._lu_pcn_resolution(2024)[clearing.id].get('resolved_code'))
        self.assertTrue(resolving._lu_pcn_resolution(2024)[resolving.id].get('resolved_code'))
        lines=env['account.move.line'].search([('company_id','=',company.id),('parent_state','=','posted')])
        year_end=next(p for p in env['eisledger.accounting.workbench']._completion_providers(company, lines) if p['capability']=='year_end')
        flagged={i for issue in year_end['issues'] if issue['code']=='pcn_mapping_missing' for i in issue['ids']}
        self.assertIn(clearing.id, flagged)
        gap=next(issue for issue in year_end['issues'] if issue['ids']==[clearing.id])
        self.assertTrue(gap['custom_account']); self.assertEqual(gap['reason'], 'unmapped_code')
        self.assertNotIn(resolving.id, flagged)
        if standard:
            self.assertNotIn(standard.id, flagged)

    def test_candidate_rows_label_annual_vat_fields_and_menu_is_one_direction(self):
        env,record,*_=self._case()
        company=record.company_id
        office=env['account.account'].search([('company_id','=',company.id),('code','=like','6185%')], limit=1)
        office.write({'lu_annual_vat_fields':'332'})
        workbench=env['eisledger.accounting.workbench']
        with patch.object(type(workbench), '_company', lambda self: company):
            rows=workbench.inspect({'candidate_context':{'direction':'purchase','account_ids':office.ids,
                'sections':['accounts'],'accounting_date':'2024-12-31'},'limit':10})['candidate_context']['accounts']['records']
            menu=workbench.inspect({'candidate_context':{'direction':'sale','account_menu':True,
                'accounting_date':'2024-12-31'},'limit':10})['candidate_context']['account_menu']
        self.assertEqual(rows[0]['annual_vat_fields'], [{'field':'332','label':'A. Total frais généraux > 30. Frais de bureau'}])
        self.assertIn('sale', menu); self.assertNotIn('purchase', menu)

    def test_native_default_bank_is_included_without_mapping_or_balance_warnings(self):
        env,record,entry,bank,*_=self._case(native_default_bank=True)
        self.assertEqual(bank.lu_default_pcn_code, '5131')
        record.action_compute()
        values=record.working_draft_values()
        self.assertFalse([issue for issue in values['issues'] if issue['kind'] in
            {'pcn_classification_missing','classified_pcn_unbalanced','cross_statement_control_failed'}])
        record.action_prepare_xml_package()
        snapshot=json.loads(record.filing_version_id.snapshot_json)
        source=next(item for item in snapshot['accounts'] if item.get('account_id')==bank.id)
        self.assertEqual(source['pcn_code'], '5131')
        self.assertEqual(snapshot['forms']['CA_BILANABR']['201'], '300.00')

    def test_native_unallocated_and_allocated_results(self):
        env,record,entry,bank,revenue,unaffected,retained,prior,current=self._case()
        count=env['account.move'].search_count([])
        record.action_prepare_xml_package()
        snapshot=json.loads(record.filing_version_id.snapshot_json)
        amount=-sum(Decimal(str(line.balance)) for line in current.line_ids if line.account_id==revenue)
        self.assertEqual(Decimal(snapshot['forms']['CA_COMPPABR']['669']),amount)
        carry=next(row for row in snapshot['accounts'] if row.get('presentation_only'))
        prior_native=sum(Decimal(str(line.balance)) for line in prior.line_ids if line.account_id==revenue)
        self.assertEqual(Decimal(carry['current']),prior_native)
        self.assertEqual(env['account.move'].search_count([]),count)
        historical=record.filing_version_id
        original=(historical.xml_content,historical.snapshot_json)
        allocation=entry('2024-01-15',unaffected,retained,100)
        with self.assertRaisesRegex(UserError,'originating period'):
            record.action_prepare_xml_package()
        record.earnings_evidence_json=json.dumps({str(allocation.id):{'kind':'allocation','purpose':'Prior-year profit assigned to retained earnings',
            'period_start':'2023-01-01','period_end':'2023-12-31','reference':'synthetic company facts'}})
        record.action_prepare_xml_package()
        snapshot=json.loads(record.filing_version_id.snapshot_json)
        posted=sum(Decimal(str(line.balance)) for line in allocation.line_ids if line.account_id==unaffected)
        carry=next(row for row in snapshot['accounts'] if row.get('presentation_only'))
        self.assertEqual(Decimal(carry['current']),prior_native+posted)
        self.assertEqual((historical.xml_content,historical.snapshot_json),original)
        self.assertNotEqual(record.filing_version_id,historical)

    def test_current_allocation_is_not_relabelled_as_prior_profit(self):
        env,record,entry,bank,revenue,unaffected,retained,prior,current=self._case()
        allocation=entry('2024-12-31',unaffected,retained,30)
        record.earnings_evidence_json=json.dumps({str(allocation.id):{'kind':'allocation','purpose':'Current-year appropriation',
            'period_start':'2024-01-01','period_end':'2024-12-31','reference':'synthetic company facts'}})
        with self.assertRaisesRegex(UserError,'current period, not brought-forward'):
            record.action_prepare_xml_package()
        self.assertFalse(record.filing_version_id)

    def test_evidenced_closing_entry_preserves_current_pnl(self):
        env,record,entry,bank,revenue,unaffected,retained,prior,current=self._case()
        record.action_prepare_xml_package()
        original=json.loads(record.filing_version_id.snapshot_json)['forms']
        close=entry('2024-12-31',revenue,unaffected,100)
        with self.assertRaisesRegex(UserError,'closing entries'):
            record.action_prepare_xml_package()
        record.write({'closing_move_ids':[(6,0,close.ids)],'earnings_evidence_json':json.dumps({str(close.id):{
            'kind':'closing','purpose':'Full-year P&L closing sweep','period_start':'2024-01-01','period_end':'2024-12-31',
            'reference':'synthetic company facts'}})})
        record.action_prepare_xml_package()
        self.assertEqual(json.loads(record.filing_version_id.snapshot_json)['forms'],original)
        self.assertEqual(close.state,'posted')
        record.closing_move_ids=current
        with self.assertRaisesRegex(UserError,'closing entries|P&L-to-current|originating period'):
            record.action_prepare_xml_package()

    def test_fiscal_dates_currency_and_single_pdf_source(self):
        env,record,*_=self._case()
        env.company.write({'fiscalyear_last_day':29,'fiscalyear_last_month':'2'})
        record.write({'period_start':'2024-03-01','period_end':'2025-02-28'})
        self.assertEqual(record._financial_periods(),(date(2023,3,1),date(2024,2,29)))
        record.write({'period_start':'2024-06-01','period_end':'2024-12-31'})
        with self.assertRaisesRegex(UserError,'explicit comparative'):
            record._financial_periods()
        record.write({'previous_period_start':'2023-03-01','previous_period_end':'2024-02-29'})
        self.assertEqual(record._financial_periods(),(date(2023,3,1),date(2024,2,29)))
        accounts=[{'code':'101','current':'-100','previous':'-50'}, {'code':'4021','current':'100','previous':'50'}]
        with patch.object(type(record),'_profile_inputs',return_value=(accounts,False,False)):
            record.action_prepare_xml_package()
        version=record.filing_version_id
        snapshot=json.loads(version.snapshot_json)
        rows={row[0]:row for row in version._annual_rows('CA_BILANABR')}
        self.assertEqual(rows['205'][1],snapshot['forms']['CA_BILANABR']['205'])
        self.assertEqual(rows['205'][1],'100.00')
        self.assertEqual(rows['203'][1],'0.00')
        report=env.ref('l10n_lu_ecdf_annual_accounts.action_report_balance')
        self.assertEqual(report.model,'ecdf.filing.version')
        html,_=report._render_qweb_html(report.report_name,version.ids)
        self.assertIn(version.xml_sha256.encode(),html)
        self.assertIn(version.snapshot_sha256.encode(),html)
        foreign=env['res.company'].create({'name':'SYNTHETIC USD '+uuid4().hex,'currency_id':env.ref('base.USD').id})
        foreign_record=env['lu.annual.accounts'].create({'company_id':foreign.id,'period_start':'2024-01-01','period_end':'2024-12-31'})
        with self.assertRaisesRegex(UserError,'EUR company'):
            foreign_record._profile_inputs()
