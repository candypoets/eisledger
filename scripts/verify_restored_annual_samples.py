"""Read-only exact-schema, immutable-hash and field/PDF checks of synthetic exports."""
import hashlib,json,re,subprocess
import xmlschema
from pathlib import Path
from decimal import Decimal
from xml.etree import ElementTree as ET
repo=Path(__file__).resolve().parents[1]
root=repo/'product/examples/ecdf/annual-restored'
schema=xmlschema.XMLSchema(repo/'odoo_addons/l10n_lu_ecdf_base/resources/forms/ecdf-v2.xsd')
results=[]
for path in sorted(root.rglob('manifest.json')):
    folder=path.parent; manifest=json.loads(path.read_text())
    for name,meta in manifest['files'].items():
        data=(folder/name).read_bytes()
        assert len(data)==meta['bytes'] and hashlib.sha256(data).hexdigest()==meta['sha256']
    snapshot=json.loads((folder/'snapshot_json.json').read_text())
    text=subprocess.check_output(['pdftotext','-layout',str(folder/'review.pdf'),'-'],text=True)
    for name in ['xml_content.xml','snapshot_json.json']:
        assert manifest['files'][name]['sha256'] in text
    xml=ET.fromstring((folder/'xml_content.xml').read_bytes())
    schema.validate(folder/'xml_content.xml')
    numeric={node.attrib['id']:Decimal(node.text.replace(',','.')) for node in xml.iter() if node.tag.endswith('}NumericField')}
    fields={**snapshot['fields'],**snapshot.get('choices',{})}
    for key,value in numeric.items():
        assert key in fields or key in {'412','413'},(folder,'unmapped XML field',key)
        if key in fields: assert value==Decimal(str(fields[key])),(folder,key,value,fields[key])
    choices={node.attrib['id']:int(node.text) for node in xml.iter() if node.tag.endswith('}Choice')}
    for key,value in (choices.items() if 'choices' in snapshot else []):
        assert value==int(snapshot['choices'][key]),(folder,'choice',key)
    for row in snapshot.get('expense_rows',[]):
        for key,value in row.items():
            nodes=[node for node in xml.iter() if node.attrib.get('id')==key]
            assert any((Decimal(node.text.replace(',','.'))==Decimal(str(value)) if key in {'412','413'} else node.text==str(value)) for node in nodes),(folder,'expense',key)
    forms=snapshot.get('forms') or {snapshot['type']:snapshot['fields']}
    rows=0
    for form,values in forms.items():
        for key,value in values.items():
            pattern=re.escape(str(form))+r'\s+'+re.escape(str(key))+r'\s+'+re.escape(str(value))+r'(?=\s|$)'
            assert re.search(pattern,text),(folder,form,key,value)
            rows+=1
    for key,value in manifest.get('checks',{}).get('expected_from_odoo',{}).items():
        assert Decimal(str(fields[key]))==Decimal(value),(folder,'Odoo expected',key)
    results.append({'package':str(folder.relative_to(root)),'version_id':manifest['version_id'],'pdf_rows_checked':rows,'xml_numeric_fields':len(numeric),'hashes_verified':True,'official_original_v2_xsd':'passed','mismatches':0,'authority_accepted':False})
print(json.dumps({'packages':results,'total_packages':len(results),'total_pdf_rows':sum(r['pdf_rows_checked'] for r in results),'total_xml_numeric_fields':sum(r['xml_numeric_fields'] for r in results)},indent=2))
