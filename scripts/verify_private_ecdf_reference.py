"""Read private reference bytes; output hashes/comparison counts, never company values."""
import argparse
import hashlib
import json
import re
import subprocess
from decimal import Decimal
from pathlib import Path
from lxml import etree
from ecdf_service_loader import load_services


def pdf_fields(path,profile):
    text=subprocess.check_output(['pdftotext','-layout',str(path),'-']).decode()
    out={}
    for line in text.splitlines():
        matches=[m for m in re.finditer(r'(?<![\d.,])\d{3,4}(?![\d.,])',line) if m.group() in profile['fields'] and m.start()>55]
        for i,m in enumerate(matches):
            tail=line[m.end():matches[i+1].start() if i+1<len(matches) else len(line)].strip()
            if re.fullmatch(r'-?(?:\d{1,3}(?:[ .]\d{3})*|\d+),\d{2}',tail):
                out[m.group()]=Decimal(tail.replace(' ','').replace('.','').replace(',','.'))
            elif tail=='':out[m.group()]=Decimal(0)
    return out


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--accepted-xml',type=Path,required=True);parser.add_argument('--sha256',required=True);parser.add_argument('--annual-reference-root',type=Path);parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    q,annual=load_services()
    from odoo.addons.l10n_lu_ecdf_base.services.profiles import load_profile
    raw=args.accepted_xml.read_bytes();digest=hashlib.sha256(raw).hexdigest()
    if digest!=args.sha256:raise ValueError('Reference checksum mismatch')
    root=etree.fromstring(raw);declaration=root.find('.//{*}Declaration')
    party=lambda element:{etree.QName(c).localname:c.text for c in element if etree.QName(c).localname in {'MatrNbr','RCSNbr','VATNbr'}}
    values={e.get('id'):e.text.replace(',','.') for e in declaration.findall('.//{*}NumericField')}
    xml,_=q.build_tva_xml(file_reference=root.findtext('{*}FileReference'),interface=root.findtext('{*}Interface'),agent=party(root.find('{*}Agent')),declarer=party(root.find('.//{*}Declarer')),year=int(declaration.findtext('{*}Year')),period=int(declaration.findtext('{*}Period')),language=declaration.get('language'),fields=values,field_selection=values)
    generated=etree.fromstring(xml.encode())
    generated_values={e.get('id'):Decimal(e.text.replace(',','.')) for e in generated.findall('.//{*}NumericField')}
    differences=[k for k,v in values.items() if generated_values.get(k)!=Decimal(v)]
    choices=lambda r:{e.get('id'):e.text for e in r.findall('.//{*}Choice')}
    report={'accepted_reference_sha256':digest,'acceptance_evidence':'user-confirmed; authority receipt not independently checked','numeric_fields_compared':len(values),'mismatch_field_ids':differences,'extra_field_ids':sorted(set(generated_values)-set(values)),'choices_match':choices(root)==choices(generated),'transport_fields_changed':[],'new_output_authority_accepted':False,'annual_comparisons':[]}
    pcns={}
    if args.annual_reference_root:
        for year in (2024,2025):
            directory=args.annual_reference_root/str(year)/'annual/filing/ecdf'
            files=list(directory.glob('*DEPOSITED*.pdf'))
            pcn_path=next(p for p in files if '_PCN_' in p.name)
            pcn=pdf_fields(pcn_path,load_profile('CA_PLANCOMPTA',year));pcns[year]=pcn
            for form,marker in [('CA_BILANABR','Bilan'),('CA_COMPPABR','Pertes')]:
                path=next(p for p in files if marker in p.name)
                expected=pdf_fields(path,load_profile(form,year))
                actual=annual.statement_values(year,pcn,form)
                previous=pcns.get(year-1)
                if previous:
                    actual.update({str(int(k)+1):v for k,v in annual.statement_values(year,previous,form).items()})
                compare={k:v for k,v in expected.items() if int(k)%2 or previous}
                report['annual_comparisons'].append({'year':year,'form':form,'source_pdf_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'pcn_pdf_sha256':hashlib.sha256(pcn_path.read_bytes()).hexdigest(),'fields_compared':len(compare),'mismatch_field_ids':sorted(k for k,v in compare.items() if actual.get(k)!=v),'comparatives_checked':bool(previous),'receipt_status':'reference filename says DEPOSITED; receipt authentication outside this check'})
    args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_text(json.dumps(report,indent=2)+'\n')
    print('Reference verification report:',args.output)
    if differences or any(r['mismatch_field_ids'] for r in report['annual_comparisons']):raise SystemExit(1)

if __name__=='__main__':main()
