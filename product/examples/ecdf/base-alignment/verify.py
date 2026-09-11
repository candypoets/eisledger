"""Read-only verification: uv run python product/examples/ecdf/base-alignment/verify.py."""
import hashlib
import json
import re
import subprocess
from decimal import Decimal
from pathlib import Path
from xml.etree import ElementTree as ET
import xmlschema

root = Path(__file__).resolve().parent
repo = root.parents[3]
schema = xmlschema.XMLSchema(repo / 'odoo_addons/l10n_lu_ecdf_base/resources/forms/ecdf-v2.xsd')
ns = {'e': 'http://www.ctie.etat.lu/2011/ecdf'}
results = []
for path in sorted(root.glob('*/manifest.json')):
    folder = path.parent
    manifest = json.loads(path.read_text())
    assert manifest['synthetic_only'] is True
    for name, meta in manifest['files'].items():
        data = (folder / name).read_bytes()
        assert len(data) == meta['bytes']
        assert hashlib.sha256(data).hexdigest() == meta['sha256']
    snapshot = json.loads((folder / 'snapshot_json.json').read_text())
    schema.validate(folder / 'xml_content.xml')
    xml = ET.parse(folder / 'xml_content.xml')
    forms = snapshot['forms']
    numeric_count = 0
    for declaration in xml.findall('.//e:Declaration', ns):
        values = forms[declaration.attrib['type']]
        for node in declaration.findall('.//e:NumericField', ns) + declaration.findall('.//e:Choice', ns):
            key = node.attrib['id']
            if declaration.attrib['type'] == 'CA_PLANCOMPTA' and node.tag.endswith('}Choice'):
                assert key in {'2947', '2948', '2949'} and node.text == '1'
            else:
                assert Decimal(node.text.replace(',', '.')) == Decimal(str(values[key])), (folder, node.attrib)
            numeric_count += 1
    pdf_rows = 0
    for name in manifest['files']:
        if not name.endswith('.pdf'):
            continue
        text = subprocess.check_output(['pdftotext', '-layout', str(folder / name), '-'], text=True)
        for hashed in ('xml_content.xml', 'snapshot_json.json'):
            assert manifest['files'][hashed]['sha256'] in text
        if name == 'review.pdf':
            for form, values in forms.items():
                for key, value in values.items():
                    assert re.search(re.escape(form) + r'\s+' + re.escape(key) + r'\s+' + re.escape(str(value)) + r'(?=\s|$)', text), (folder, key)
                    pdf_rows += 1
        else:
            form = {'pcn.pdf':'CA_PLANCOMPTA', 'balance.pdf':'CA_BILANABR', 'pnl.pdf':'CA_COMPPABR'}[name]
            values = forms[form]
            for key, value in values.items():
                if form != 'CA_PLANCOMPTA' and not int(key) % 2:
                    continue
                ending = re.escape(str(value))
                if form != 'CA_PLANCOMPTA':
                    ending += r'\s+' + re.escape(str(values.get(str(int(key)+1), '0.00')))
                assert re.search(r'^\s*' + re.escape(key) + r'\s+[^\n]*?\s+' + ending + r'\s*$', text, re.M), (folder, form, key, value)
                pdf_rows += 1
    if 'expected_701' in manifest['checks']:
        for key in ('701', '702'):
            assert Decimal(snapshot['fields'][key]) == Decimal(manifest['checks']['expected_' + key])
        assert snapshot['tax_recalculated'] is False
    results.append({'package': folder.name, 'version_id': manifest['version_id'], 'xml_numeric_and_choice_fields': numeric_count, 'pdf_rows': pdf_rows, 'hashes_verified': True, 'original_v2_xsd': 'passed', 'mismatches': 0})
assert len(results) == 5
print(json.dumps({'packages': results, 'total_xml_fields': sum(r['xml_numeric_and_choice_fields'] for r in results), 'total_pdf_rows': sum(r['pdf_rows'] for r in results), 'authority_acceptance': False}, indent=2))
