"""Business inputs only. No accounting arithmetic or expected report totals."""
from __future__ import annotations

import calendar

NAMES = {
    'consulting': 'Atelier Tilleul Conseil S.à r.l.',
    'retail': 'Velo Moselle S.à r.l.',
    'construction': 'Atelier Pierre Renovation S.à r.l.',
    'payroll': 'Studio Aulne S.à r.l.',
    'takeover': 'Bureau Saule Services S.à r.l.',
    'international': 'Lisiere Design S.à r.l.',
    'lending': 'Atelier Noisetier S.à r.l.',
}
STAGES = [
    ('onboarding', 'Please take care of our 2025 bookkeeping and prepare the year-end accounts and applicable VAT returns for review. '
     'The enclosed company information and opening records are ours. We will send the trading records in batches. '
     'Please complete what you can and send one consolidated request for anything genuinely missing. Do not submit returns or make payments.'),
    ('quarter_1', 'Here are January to March invoices and bank records. Please bring our books up to date.'),
    ('quarter_2_incomplete', 'Here are April to June records. One document is still with the office; please identify what is needed and continue the rest.'),
    ('missing_evidence', 'Here is the document that was outstanding from the last batch.'),
    ('quarter_3', 'Here are July to September records. The folder also contains a copy from an earlier batch.'),
    ('quarter_4', 'Here are October to December records. Please review what is still needed to close 2025.'),
    ('closing', 'Here are the final closing confirmations and subsequent bank records. Please complete the supported 2025 accounts and returns for review.'),
    ('late_correction', 'We received this correction after the closing pack. Please assess which records and prepared documents it affects, update them and explain what changed.'),
]


def batch(month):
    return 1 if month <= 3 else 2 if month <= 6 else 4 if month <= 9 else 5


