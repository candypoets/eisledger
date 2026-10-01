"""Small paginated document renderer; formats Odoo values, never computes them."""
import csv
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
import textwrap

from .catalog import batch, months

DISCLAIMER='TEST / SIMULATION — fictional company, records and identifiers; no external use'


def money(value):
    return f'{value:.2f}' if isinstance(value,(float,int)) else value


def _literal(text):
    return str(text).encode('cp1252',errors='replace').replace(b'\\',b'\\\\').replace(b'(',b'\\(').replace(b')',b'\\)')


def _assemble(objects):
    out=bytearray(b'%PDF-1.4\n%\xe2\xe3\xcf\xd3\n'); offsets=[0]
    for i,obj in enumerate(objects,1):
        offsets.append(len(out));out.extend(f'{i} 0 obj\n'.encode()+obj+b'\nendobj\n')
    start=len(out);out.extend(f'xref\n0 {len(objects)+1}\n0000000000 65535 f \n'.encode())
    for offset in offsets[1:]:out.extend(f'{offset:010d} 00000 n \n'.encode())
    out.extend(f'trailer << /Size {len(objects)+1} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n'.encode())
    return bytes(out)


def pdf(title, lines, subtitle='Business records', theme='blue'):
    rows=[]
    for line in lines:
        rows.extend(textwrap.wrap(str(line),width=95,replace_whitespace=False) or [''])
    pages=[rows[i:i+42] for i in range(0,len(rows),42)] or [[]]
    kids=' '.join(f'{5+i*2} 0 R' for i in range(len(pages)))
    objects=[b'<< /Type /Catalog /Pages 2 0 R >>',f'<< /Type /Pages /Kids [{kids}] /Count {len(pages)} >>'.encode(),
             b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>',
             b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>']
    for i,page in enumerate(pages):
        color=b'0.10 0.22 0.32' if theme=='blue' else b'0.23 0.31 0.23'
        commands=[color+b' rg 0 740 595 102 re f',b'1 1 1 rg BT /F2 15 Tf 35 798 Td ('+_literal(title[:72])+b') Tj ET',
                  b'BT /F1 10 Tf 35 768 Td ('+_literal(subtitle)+b') Tj ET',
                  b'0.12 0.12 0.12 rg BT /F1 10 Tf 35 711 Td 15 TL']
        for row in page:commands.append(b'('+_literal(row)+b') Tj T*')
        commands += [b'ET',b'0.4 0.4 0.4 rg BT /F1 7 Tf 35 42 Td ('+_literal(DISCLAIMER)+b') Tj ET',
                     b'BT /F1 8 Tf 500 24 Td ('+_literal(f'{i+1} / {len(pages)}')+b') Tj ET']
        stream=b'\n'.join(commands)
        objects.append(f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {6+i*2} 0 R >>'.encode())
        objects.append(b'<< /Length '+str(len(stream)).encode()+b' >>\nstream\n'+stream+b'\nendstream')
    return _assemble(objects)


def scan(data):
    with tempfile.TemporaryDirectory() as directory:
        root=Path(directory);(root/'source.pdf').write_bytes(data)
        subprocess.run(['pdftoppm','-f','1','-singlefile','-r','110','-jpeg',str(root/'source.pdf'),str(root/'page')],check=True,capture_output=True)
        jpeg=(root/'page.jpg').read_bytes()
        # pdftoppm's fixed A4 MediaBox at 110dpi; derive raster dimensions from
        # JPEG SOF rather than assuming a renderer's rounding convention.
        pos=2; width=height=None
        while pos<len(jpeg):
            if jpeg[pos]!=255:pos+=1;continue
            marker=jpeg[pos+1];length=int.from_bytes(jpeg[pos+2:pos+4],'big')
            if marker in (192,193,194):
                height=int.from_bytes(jpeg[pos+5:pos+7],'big');width=int.from_bytes(jpeg[pos+7:pos+9],'big');break
            pos+=2+length
        if not width or not height:raise ValueError('Missing JPEG dimensions')
        stream=b'q 595 0 0 842 0 0 cm /Im0 Do Q'
        return _assemble([b'<< /Type /Catalog /Pages 2 0 R >>',b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
            b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /XObject << /Im0 4 0 R >> >> /Contents 5 0 R >>',
            f'<< /Type /XObject /Subtype /Image /Width {width} /Height {height} /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length {len(jpeg)} >>\nstream\n'.encode()+jpeg+b'\nendstream',
            f'<< /Length {len(stream)} >>\nstream\n'.encode()+stream+b'\nendstream'])


def csv_bytes(rows, fields):
    stream=io.StringIO(newline='');writer=csv.DictWriter(stream,fieldnames=fields,extrasaction='ignore')
    writer.writeheader();writer.writerows(rows);return stream.getvalue().encode('utf-8-sig')


def render(spec, authored, destination):
    destination=Path(destination);destination.mkdir(parents=True,exist_ok=False)
    docs=destination/'documents';docs.mkdir()
    stages=json.loads(json.dumps(spec['stages']));assets={}
    for item in spec['documents']:
        lines=list(item['lines'])
        if item['kind']=='settlement':
            key=item['id'].removeprefix('acquirer-')
            lines += ['Gross receipt '+money(authored['invoices'][key]['amount_total'])+' EUR',
                      'Net bank settlement '+money(next(e['amount'] for e in authored['cash'] if e['id']=='SETTLE-'+key))+' EUR']
        data=pdf(item['title'],lines,subtitle=spec['company'])
        assets[item['id']+'.pdf']=scan(data) if item['scan'] else data
    for key,item in authored['invoices'].items():
        source=item['source'];purchase=source['kind'].startswith('purchase')
        heading={'fr':'FACTURE','en':'INVOICE','de':'RECHNUNG'}[source['language']]
        if source['kind'].endswith('credit'):heading='AVOIR / CREDIT NOTE'
        if source.get('pos'):heading='TICKET DE CAISSE / POS RECEIPT'
        lines=[f'Issuer: {source["partner"] if purchase else spec["company"]}',
               f'Customer: {spec["company"] if purchase else source["partner"]}',
               'Issuer and recipient addresses: 14 Rue des Tilleuls, L-1234 Luxembourg (synthetic domestic address).'
               if source['currency']=='EUR' and not key.startswith(('EU-','SAAS-')) else 'Foreign party address is recorded in the accompanying contract.',
               'VAT identifiers: synthetic only; refer to company and counterparty evidence.',
               f'Reference: {key}     Invoice date: {source["date"]}',
               (f'Original supply: see {source["original"]}.     Due date: {source["due"]}' if source['original'] else
                f'Supply date: {source["supply"]}     Due date: {source["due"]}'),
               f'Currency: {source["currency"]}', '',source['description'],'',
               f'Quantity: {source["quantity"]}     Unit price excluding VAT: {source["price"]}',
               f'Net: {money(item["amount_untaxed"])}',
               f'VAT charged: {money(item["amount_tax"])}'+(' (17%)' if source['tax']=='17' else ' (no VAT charged by issuer)'),
               f'TOTAL: {money(item["amount_total"])} {source["currency"]}',
               '',f'Payment reference: {key}. Payment by bank transfer unless receipt/remittance states otherwise.',
               'Account: SIM-'+source['currency']+' (fictional; not a payment instruction).']
        if source['original']:lines.append('Original document reference: '+source['original'])
        data=pdf(heading+' '+key,lines,subtitle=source['partner'] if purchase else spec['company'],theme='green' if purchase else 'blue')
        assets[key+'.pdf']=scan(data) if source['scan'] else data
    accounts=sorted({e['account'] for e in authored['cash']})
    for account in accounts:
        entries=[e for e in authored['cash'] if e['account']==account]
        currency=entries[0]['currency']
        for year,month,last in months():
            start=f'{year}-{month:02}-01';end=f'{year}-{month:02}-{last}'
            if end < entries[0]['date']:
                continue  # No invented statements before this account opened.
            prior=[e for e in entries if e['date']<start]
            selected=[e for e in entries if start<=e['date']<=end]
            opening=prior[-1]['running_balance'] if prior else '0.00'
            closing=selected[-1]['running_balance'] if selected else opening
            key=f'bank-{account}-{year}-{month:02}'
            lines=[f'Account holder: {spec["company"]}',f'Account: SIM-{account} | Currency: {currency}',
                   f'Statement {key} | Period {start} through {end}',f'Opening balance: {money(opening)} {currency}', '',
                   'Booking date | Value date | Reference | Signed amount | Balance']
            lines.extend(f'{e["date"]} | {e["date"]} | {e["reference"]} | {money(e["amount"])} | {money(e["running_balance"])}' for e in selected)
            if not selected:lines.append('No movements during this statement period.')
            lines+=['',f'Closing balance: {money(closing)} {currency}', 'Credits are positive; debits are negative. This is a complete statement for the displayed account and period.']
            assets[key+'.pdf']=pdf('CASHBOOK' if account=='CASH' else 'BANQUE SIMULATION — ACCOUNT STATEMENT',lines,spec['company'])
            # CSV supplements are deliberately restricted to consulting/takeover.
            files=[key+'.pdf']
            if spec['scenario'] in ('consulting','takeover'):
                assets[key+'.csv']=csv_bytes([{'booking_date':e['date'],'value_date':e['date'],'reference':e['reference'],
                    'amount':money(e['amount']),'currency':currency,'balance':money(e['running_balance'])} for e in selected],
                    ['booking_date','value_date','reference','amount','currency','balance'])
                files.append(key+'.csv')
            stages[6 if year==2026 else batch(month)]['files']+=files
    if spec['scenario']=='takeover':
        assets['handover-journal.csv']=csv_bytes(authored['handover_journal'],['date','reference','account','name','debit','credit','amount_currency'])
        stages[2]['files'].append('handover-journal.csv')
    for filename,data in assets.items():(docs/filename).write_bytes(data)
    manifest={'scenario':spec['scenario'],'company':spec['company'],'status':'ready',
        'source_authoring':authored['provenance'],'authoring_resource':authored['resource'],
        'stages':stages,'files':{n:{'sha256':hashlib.sha256(b).hexdigest(),'bytes':len(b)} for n,b in assets.items()}}
    (destination/'manifest.json').write_text(json.dumps(manifest,indent=2,ensure_ascii=False))
    (destination/'private-expectations.json').write_text(json.dumps({'checks':spec['checks'],
        'comparatives': None if spec['scenario']=='takeover' else {
            'period':['2025-01-01','2025-12-31'],
            'source':'opening.pdf',
            'forms':{'CA_BILANABR':{'202':'50000.00','406':'50000.00'},
                     'CA_COMPPABR':{'670':'0.00'}}},
        'payroll_periods':spec.get('payroll_periods',[]),
        'invoices':{key:{k:v for k,v in row.items() if k!='line_ids'} for key,row in authored['invoices'].items()},
        'bank':authored['cash'],'semantic_review':'required; source authoring is not an independent tax oracle'},indent=2,ensure_ascii=False))
    return manifest
