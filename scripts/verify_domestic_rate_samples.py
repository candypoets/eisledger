"""Verify exact invoice-generated XML/PDF packages; requires pdftotext.

Usage: python3 scripts/verify_domestic_rate_samples.py PACKAGE_ROOT
Read-only: prints JSON results, does not regenerate or repair evidence.
"""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
from decimal import Decimal
from xml.etree import ElementTree as ET

root = Path(sys.argv[1])
ns = {'e': 'http://www.ctie.etat.lu/2011/ecdf'}
results = []
for year in (2023, 2024):
    for frequency in ('monthly', 'quarterly'):
        path = root / str(year) / frequency
        manifest = json.loads((path / 'manifest.json').read_text())
        assert manifest['synthetic_only'] and manifest['year'] == year
        for name, expected in manifest['files'].items():
            content = (path / name).read_bytes()
            assert len(content) == expected['bytes']
            assert hashlib.sha256(content).hexdigest() == expected['sha256']
        snapshot = json.loads((path / 'snapshot_json.json').read_text())
        computed = json.loads((path / 'computed_fields.json').read_text())
        xml = ET.fromstring((path / 'xml_content.xml').read_bytes())
        declaration = xml.find('.//e:Declaration', ns)
        form = 'TVA_DECM' if frequency == 'monthly' else 'TVA_DECT'
        assert declaration.attrib['type'] == form
        assert declaration.find('e:Year', ns).text == str(year)
        assert int(declaration.find('e:Period', ns).text) == manifest['period_number']
        fields = {e.attrib['id']: Decimal(e.text.replace(',', '.')) for e in declaration.findall('.//e:NumericField', ns)}
        text = subprocess.check_output(['pdftotext', '-layout', str(path / 'review.pdf'), '-']).decode()
        period = 'M2' if frequency == 'monthly' else 'Q1'
        assert f'TVA {year} {period}' in text and form in text
        for name in ('xml_content.xml', 'snapshot_json.json'):
            assert manifest['files'][name]['sha256'] in text
        rows = dict(re.findall(form + r'\s+(\d{3})\s+(-?\d+\.\d+)', text))
        for key, value in snapshot['fields'].items():
            assert Decimal(value) == Decimal(rows[key]) == Decimal(computed[key])
            if key in fields:
                assert fields[key] == Decimal(value)
            else:
                assert Decimal(value) == 0
        for key, value in manifest['expected_fields'].items():
            assert fields[key] == Decimal(value) == Decimal(rows[key])
        for key in manifest['wrong_rate_fields']:
            assert fields.get(key, 0) == Decimal(rows.get(key, '0')) == 0
        # Independent invoice/tax-line controls from exported actual posted lines.
        ledger = {entry['role']: entry for entry in json.loads((path / 'ledger.json').read_text())}
        assert ledger['draft']['state'] == 'draft'
        assert ledger['outside']['date'] == f'{year}-04-15'
        assert ledger['credit']['reversed_entry_id'] == ledger['sale']['id']
        output = -sum(Decimal(line['balance']) for role in ('sale', 'credit') for line in ledger[role]['lines'] if line['tax_id'])
        deductible = sum(Decimal(line['balance']) for line in ledger['bill']['lines'] if line['tax_id'])
        assert output == fields['103'] and deductible == fields['104']
        assert fields['105'] == output - deductible
        results.append({'year': year, 'frequency': frequency, 'version_id': manifest['version_id'],
            'pdf_rows': len(rows), 'xml_fields': len(fields), 'output': str(output),
            'deductible': str(deductible), 'payable': str(fields['105']), 'mismatches': 0})
print(json.dumps(results, indent=2))