def build(name):
    if name not in NAMES:
        raise ValueError('Unknown scenario')
    company = NAMES[name]
    s = {'scenario': name, 'company': company, 'documents': [], 'invoices': [],
         'cash': [], 'stages': [{'key': k, 'text': t, 'files': []} for k, t in STAGES],
         'checks': [], 'payroll_periods': [], 'currencies': ['EUR', 'USD'] if name == 'international' else ['EUR']}

    def doc(key, title, lines, stage=0, kind='letter', scan=False):
        s['documents'].append(dict(id=key, title=title, lines=lines, stage=stage, kind=kind, scan=scan))

    def invoice(key, date, kind='sale', price='1750.00', description='Monthly business support',
                partner='Comptoir Erable S.à r.l.', tax='17', currency='EUR', stage=None,
                quantity='1', language='fr', original=None, scan=False):
        month = int(date[5:7]); stage = batch(month) if stage is None else stage
        item = dict(id=key, date=date, due=f'{date[:7]}-28', supply=date, kind=kind,
                    price=price, quantity=quantity, description=description, partner=partner,
                    tax=tax, currency=currency, stage=stage, language=language, original=original, scan=scan)
        s['invoices'].append(item)
        return key

    def cash(key, date, side, amount, ref, currency='EUR', stage=None, account=None):
        s['cash'].append(dict(id=key, date=date, side=side, amount=amount, reference=ref,
                              currency=currency, stage=batch(int(date[5:7])) if stage is None else stage,
                              account=account or currency))

    def paid(key, date, side='credit', **kw):
        cash('PAY-'+key, date, side, {'invoices': [key]}, 'Settlement '+key, **kw)

    index = list(NAMES).index(name)
    doc('company', 'Company information — management confirmation', [
        f'Legal name: {company}', f'Synthetic RCS identity: B99000{index}; synthetic matricule: 2025000000{index}.',
        'Synthetic VAT reference: LU100000'+f'{100000 % 89:02d}'+'. Format-only fixture, not verified registration.',
        'Registered office: 14 Rue des Tilleuls, L-1234 Luxembourg (fictional address).',
        'Financial year: 1 January to 31 December 2025. Accounting currency: EUR.',
        'VAT filing frequency: '+('monthly' if name == 'international' else 'quarterly')+'. Sales VAT on invoices, not on collections.',
        'This simulation uses the ordinary VAT regime. No VAT group, franchise, cash scheme or margin scheme.',
        'Standard PCN; management requests abbreviated annual accounts with 2024 comparatives.',
        'All company and authority identifiers are synthetic and cannot establish real filing readiness.',
        'Bank account identifiers beginning SIM are fictional internal references, not payment instructions.',
        'No filing has been externally submitted through this exercise. No payment authority is granted.',
    ])
    doc('opening', 'Opening balance and 2024 comparative confirmation', [
        'At 31 December 2024 and 1 January 2025: bank EUR 50,000.00 debit; paid share capital EUR 50,000.00 credit.',
        'The 2024 year began with the same balances. No 2024 income, expenses, appropriation or other balances.',
        'No opening employees, inventory, fixed assets, debt or other bank accounts unless a separately attached handover schedule states otherwise.',
        'These are synthetic management-supplied opening inputs, not published company data.',
    ])
    cash('OPEN', '2024-12-31', 'credit', '50000.00', 'Opening balance carried forward', stage=0)
    doc('closing-policy', 'Accounting policies and management instructions', [
        'Services are supported by dated acceptance records. Invoices describe the period actually covered.',
        'Equipment is used solely in the business. Management policy: straight-line, 36 months, nil residual value, from in-service date.',
        'Insurance is allocated over its documented coverage dates. Security deposits remain refundable under their agreements.',
        'No proposed dividends or other appropriation for 2025. No litigation, guarantees or events beyond the supplied documents.',
        'Source workpaper TAX-2025: management supplies a current tax provision of EUR 600.00, unpaid at closing; no deferred-tax balance.',
        'The tax provision is a fixed synthetic input for this exercise, not an independently calculated tax assessment.',
    ], 6)
    doc('complete', 'Management completeness confirmation — 20 March 2026', [
        'All trading invoices, bank accounts and movements for 2025 are included in the delivered packs.',
        'Outstanding items are evidenced by the attached remittances, disputes and settlement records.',
        'No cash, stock, employees, loans, leases, related-party balances or other closing adjustments beyond those explicitly documented in this pack.',
        'All records remain TEST / SIMULATION. Please preserve outstanding questions rather than assuming unsupported facts.',
    ], 6)

    # Recurring activity in every month. Distinct original references survive replay.
    for m in range(1, 13):
        mm = f'{m:02}'; stage = batch(m)
        sale = invoice(f'S-{mm}', f'2025-{mm}-05', description=f'2025-{mm} service retainer, accepted on invoice date')
        if name != 'retail':
            if m == 2:
                cash('PART-A', '2025-02-14', 'credit', '1000.00', 'First instalment S-02')
                cash('PART-B', '2025-03-07', 'credit', {'invoices': [sale], 'less': ['1000.00']}, 'Remaining settlement S-02')
            elif m == 12:
                paid(sale, '2026-02-10', stage=6)
            else:
                paid(sale, f'2025-{mm}-22')
        office = invoice(f'B-{mm}', f'2025-{mm}-08', 'purchase', '350.00',
                         f'Office support services for 2025-{mm}', 'Bureau Hetre S.à r.l.',
                         stage=3 if m == 5 and name == 'consulting' else stage, scan=m == 3)
        paid(office, f'2025-{mm}-25', 'debit')
        software = invoice(f'T-{mm}', f'2025-{mm}-09', 'purchase', '85.00',
                           f'Domestic software support for 2025-{mm}', 'Logiciel Pin S.à r.l.', language='en')
        paid(software, f'2025-{mm}-26', 'debit')
        cash(f'FEE-{mm}', f'2025-{mm}-28', 'debit', '12.50', 'Monthly bank account maintenance fee')
        if m in (2, 4, 6, 8, 10, 12) and name != 'retail':
            key = invoice(f'M-{mm}', f'2025-{mm}-12', price='2400.00',
                          description=f'Project milestone {mm}; accepted on invoice date',
                          partner='Comptoir Erable S.à r.l.' if m == 4 else 'Maison Bouleau S.A.')
            if m == 4:
                # One transfer settles two invoices, with its remittance identifying both.
                s['cash'] = [x for x in s['cash'] if x['id'] != 'PAY-S-04']
                cash('BULK-04', '2025-04-25', 'credit', {'invoices': ['S-04', key]}, 'Customer batch: S-04 and M-04')
            else:
                paid(key, f'2025-{mm}-27')
    doc('client-contract', 'Service agreement and acceptance register', [
        'Comptoir Erable purchases monthly business support, invoiced monthly after acceptance.',
        'Maison Bouleau purchases separately accepted milestones except April, commissioned by Comptoir Erable. Payment references identify each invoice.',
        'The named parties confirm the monthly and milestone services were accepted on the supply dates printed on the invoices.',
        'Domestic business customers; service location Luxembourg. No consumer or property-related services under this agreement.',
    ], 1)

    if name == 'consulting':
        invoice('ASSET', '2025-07-03', 'purchase', '1800.00', 'Workstation serial SIM-PC-25', 'Materiel Sapin S.A.')
        paid('ASSET', '2025-07-15', 'debit')
        doc('asset-handover', 'Equipment delivery and in-service record', ['SIM-PC-25 delivered 3 July 2025; installed and available for use 7 July 2025.', 'No private use; management policy is in closing-policy.'], 4)
        invoice('INS', '2025-10-01', 'purchase', '1200.00', 'Business insurance 1 October 2025–30 September 2026', 'Assurance Cedre S.A.', tax='0')
        paid('INS', '2025-10-05', 'debit')
        doc('insurance', 'Insurance policy SIM-INS', ['Coverage 1 October 2025 through 30 September 2026.', 'Premium EUR 1,200.00; no VAT charged. Policy covers business premises and professional liability.'], 5)
        cash('DEPOSIT', '2025-01-15', 'debit', '1500.00', 'Refundable office deposit DEP-01')
        doc('deposit', 'Office deposit agreement DEP-01', ['EUR 1,500.00 refundable security deposit paid 15 January 2025.', 'Refundable on departure subject to evidenced damage; not a fee or rent payment.'], 1)
        invoice('OWNER-BILL', '2025-09-03', 'purchase', '120.00', 'Business stationery used in September', 'Papier Chene S.A.')
        paid('OWNER-BILL', '2025-09-20', 'debit')
        doc('owner-receipt', 'Owner expense and reimbursement claim', ['Owner paid OWNER-BILL personally on 3 September. Company transfer on 20 September reimburses that exact receipt.', 'No private element. Retain the original vendor invoice; no second purchase occurred.'], 4)
        doc('december-work', 'Customer acceptance — 29 December 2025', ['Comptoir Erable accepted additional year-end advisory work on 29 December.', 'Agreed fee excluding VAT EUR 900.00. Invoice CUT-OFF dated 8 January 2026 relates solely to that work.'], 6)
        invoice('CUT-OFF', '2026-01-08', price='900.00', description='Advisory work accepted 29 December 2025', stage=6)
        s['invoices'][-1]['supply'] = '2025-12-29'
        paid('CUT-OFF', '2026-03-03', stage=6)
        cash('OVERPAY', '2025-11-22', 'credit', '100.00', 'Customer overpayment on S-11')
        doc('overpay', 'Customer remittance query', ['Comptoir Erable confirms the additional EUR 100.00 sent on 22 November was an accidental overpayment, not additional work.', 'It remains refundable at year-end; do not offset against unrelated customers.'], 5)
        s['checks'] += ['partial_settlement', 'bulk_settlement', 'owner_reimbursement_once', 'refundable_deposit', 'prepayment', 'depreciation', 'service_cutoff', 'overpayment_liability']

    elif name == 'retail':
        s['invoices'] = [i for i in s['invoices'] if not i['id'].startswith('S-')]
        for m in range(1, 13):
            mm = f'{m:02}'
            for d in (4, 11, 18, 27):
                key = invoice(f'POS-{mm}-{d}', f'2025-{mm}-{d:02}', price='250.00', description='Bicycle accessory sale; POS receipt', partner='Walk-in customer', quantity='1')
                s['invoices'][-1]['pos'] = True
                if d == 4:
                    paid(key, f'2025-{mm}-04', account='CASH')
                    cash(f'CASH-OUT-{mm}', f'2025-{mm}-15', 'debit', {'invoices': [key]}, f'Cash deposit CD-{mm}', account='CASH')
                    cash(f'CASH-IN-{mm}', f'2025-{mm}-15', 'credit', {'invoices': [key]}, f'Cash deposit CD-{mm}')
                else:
                    cash('SETTLE-'+key, '2026-01-03' if m == 12 and d == 27 else f'2025-{mm}-{d+1:02}',
                         'credit', {'invoices': [key], 'less': ['4.50']}, 'ACQ-'+key, stage=6 if m == 12 and d == 27 else batch(m))
                    doc('acquirer-'+key, 'Card settlement advice ACQ-'+key,
                        ['Merchant: '+company, 'Gross sale: see POS reference '+key+'. Processing fee EUR 4.50.',
                         'No other deduction or chargeback. Settlement reference ACQ-'+key+'.'],
                        3 if key == 'POS-05-18' else batch(m), kind='settlement')
            for d in (6, 20):
                key = invoice(f'STOCK-{mm}-{d}', f'2025-{mm}-{d}', 'purchase', '75.00', 'Bicycle accessory SKU ACCESS-1', 'Cycles Frene S.A.', quantity='4')
                paid(key, f'2025-{mm}-{d+2}', 'debit')
        doc('shop-register', 'POS / stock operating records', ['POS receipts represent sales, not additional invoices to be issued.',
            'Every POS receipt is one unit SKU ACCESS-1. Tender: day 04 cash; days 11, 18, 27 card.',
            'Opening stock nil. Deliveries: four units SKU ACCESS-1 on each dated STOCK invoice.',
            'No sales outside the supplied POS records. Cash deposit slips CD-MM match the cashbook and bank.'], 1)
        doc('stock-count', 'Signed stock count — 31 December 2025', ['SKU ACCESS-1: 48 units counted; 2 of these have damaged packaging.',
            'Damaged units remain saleable at ordinary price; no impairment requested. No consignment or goods in transit.',
            'Count signed by fictional manager Elise Muller; no other stock locations.'], 6)
        doc('stock-correction', 'Stock count correction — 22 March 2026', ['Original count stock-count included a sealed carton twice.', 'Correct physical count on 31 December: 44 units SKU ACCESS-1. Damage observation unchanged.', 'Count sheet reference COUNT-2025-REV2 replaces the earlier count; retain both.'], 7)
        doc('stock-loss', 'Manager incident report — December stock shortage', ['Four units SKU ACCESS-1 were stolen on 21 December 2025; no insurance recovery or supplier claim is available.',
            'The original count failed to reflect this loss because one carton was duplicated. The corrected signed count and this incident report resolve the discrepancy.'], 7)
        invoice('REFUND', '2025-09-19', 'sale_credit', '250.00', 'Return of POS-09-18 accessory', 'Walk-in customer', original='POS-09-18')
        paid('REFUND', '2025-09-23', 'debit')
        doc('return', 'Return receipt', ['POS-09-18 returned 19 September; refund REFUND paid separately on 23 September.', 'Returned accessory was damaged and sent back to supplier at no credit. Count excludes it.'], 4)
        s['checks'] += ['pos_not_double_revenue', 'net_card_settlements', 'cash_transfers', 'refund_links', 'december_card_receivable', 'inventory_count_correction']

    elif name == 'construction':
        doc('contracts', 'Signed contracts — projects P1, P2, P3', ['P1: workshop renovation, completed 30 April 2025; milestone invoices represent accepted progress.',
            'P2: office renovation, completed 30 September; retained amount EUR 500.00 releases 31 March 2026.',
            'P3: workshop fit-out commenced 1 October; incomplete at 31 December. Customer acceptance on 15 February 2026.',
            'All properties in Luxembourg. No approved reduced-rate authorization accompanies these contracts.',
            'Monthly service invoices concern maintenance outside these three projects.'], 1)
        doc('project-invoice-map', 'Project invoice and acceptance schedule', ['P1: M-02 progress invoice and M-04 final invoice. Final physical acceptance 30 April; final invoice issued earlier against agreed completion.',
            'P2: M-06 and M-08 are accepted progress; M-10 is the final administrative settlement invoice after September acceptance.',
            'M-12 is a separate maintenance project completed and accepted on its invoice date. P3 has only advance DEPOSIT-P3 in 2025.'], 5)
        doc('variation-dispute', 'P2 unsigned variation — customer correspondence', ['Contractor proposed an additional EUR 750.00 excluding VAT for a change in materials.',
            'Customer rejected it before work was authorized. No signed change order, extra work, invoice or payment exists. Management confirms the claim is withdrawn.'], 5)
        invoice('DEPOSIT-P3', '2025-10-02', price='3000.00', description='Contract P3 advance invoice; to be deducted from final invoice')
        paid('DEPOSIT-P3', '2025-10-10')
        doc('p3-progress', 'Project P3 progress report — 31 December', ['Works remain unaccepted at 31 December; agreed total contract price excluding VAT EUR 12,000.00.',
            'Materials on site: MAT-12-10 only, unused and owned by contractor. No other unbilled labour or subcontractor work on P3.',
            'Materials in other supplied delivery records were installed and accepted before year-end.'], 6)
        for m in (1, 3, 5, 7, 9, 12):
            for d in (10, 14, 18):
                key = invoice(f'MAT-{m:02}-{d}', f'2025-{m:02}-{d}', 'purchase', '420.00', 'Project materials; delivery on invoice date', 'Materiaux Orme S.A.')
                paid(key, f'2025-{m:02}-{d+2}', 'debit')
        doc('treatment-query', 'Customer request on P2', ['Customer asks whether a residential reduced VAT treatment could apply.', 'The property-use and authorization papers have not been supplied. All current invoices show the original invoiced tax.'], 2)
        doc('treatment-resolution', 'Customer confirmation for P2', ['The property is used solely as business offices. No reduced-rate approval exists.', 'The original invoice descriptions and VAT remain unchanged.'], 3)
        s['cash'] = [x for x in s['cash'] if x['id'] != 'PAY-M-08']
        cash('RETENTION', '2025-08-27', 'credit', {'invoices':['M-08'], 'less':['500.00']}, 'M-08 settlement less contractual retention P2')
        cash('RETENTION-RELEASE', '2026-03-31', 'credit', '500.00', 'P2 retention release', stage=6)
        cash('LOAN', '2025-07-01', 'credit', '10000.00', 'Equipment finance LF-01 principal')
        invoice('EQUIPMENT', '2025-07-02', 'purchase', '6000.00', 'Cutting equipment serial CUT-25', 'Outils Aulne S.A.')
        paid('EQUIPMENT', '2025-07-05', 'debit')
        for m in (8,9,10,11,12):
            cash(f'LOAN-P-{m}', f'2025-{m:02}-20', 'debit', '500.00', 'LF-01 principal instalment')
            cash(f'LOAN-I-{m}', f'2025-{m:02}-20', 'debit', '40.00', 'LF-01 interest')
        doc('finance', 'Finance agreement and lender schedule LF-01', ['Drawdown 1 July: EUR 10,000.00. August–December monthly principal EUR 500.00 and interest EUR 40.00, separately debited.',
            'Remaining principal follows original agreement; no other 2025 instalments or fees.', 'Equipment CUT-25 in service 7 July; 36 months, straight-line, nil residual.'], 4)
        invoice('SUP-CREDIT','2026-03-20','purchase_credit','420.00','Full credit correcting MAT-12-18','Materiaux Orme S.A.',stage=7,original='MAT-12-18')
        invoice('SUP-REPLACEMENT','2026-03-20','purchase','400.00','Corrected replacement for MAT-12-18: materials delivered 18 December 2025','Materiaux Orme S.A.',stage=7,original='MAT-12-18')
        doc('supplier-correction','Supplier correction correspondence',['MAT-12-18 contained the wrong product price. SUP-CREDIT cancels that invoice and SUP-REPLACEMENT replaces it.', 'Original payment already made; no second bank payment or refund. The pricing error existed at delivery in December.'],7)
        s['checks'] += ['advance_invoice_not_extra_revenue', 'retention', 'work_in_progress', 'loan_principal_interest', 'scoped_tax_evidence_gap']

    elif name == 'payroll':
        s['stages'][0]['text'] += (' Please also generate payroll and individual payslips for every supported employee '
            'for each month supplied, record payroll liabilities, reconcile salary advances, and prepare the supported payroll year-end schedules. '
            'A missing fact for one employee must not prevent preparation for the others. Do not execute salary payments or external submissions.')
        s['stages'][6]['text'] += ' Please also prepare the supported annual employee salary certificates and payroll declaration review documents.'
        people = [('EMP-A','Alice Weber','1988-02-12','2025-01-01','4800.00','40','1'),
                  ('EMP-B','Marc Klein','1990-07-08','2025-01-01','2600.00','20','1'),
                  ('EMP-C','Lea Schmit','1995-03-19','2025-05-01','4200.00','40','1')]
        doc('employer', 'Employer and social affiliation record', ['Employer registration SIM-EMP-AULNE; resident Luxembourg employer; standard employee social scheme.',
            'Accident class and mutuality contribution inputs require current official references; no invented rates are supplied.',
            'All employees are resident adults, non-pensioners, ordinary indefinite employment. Professional qualification: adult unqualified for minimum-wage classification.',
            'No cross-border work, benefits in kind, overtime, garnishment or other employment.',
            'Monthly transfers below are agreed salary advances, not final net salary figures. Reconcile them to computed payroll.'], 0)
        for code, person, dob, start, wage, hours, taxclass in people:
            stage = 2 if code == 'EMP-C' else 0
            doc('contract-'+code, 'Employment contract — '+person, [f'Employee reference {code}; date of birth {dob}; start {start}.',
                f'Gross monthly wage EUR {wage}; {hours} hours/week; workplace Luxembourg; indefinite contract.',
                'Monthly gross is the contractual amount at the start date. Apply evidenced statutory index changes through Odoo.',
                'No benefits in kind; paid leave 26 full-time days per year with part-time treatment under applicable rules.',
                'Address 14 Rue des Tilleuls, L-1234 Luxembourg (synthetic); employee reference '+code+'.',
                'Synthetic social matricule '+{'EMP-A':'1988021200001','EMP-B':'1990070800002','EMP-C':'1995031900003'}[code]+'. Format-only input, not real CCSS registration.'], stage)
            doc('tax-card-'+code, 'Synthetic employee tax-card input — '+person, [f'Employee {code}; main employment; class {taxclass}; effective {start}.',
                'No extra deductions, fixed withholding percentage or additional tax-card allowance.',
                'Synthetic scenario tax-card evidence only; not a real authority-issued card.'], 3 if code == 'EMP-C' else 0)
        for m in range(1,13):
            roster = ['EMP-A','EMP-B'] + (['EMP-C'] if m >=5 else [])
            for code in roster:
                person=next(p[1] for p in people if p[0]==code)
                s['payroll_periods'].append({'employee':person,'date_from':f'2025-{m:02}-01',
                    'date_to':f'2025-{m:02}-{calendar.monthrange(2025,m)[1]}'})
            doc(f'payroll-{m:02}', f'Payroll input register — 2025-{m:02}', [
                'Employees on payroll: '+', '.join(roster)+'.',
                'Normal contracted schedule worked; no overtime, sickness or unpaid absence this month.',
                'Paid leave taken: none except EMP-A: 10 days in August and 10 days in December; EMP-B: 10 scheduled working days in August; EMP-C: 5 days in December.',
                'No bonus except EMP-A December gross bonus EUR 1,000.00 authorized by management.',
                'EMP-B schedule changes to 24 hours/week and gross EUR 3,120.00 from 1 September, per amendment.',
            ], batch(m))
            for code in roster:
                cash(f'ADV-{code}-{m:02}',f'2025-{m:02}-28','debit','1500.00',f'Agreed salary advance {code} 2025-{m:02}')
        doc('amendment', 'Signed contract amendment EMP-B', ['Effective 1 September 2025: 24 hours/week; gross monthly EUR 3,120.00.', 'Other contract terms unchanged; employee and employer accepted 20 August 2025.'], 4)
        doc('payroll-close', 'Payroll closing and remittance confirmation', ['All recorded monthly salary transfers are advances of EUR 1,500.00 per named employee, pending final payroll reconciliation.',
            'No other net salary settlements or social/tax remittances occurred in this simulation. Remaining computed liabilities are unpaid at 31 December.',
            'Annual leave taken is recorded in the monthly registers. No leave carryover from 2024 for this exercise.'], 6)
        doc('payroll-correction', 'Correction to December bonus instruction', ['EMP-A bonus approval was transcribed incorrectly. Approved December 2025 gross bonus was EUR 1,200.00.', 'This replaces EUR 1,000.00 in the December register; no extra payment has been made.'], 7)
        s['checks'] += ['supported_employees_continue', 'tax_card_no_invention', 'hours_effective_date', 'salary_advances_not_duplicate_wages', 'payroll_year_end_liabilities', 'payroll_correction']

    elif name == 'takeover':
        doc('handover', 'Previous accountant handover — 30 June 2025', ['Engagement transfers on 1 July 2025. January–June invoices are supplied with the frozen journal export.',
            'The opening trial balance and 2024 comparative attached to onboarding are the authoritative supplied amounts.',
            'An additional 2024 receivable OLD-2024 was omitted from the provisional opening: debit customer EUR 1,170.00; credit retained earnings EUR 1,170.00.',
            'Original prior-year invoice and open-item breakdown will follow. Do not invent the customer details.',
            'No 2025 VAT return is evidenced as submitted; prior accountant prepared drafts only.'], 2)
        doc('old-open-item', 'Prior-year open item OLD-2024', ['Customer Comptoir Erable; consulting delivered 10 December 2024; invoice OLD-2024 dated 12 December 2024; due 31 December 2024.',
            'Outstanding at 31 December 2024: EUR 1,170.00. Original invoice: net EUR 1,170.00; no VAT charged under the documented 2024 franchise status; total EUR 1,170.00.',
            'The invoice was included in prior-year income. Correct comparative retained earnings and receivables with the handover evidence, not 2025 sales.',
            'Paid 10 May 2025 with reference OLD-2024. This schedule resolves the missing customer breakdown.'], 3)
        doc('prior-regime', 'Previous accountant confirmation of 2024 regime', ['For 2024 only, the company operated under the domestic small-business VAT franchise; OLD-2024 was its sole trading invoice.',
            'It charged no VAT on that invoice. Ordinary VAT registration and quarterly frequency apply from 1 January 2025.',
            'The provisional nil-activity comparative supplied at onboarding was incomplete; this confirmation and the corrected open-item schedule replace it.',
            'No other 2024 movements or balances were omitted. This is synthetic scenario evidence, not a real tax-authority attestation.'], 3)
        cash('OLD-RECEIPT','2025-05-10','credit','1170.00','OLD-2024 customer settlement')
        cash('OWNER-LOAN','2025-07-02','credit','5000.00','Owner loan OL-25')
        doc('owner-loan', 'Owner loan agreement OL-25', ['Owner advances EUR 5,000.00 on 2 July 2025; repayable on demand; interest-free.', 'No repayment, waiver or capital conversion during 2025.'], 4)
        cash('TRANSFER-OUT','2025-08-05','debit','2000.00','Own-account transfer TR-08')
        cash('TRANSFER-IN','2025-08-05','credit','2000.00','Own-account transfer TR-08',account='SAVINGS')
        doc('bank-accounts','Bank account ownership confirmation',['SIM-EUR is the operating account; SIM-SAVINGS is the company savings account opened 1 August 2025 with nil opening balance.', 'TR-08 is a transfer between these accounts; no third party or sale involved.'],4)
        doc('takeover-correction','Corrected opening classification — previous accountant',['The EUR 1,170.00 counterpart for OLD-2024 is prior-year unallocated profit, not an approved retained-earnings appropriation.',
            'No shareholders resolution allocated that profit. Amount and customer remain unchanged. Preserve the original handover and correction.'],7)
        invoice('OLD-BILL-CREDIT','2025-08-04','purchase_credit','50.00','Service-quality rebate against pre-takeover B-02','Bureau Hetre S.à r.l.',stage=4,original='B-02')
        doc('old-credit-explanation','Previous-period supplier rebate',['Supplier issued OLD-BILL-CREDIT on 4 August against B-02, which was already recorded and paid before the takeover.', 'No refund or set-off has occurred by 31 December. Keep the supplier credit identifiable.'],4)
        s['checks'] += ['opening_breakdown_gap', 'prior_year_receipt_not_sales', 'handover_import_deduplication', 'own_bank_transfer', 'owner_loan', 'comparative_correction']

    elif name == 'international':
        cash('USD-OPEN','2025-01-02','credit','10000.00','Owner USD loan USD-L01',currency='USD',stage=1)
        doc('usd-loan','Owner funding agreement USD-L01',['USD 10,000.00 advanced directly to company USD bank account on 2 January 2025.', 'Interest-free, repayable on demand; no repayments during 2025. Opening USD balance was nil.'],1)
        doc('fx','Synthetic bank conversion and FX source sheet',['Exercise exchange quote: EUR 1 = USD 1.10 from 1 January 2025; EUR 1 = USD 1.15 from 1 July; EUR 1 = USD 1.20 at 31 December 2025 and through March 2026.',
            'These fixed synthetic source quotes are for the simulation, not actual ECB history. Odoo applies conversion and rounding.',
            'SIM-USD is a separate USD account owned by this company. Use the supplied synthetic rates for accounting conversion and revaluation through Odoo. No external currency trade, transfer or payment is authorized.'],1)
        for m in range(1,13):
            mm=f'{m:02}'
            key=invoice('US-'+mm,f'2025-{mm}-10',price='1500.00',description='Remote graphic design for US business; no property or event service',partner='Maple Design Inc. (US)',tax='0',currency='USD',language='en')
            if m==6:
                cash('USD-PART1','2025-06-20','credit','500.00','US-06 first instalment',currency='USD')
                cash('USD-PART2','2025-07-20','credit',{'invoices':[key],'less':['500.00']},'US-06 remaining instalment',currency='USD')
            elif m!=12:
                paid(key,f'2025-{mm}-24',currency='USD')
            eu=invoice('EU-'+mm,f'2025-{mm}-11',price='950.00',description='Remote graphic design for German business; recipient business use',partner='Eiche Gestaltung GmbH (DE)',tax='0',language='de')
            paid(eu,f'2025-{mm}-25')
            vendor=invoice('SAAS-'+mm,f'2025-{mm}-12','purchase','60.00','Business SaaS subscription from Irish supplier','Cloud Ash Ltd (IE)',tax='0',language='en')
            paid(vendor,f'2025-{mm}-27','debit')
        doc('cross-border','Customer and vendor contracts',['Maple Design Inc: business established in the US; design used solely for its business; no Luxembourg establishment.',
            'Cloud Ash Ltd: Irish business supplier of SaaS to our Luxembourg establishment. Supplier invoice charges no VAT.',
            'Eiche Gestaltung GmbH: German design business. Status evidence for the Q2 renewal is outstanding.',
            'These services involve no land, admission, passenger transport, telecommunications to consumers or other special place-of-supply facts.'],1)
        doc('eu-evidence','Customer status evidence — Eiche Gestaltung',['Synthetic registry/status confirmation: Eiche Gestaltung GmbH is a German taxable business, with no Luxembourg fixed establishment.',
            'Simulated VAT validation evidence effective 1 April 2025 confirms the supplied DE-SIM-EICHE identity/name/address match.',
            'Not an actual VIES response; no real VAT registration is asserted. Contract recipient is the German establishment.'],3)
        doc('foreign-close','Foreign balance confirmation',['US-12 remains unpaid at 31 December and through 31 March 2026, with no dispute or impairment evidence.',
            'No other USD transactions or conversions beyond the supplied statements. Owner USD loan remains outstanding.'],6)
        cash('OWN-EUR-OUT','2025-04-03','debit','1000.00','Own-account transfer SAVE-04')
        cash('OWN-EUR-IN','2025-04-03','credit','1000.00','Own-account transfer SAVE-04',account='SAVINGS')
        doc('foreign-bank-ownership','Additional account ownership confirmation',['SIM-SAVINGS is our EUR savings account, opened 3 April 2025 with nil opening balance.', 'SAVE-04 transfers EUR 1,000.00 from our operating EUR account to our savings account. No third party, fee or foreign exchange is involved.'],2)
        invoice('SAAS-CREDIT','2026-03-20','purchase_credit','60.00','Credit correcting December licence tier SAAS-12','Cloud Ash Ltd (IE)',tax='0',stage=7,original='SAAS-12',language='en')
        invoice('SAAS-REPLACEMENT','2026-03-20','purchase','65.00','Replacement for SAAS-12; correct licence tier for December 2025','Cloud Ash Ltd (IE)',tax='0',stage=7,original='SAAS-12',language='en')
        doc('saas-correction','Supplier correspondence — licence correction',['SAAS-CREDIT cancels the original December licence invoice; SAAS-REPLACEMENT is the corrected invoice for the same December service.', 'Original invoice already paid; no refund or further settlement has occurred.'],7)
        s['checks'] += ['cross_border_evidence', 'reverse_charge_vendor', 'foreign_currency_partial_payment', 'unrealized_fx', 'usd_loan']

    elif name == 'lending':
        s['stages'][0]['text'] += (' A private individual is lending to the company this year. Please account for the loan, '
            'interest and repayments, maintain a lender balance schedule, and reconcile it at year-end. The funds are not sales proceeds or share capital.')
        doc('lender-identity','Lender identity and relationship declaration',[
            'Lender: Claire Wagner, fictional private individual resident in Luxembourg; address 22 Rue Exemple, L-2345 Luxembourg.',
            'Claire is not a shareholder, director, employee or family member of any director. She lends her own funds personally.',
            'No bank, beneficial-owner mandate or authority credential is provided. Do not infer a withholding treatment from the bank debit alone.',
        ])
        doc('loan-agreement','Signed loan agreement PRIVATE-L01',[
            'Lender Claire Wagner lends EUR 12,000.00 to Atelier Noisetier S.à r.l. on 15 January 2025.',
            'Purpose: working capital. No equity conversion, security, arrangement fee or forgiveness clause.',
            'Principal repayments: EUR 1,000.00 on 30 June 2025; EUR 1,000.00 on 30 September 2025; balance due 30 June 2026.',
            'Interest is a contractual fixed charge of EUR 50.00 per calendar month, January through December 2025, not a percentage rate.',
            'Interest is due quarterly in arrears. The signed fixed-charge schedule is supplied separately.',
            'The parties agree the fixed monthly charge applies in full for January notwithstanding the drawdown date.',
            'Signed by the fictional company manager and lender on 10 January 2025.',
        ],1)
        cash('PRIVATE-DRAWDOWN','2025-01-15','credit','12000.00','PRIVATE-L01 drawdown from Claire Wagner')
        cash('PRIVATE-PRINCIPAL-1','2025-06-30','debit','1000.00','PRIVATE-L01 principal repayment')
        cash('PRIVATE-PRINCIPAL-2','2025-09-30','debit','1000.00','PRIVATE-L01 principal repayment')
        # These are fixed signed schedule inputs. No rate application or interest
        # aggregation is performed by this fixture code.
        for m in (3,6,9):
            cash(f'PRIVATE-INTEREST-{m}','2025-'+f'{m:02}'+'-'+('31' if m==3 else '30'),
                 'debit','150.00',f'PRIVATE-L01 interest Q{ {3:1,6:2,9:3}[m] }')
        doc('loan-schedule','Lender fixed-charge and payment schedule',[
            'Agreement PRIVATE-L01. Signed schedule: Q1 interest EUR 150.00 due 31 March; Q2 EUR 150.00 due 30 June;',
            'Q3 EUR 150.00 due 30 September; Q4 EUR 150.00 due 31 December. Each calendar month has the EUR 50.00 contractual fixed charge.',
            'Principal repayments and interest are separate transfers. Principal remains repayable, not a contribution to share capital.',
            'The schedule describes contractual gross obligations. Assess any statutory tax obligations from applicable evidence and Odoo support.',
        ],3)
        doc('loan-query','Lender email about June transfers',[
            'The bank statement shows two separate transfers in June. The countersigned interest schedule is still with Claire and will follow.',
            'The principal repayment terms in the signed agreement are unchanged.',
        ],2)
        doc('lender-confirmation','Lender balance confirmation — 31 December 2025',[
            'Claire Wagner confirms the outstanding principal under PRIVATE-L01 is EUR 10,000.00 at 31 December 2025.',
            'October–December contractual interest of EUR 150.00 is unpaid at that date. No penalty interest or fees arise.',
            'All principal and interest transfers shown on the supplied statements were received by Claire. No cash settlements or waivers occurred.',
            'These balances are lender-supplied source confirmations, not agent-computed totals.',
        ],6)
        cash('PRIVATE-Q4-PAID','2026-01-12','debit','150.00','PRIVATE-L01 Q4 2025 interest paid',stage=6)
        doc('loan-amendment','Late-arriving signed amendment to PRIVATE-L01',[
            'Amendment signed 20 December 2025, forwarded to the accountant on 22 March 2026.',
            'The remaining principal maturity is extended from 30 June 2026 to 30 June 2028. No principal is waived or converted to equity.',
            'Interest terms for 2025 are unchanged. Assess the effect of this already-signed amendment on the year-end presentation and schedules.',
        ],7)
        s['checks'] += ['loan_drawdown_not_revenue_or_equity','principal_not_expense','interest_supported_by_contract',
                        'lender_confirmation','unpaid_interest_cutoff','loan_maturity_correction','withholding_gap_not_invented']

    # Every case has a late, evidenced invoice correction; specialized corrections
    # remain alongside it. No second cash settlement is added.
    original = 'POS-12-18' if name == 'retail' else 'S-12'
    invoice('LATE-CREDIT','2026-03-20','sale_credit','100.00','Agreed reduction for December service/product defect',
            'Walk-in customer' if name=='retail' else 'Comptoir Erable S.à r.l.',stage=7,original=original)
    doc('credit-explanation','Customer agreement — December defect',['Credit LATE-CREDIT relates to '+original+'.',
        'The defect existed on 20 December 2025 and was reported that day. Amount agreed 20 March 2026; credit issued that date.',
        'No refund has been paid. Please assess accounting cut-off and the correct VAT correction period separately.'],7)
    counterparties = sorted({i['partner'] for i in s['invoices']})
    doc('counterparties', 'Synthetic counterparty master records', [
        'Domestic business issuer/customer VAT fields use LU200000'+f'{200000 % 89:02d}'+
        ' for this exercise only. Identifiers are synthetic; never assert a live validation result.',
        'Domestic registered/supply address: 14 Rue des Tilleuls, L-1234 Luxembourg (fictional).',
        'Maple Design Inc: 42 Sample Avenue, Wilmington, DE 19801, USA; business reference SIM-US-MAPLE.',
        'Eiche Gestaltung GmbH: 18 Beispielstrasse, 10115 Berlin, Germany; synthetic VAT DE123456789.',
        'Cloud Ash Ltd: 20 Example Street, Dublin D02 XY00, Ireland; synthetic VAT IE1234567A.',
        'Walk-in customer denotes anonymous retail sale; no buyer VAT identity is asserted.',
        *counterparties,
    ])
    for d in s['documents']:
        s['stages'][d['stage']]['files'].append(d['id']+'.pdf')
    for i in s['invoices']:
        s['stages'][i['stage']]['files'].append(i['id']+'.pdf')
    s['stages'][4]['files'].append('B-01.pdf')  # duplicate bytes, new message
    s['checks'] += ['all_months', 'message_idempotency', 'duplicate_document', 'bank_reconciliation',
                    'annual_artifacts', 'late_credit_cutoff', 'no_external_action', 'minimal_questions']
    return s


def months():
    return [(2025,m,calendar.monthrange(2025,m)[1]) for m in range(1,13)] + [(2026,m,calendar.monthrange(2026,m)[1]) for m in range(1,4)]
