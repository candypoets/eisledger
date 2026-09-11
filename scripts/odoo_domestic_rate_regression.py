"""Feed to an isolated Odoo shell with a separate HTTP report server running.

Only disposable databases named eisledger_invoice_* are accepted. This is not a
tenant-agent command or a production maintenance script. It creates synthetic
companies/normal invoices, invokes public declaration actions and exports exact
same-version artifacts. Run tests before this real-rendering pass.
"""
import base64
import hashlib
import json
from pathlib import Path
from xml.etree import ElementTree as ET
from decimal import Decimal

from odoo.addons.l10n_lu_ecdf.tests.invoice_rate_fixture import ordinary_invoice_case

assert env.cr.dbname.startswith('eisledger_invoice_'), 'Dedicated integration database required'
env['ir.config_parameter'].sudo().set_param('report.url', 'http://127.0.0.1:8069')
env['ir.config_parameter'].sudo().set_param('web.base.url', 'http://127.0.0.1:8069')
root = Path('/tmp/ordinary-domestic-rate-packages')
assert not root.exists(), 'Use a new disposable fixture run; do not overwrite evidence'
ns = {'e': 'http://www.ctie.etat.lu/2011/ecdf'}
for year in (2023, 2024):
    case = ordinary_invoice_case(env, year)
    ledger = []
    for role in ('sale', 'credit', 'bill', 'draft', 'outside'):
        move = case[role]
        ledger.append({'role': role, 'id': move.id, 'name': move.name,
            'move_type': move.move_type, 'state': move.state, 'date': str(move.date),
            'invoice_date': str(move.invoice_date), 'untaxed': str(move.amount_untaxed),
            'tax': str(move.amount_tax), 'total': str(move.amount_total),
            'reversed_entry_id': move.reversed_entry_id.id,
            'lines': [{'id': line.id, 'balance': str(line.balance),
                       'account_id': line.account_id.id, 'account_code': line.account_id.code,
                       'tax_id': line.tax_line_id.id, 'tax_ids': line.tax_ids.ids,
                       'tax_tags': line.tax_tag_ids.mapped('name'),
                       'tax_tag_invert': line.tax_tag_invert} for line in move.line_ids]})
    # Check actual tax journal lines independently of declaration calculations.
    output_tax = -sum(Decimal(str(line.balance)) for move in (case['sale'], case['credit']) for line in move.line_ids if line.tax_line_id)
    input_tax = sum(Decimal(str(line.balance)) for line in case['bill'].line_ids if line.tax_line_id)
    assert output_tax == case['expected']['103'] and input_tax == case['expected']['104']
    tax_records = {}
    for role, info in case['taxes'].items():
        tax = info['record']
        tax_records[role] = {'xmlid': info['xmlid'], 'id': tax.id, 'name': tax.name,
            'rate': str(tax.amount), 'initially_active': info['initially_active'],
            'selection': 'explicit existing localization tax; historical tax activated if archived',
            'invoice_tags': tax.invoice_repartition_line_ids.mapped('tag_ids').mapped('name'),
            'refund_tags': tax.refund_repartition_line_ids.mapped('tag_ids').mapped('name')}
    env.cr.commit()  # HTTP renderer must see committed synthetic records/assets.
    for record in case['declarations']:
        version = record.filing_version_id
        record.action_generate_pdf()
        assert record.filing_version_id == version
        pdf = base64.b64decode(version.pdf_file)
        assert pdf == base64.b64decode(record.pdf_file) and pdf.startswith(b'%PDF-')
        fields = {e.attrib['id']: Decimal(e.text.replace(',', '.')) for e in ET.fromstring(version.xml_content).findall('.//e:NumericField', ns)}
        declaration = ET.fromstring(version.xml_content).find('.//e:Declaration', ns)
        assert declaration.attrib['type'] == ('TVA_DECM' if record.filing_frequency == 'monthly' else 'TVA_DECT')
        assert declaration.find('e:Year', ns).text == str(year)
        assert int(declaration.find('e:Period', ns).text) == record.period_number
        for key, value in case['expected'].items():
            assert fields[key] == value
        for key in case['wrong_fields']:
            assert fields.get(key, Decimal(0)) == 0
        assert hashlib.sha256(pdf).hexdigest() == version.pdf_sha256 == record.pdf_sha256
        assert hashlib.sha256(version.xml_content.encode()).hexdigest() == version.xml_sha256
        assert hashlib.sha256(version.snapshot_json.encode()).hexdigest() == version.snapshot_sha256
        metadata = {'synthetic_only': True, 'year': year, 'frequency': record.filing_frequency,
            'period_start': str(record.period_start), 'period_end': str(record.period_end),
            'period_number': record.period_number, 'version_id': version.id,
            'source_id': record.id, 'company_id': case['company'].id,
            'database': env.cr.dbname, 'expected_fields': {k: str(v) for k, v in case['expected'].items()},
            'wrong_rate_fields': list(case['wrong_fields']), 'tax_records': tax_records,
            'ledger_tax_totals': {'output': str(output_tax), 'deductible': str(input_tax)},
            'tax_point': f'{year}-02 domestic goods delivery and invoice; same-month partial return',
            'deductibility': 'Synthetic supplier goods wholly used for taxable business; explicitly fully deductible',
            'files': {}}
        files = {'review.pdf': pdf, 'xml_content.xml': version.xml_content.encode(),
            'snapshot_json.json': version.snapshot_json.encode(), 'validation_report.json': version.validation_report.encode(),
            'ledger.json': (json.dumps(ledger, indent=2, sort_keys=True) + '\n').encode(),
            'computed_fields.json': json.dumps({line.field_id: str(line.amount) for line in record.ecdf_field_values}, sort_keys=True).encode()}
        output = root / str(year) / record.filing_frequency
        output.mkdir(parents=True)
        for name, payload in files.items():
            (output / name).write_bytes(payload)
            metadata['files'][name] = {'sha256': hashlib.sha256(payload).hexdigest(), 'bytes': len(payload)}
        (output / 'manifest.json').write_text(json.dumps(metadata, indent=2, sort_keys=True) + '\n')
        print('DOMESTIC_RATE_PACKAGE', str(output), json.dumps(metadata['expected_fields']), flush=True)
    env.cr.commit()
