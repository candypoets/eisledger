"""Verify synthetic archived monthly packages offline; requires pdftotext."""
import argparse
import hashlib
import json
import re
import subprocess
from decimal import Decimal
from pathlib import Path
import xml.etree.ElementTree as ET


def verify(root):
    results=[]
    for year in range(2023,2027):
        folder=root/str(year)
        manifest=json.loads((folder/'manifest.json').read_text())
        assert manifest['synthetic_only'] is True
        for name,expected in manifest['files'].items():
            payload=(folder/name).read_bytes()
            assert len(payload)==expected['bytes']
            assert hashlib.sha256(payload).hexdigest()==expected['sha256']
        snapshot=json.loads((folder/'snapshot_json.json').read_text())
        assert snapshot['type']=='TVA_DECM' and snapshot['year']==year and snapshot['period']==2
        xml=ET.fromstring((folder/'xml_content.xml').read_bytes())
        declaration=next(e for e in xml.iter() if e.tag.endswith('}Declaration'))
        assert declaration.attrib['type']=='TVA_DECM' and declaration.attrib['model']=='1'
        xml_values={e.attrib['id']:Decimal(e.text.replace(',','.')) for e in xml.iter() if e.tag.endswith('}NumericField')}
        fields={k:Decimal(v) for k,v in snapshot['fields'].items()}
        assert all(fields[k]==v for k,v in xml_values.items())
        assert all(k in xml_values for k,v in fields.items() if v)
        pdf_text=subprocess.check_output(['pdftotext','-layout',str(folder/'review.pdf'),'-'],text=True)
        rows=re.findall(r'^TVA_DECM\s+(\d+)\s+(-?\d+\.\d+)\s*$',pdf_text,re.M)
        assert len(rows)==len(dict(rows))
        assert {k:Decimal(v) for k,v in rows}==fields
        assert f'TVA {year} M2' in pdf_text
        for name in ('xml_content.xml','snapshot_json.json'):
            assert manifest['files'][name]['sha256'] in pdf_text
        results.append({'year':year,'xml_numeric_fields':len(xml_values),'pdf_snapshot_fields':len(rows),'mismatches':0,'hashes_verified':True,'authority_accepted':False})
    return results


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--packages',type=Path,required=True)
    args=parser.parse_args()
    print(json.dumps(verify(args.packages),indent=2))
