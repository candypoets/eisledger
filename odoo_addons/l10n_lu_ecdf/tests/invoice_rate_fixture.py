"""Synthetic ordinary domestic goods, same-year tax points; no tag overrides.

Reusable by isolated ORM tests and the real-PDF integration driver. The standard
Odoo LU chart supplies the taxes and repartition tags. Historical archived taxes
are explicitly activated/selected, not chosen automatically from invoice dates.
"""
from decimal import Decimal
import json
from uuid import uuid4


def ordinary_invoice_case(env, year):
    assert year in (2023, 2024)
    company = env['res.company'].create({
        # A retained integration package may already own the descriptive name.
        'name': f'SYNTHETIC LU ordinary domestic {year} — NOT FOR FILING {uuid4().hex[:12]}',
        'country_id': env.ref('base.lu').id,
        'currency_id': env.ref('base.EUR').id,
        'l10n_lu_ecdf_matricule': '20210000000',
        'l10n_lu_ecdf_file_prefix': 'ABCDEF', 'l10n_lu_ecdf_interface': 'ABCDEF',
    })
    env = env(context={**env.context, 'allowed_company_ids': company.ids})
    company = env.company
    env['account.chart.template'].try_loading('lu', company, install_demo=False)
    assert company.country_id.code == 'LU' and company.currency_id.name == 'EUR'
    rate = 16 if year == 2023 else 17
    taxes = {}
    for use, code in [('sale', 'VB'), ('purchase', 'AB')]:
        xmlid = f'account.{company.id}_lu_2015_tax_{code}-PA-{rate}'
        tax = env.ref(xmlid).with_context(active_test=False)
        assert tax.company_id == company and tax.amount == rate and tax.type_tax_use == use
        taxes[use] = {'record': tax, 'xmlid': xmlid, 'initially_active': tax.active}
        # Normal configuration action: expose the existing archived historical tax.
        tax.active = True
    partner = env['res.partner'].create({'name': f'SYNTHETIC domestic counterparty {year}',
                                         'country_id': env.ref('base.lu').id})
    revenue = env['account.account'].search([('company_id', '=', company.id), ('account_type', '=', 'income'), ('deprecated', '=', False)], limit=1)
    expense = env['account.account'].search([('company_id', '=', company.id), ('account_type', '=', 'expense'), ('deprecated', '=', False)], limit=1)
    assert revenue and expense

    def invoice(kind, net, day, post=True):
        purchase = kind == 'in_invoice'
        move = env['account.move'].create({'move_type': kind, 'partner_id': partner.id,
            'invoice_date': day, 'date': day, 'ref': f'SYNTHETIC {kind} {net} {day}',
            'invoice_line_ids': [(0, 0, {'name': 'Ordinary domestic goods; delivered/invoiced same day; business use fully deductible' if purchase else 'Ordinary domestic goods; delivered/invoiced same day',
                'quantity': 1, 'price_unit': net, 'account_id': (expense if purchase else revenue).id,
                'tax_ids': [(6, 0, taxes['purchase' if purchase else 'sale']['record'].ids)]})]})
        if post:
            move.action_post()
        return move

    sale = invoice('out_invoice', 100, f'{year}-02-10')
    credit = sale._reverse_moves(default_values_list=[{
        'date': f'{year}-02-20', 'invoice_date': f'{year}-02-20',
        'ref': 'SYNTHETIC partial return of same February goods — not prior-year adjustment'}])
    assert credit.state == 'draft' and credit.move_type == 'out_refund'
    credit.invoice_line_ids.filtered(lambda line: line.display_type == 'product').write({'price_unit': 20})
    credit.action_post()
    bill = invoice('in_invoice', 50, f'{year}-02-12')
    draft = invoice('out_invoice', 1000, f'{year}-02-15', post=False)
    outside = invoice('out_invoice', 1000, f'{year}-04-15')
    assert credit.reversed_entry_id == sale
    base, taxfield = ('901', '902') if year == 2023 else ('701', '702')
    wrong = ('701', '702') if year == 2023 else ('901', '902')
    output = Decimal(str(sale.amount_tax)) - Decimal(str(credit.amount_tax))
    deductible = Decimal(str(bill.amount_tax))
    net = Decimal(str(sale.amount_untaxed)) - Decimal(str(credit.amount_untaxed))
    expected = {base: net, taxfield: output, '458': deductible,
                '472': net, '454': net, '012': net,
                '022': net, '037': net,
                '076': output, '103': output, '104': deductible, '105': output - deductible}
    declarations = []
    for frequency, start, end in [('monthly', f'{year}-02-01', f'{year}-02-{29 if year == 2024 else 28}'),
                                  ('quarterly', f'{year}-01-01', f'{year}-03-31')]:
        record = env['lu.vat.declaration'].create({'filing_frequency': frequency, 'period_start': start, 'period_end': end})
        record.action_generate_xml()
        record.action_validate_xml()
        values = json.loads(record.filing_version_id.snapshot_json)['fields']
        assert json.loads(record.calculation_trace_json)['odoo_report_derived_fields']['472'] == str(net.quantize(Decimal('0.01')))
        for key, amount in expected.items():
            assert Decimal(values[key]) == amount, (year, frequency, key, values[key], str(amount))
        for key in wrong:
            assert Decimal(values.get(key, '0')) == 0, (year, key, values[key])
        computed = {line.field_id: Decimal(str(line.amount)) for line in record.ecdf_field_values}
        for key, amount in expected.items():
            assert computed[key] == amount
        assert not record.ecdf_field_values.filtered(lambda line: line.source == 'manual')
        declarations.append(record)
    return {'env': env, 'company': company, 'taxes': taxes, 'sale': sale, 'credit': credit,
            'bill': bill, 'draft': draft, 'outside': outside, 'declarations': declarations,
            'expected': expected, 'wrong_fields': wrong}
