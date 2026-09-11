"""Synthetic, reproducible offline XML/snapshot packages. No client data/network."""
import argparse
import hashlib
import json
from pathlib import Path
from ecdf_service_loader import load_services


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    q,accounts,annual=load_services(include_annual=True);root=args.output;root.mkdir(parents=True,exist_ok=True)
    party={'MatrNbr':'20210000000','RCSNbr':'B123456','VATNbr':'12345678'}
    transport=dict(file_reference='ABCDEFX20260602T11120801',interface='ABCDEF',agent=party,declarer=party)
    xml,values=q.build_tva_xml(**transport,year=2023,period=1,fields={'472':'100','901':'100','902':'16','458':'3'})
    packages={'quarterly-2023':(xml,{'type':'TVA_DECT','year':2023,'fields':{k:str(v) for k,v in values.items()}})}
    xml,values=q.build_monthly_tva_xml(**transport,year=2024,period=2,fields={'472':'100','701':'100','702':'16.99','458':'3'})
    packages['monthly-2024-02']=(xml,{'type':'TVA_DECM','year':2024,'period':2,'fields':{k:str(v) for k,v in values.items()}})
    xml,snapshot=annual.build_annual_tva_xml(**transport,year=2024,
        fields={'004':'100','701':'100','702':'16.99'},regime='annual_only',choices={'999':1})
    snapshot.update(type='TVA_DECA',year=2024,source_evidence=[{
        'reference':'synthetic-authoritative-amounts-v1','sha256':hashlib.sha256(b'synthetic-authoritative-amounts-v1').hexdigest()}])
    packages['annual-tva-2024']=(xml,snapshot)
    snapshot=accounts.annual_snapshot(year=2024,period_start='2024-01-01',period_end='2024-12-31',as_of='2026-09-08',accounts=[{'code':'101','current':'-100','previous':'-50'},{'code':'5131','current':'270','previous':'50'},{'code':'7021','current':'-200','previous':'0'},{'code':'601','current':'30','previous':'0'}],average_staff='0',small_entity_confirmed=True,source_evidence=[{'reference':'synthetic-example-v1','sha256':hashlib.sha256(b'synthetic-example-v1').hexdigest()}])
    packages['annual-accounts-2024']=(accounts.build_annual_accounts_xml(snapshot=snapshot,**transport),snapshot)
    manifest=[]
    for name,(xml,snapshot) in packages.items():
        (root/f'{name}.xml').write_text(xml)
        data=json.dumps(snapshot,sort_keys=True,indent=2)+'\n';(root/f'{name}.snapshot.json').write_text(data)
        manifest.append({'name':name,'xml_sha256':hashlib.sha256(xml.encode()).hexdigest(),'snapshot_file_sha256':hashlib.sha256(data.encode()).hexdigest(),'synthetic':True,'state':'generated','implemented_public_controls':'passed','current_developer_xsd':'unavailable','authority_accepted':False,'pdf':'render this same snapshot through ecdf.filing.version in isolated Odoo'})
    (root/'validation.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print('Generated',len(packages),'synthetic packages in',root)

if __name__=='__main__':main()
