"""Offline exact-package validation; requires xmlschema and pdftotext."""
import argparse
import hashlib
import json
import re
import subprocess
from decimal import Decimal
from pathlib import Path
import xml.etree.ElementTree as ET
from ecdf_service_loader import load_services


def verify(root):
    load_services()
    from odoo.addons.l10n_lu_ecdf_base.services.ecdf import validate_official_v2, ECDF_NAMESPACE
    tag=lambda name:f'{{{ECDF_NAMESPACE}}}{name}'
    reports=[]
    for path in sorted(root.rglob('manifest.json')):
        folder=path.parent;manifest=json.loads(path.read_text())
        assert manifest['synthetic_only'] is True
        for name,meta in manifest['files'].items():
            data=(folder/name).read_bytes()
            assert len(data)==meta['bytes'] and hashlib.sha256(data).hexdigest()==meta['sha256']
        snapshot=json.loads((folder/'snapshot_json.json').read_text())
        xml=(folder/'xml_content.xml').read_text()
        assert validate_official_v2(xml)==[]
        tree=ET.fromstring(xml);declaration=tree.find('.//'+tag('Declaration'))
        assert declaration.get('type')==snapshot['type'] and int(declaration.findtext(tag('Year')))==snapshot['year']
        data=declaration.find(tag('FormData')); seen=set();numeric={}
        for node in data:
            if node.tag==tag('Table'):continue
            key=node.attrib['id'];assert key not in seen;seen.add(key)
            if node.tag==tag('NumericField'):
                numeric[key]=Decimal(node.text.replace(',','.'))
                assert numeric[key]==Decimal(snapshot['fields'][key])
            elif node.tag==tag('TextField'):
                assert node.text==snapshot['text_fields'][key]
            elif 'choices' in snapshot:
                assert int(node.text)==snapshot['choices'][key]
        assert all(key in numeric for key,value in snapshot['fields'].items() if Decimal(value))
        tables=data.findall(tag('Table'));rows=snapshot.get('expense_rows',[])
        assert len(tables)==bool(rows)
        if rows:
            lines=tables[0].findall(tag('Line'));assert len(lines)==len(rows)<=42
            for number,(line,row) in enumerate(zip(lines,rows),1):
                assert int(line.attrib['num'])==number
                assert line.findtext(tag('TextField'))==row['411']
                for node in line.findall(tag('NumericField')):
                    assert Decimal(node.text.replace(',','.'))==Decimal(row[node.attrib['id']])
        text=subprocess.check_output(['pdftotext','-layout',str(folder/'review.pdf'),'-'],text=True)
        for name in ('xml_content.xml','snapshot_json.json'):
            assert manifest['files'][name]['sha256'] in text
        forms=snapshot.get('forms') or {snapshot['type']:snapshot['fields']};count=0
        for form,values in forms.items():
            for key,value in values.items():
                assert re.search(re.escape(str(form))+r'\s+'+re.escape(str(key))+r'\s+'+re.escape(str(value))+r'(?=\s|$)',text),(folder,form,key,value)
                count+=1
        reports.append({'package':str(folder.relative_to(root)),'xml_numeric_fields':len(numeric),'pdf_snapshot_rows':count,'expense_rows':len(rows),'official_public_v2_xsd':'passed','hashes_verified':True,'mismatches':0,'authority_accepted':False})
    assert reports
    return reports


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--packages',required=True,type=Path)
    args=parser.parse_args();print(json.dumps(verify(args.packages),indent=2))
