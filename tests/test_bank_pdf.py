"""Real, synthetic PDFs; no client workspaces, network, models, or Odoo."""
import hashlib

import pytest

from eisledger.bank_pdf import extract


def pdf_file(tmp_path, pages):
    # Minimal searchable PDF in a monospaced font, with explicit geometry.
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"", b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier /Encoding /WinAnsiEncoding >>"]
    kids = []
    for lines in pages:
        page_id = len(objects) + 1
        kids.append(f"{page_id} 0 R")
        objects.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 600 840] /Resources << /Font << /F1 3 0 R >> >> /Contents {page_id+1} 0 R >>".encode())
        def escape(text):
            return text.replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')
        stream = "\n".join(f"BT /F1 10 Tf {x} {840-y} Td ({escape(text)}) Tj ET" for x, y, text in lines).encode('latin1')
        objects.append(b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream")
    objects[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>".encode()
    data = b"%PDF-1.4\n"; offsets = [0]
    for i, obj in enumerate(objects, 1):
        offsets.append(len(data));data += f"{i} 0 obj\n".encode()+obj+b"\nendobj\n"
    xref = len(data)
    data += f"xref\n0 {len(objects)+1}\n0000000000 65535 f \n".encode()
    data += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets[1:])
    data += f"trailer\n<< /Size {len(objects)+1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    path = tmp_path/'statement.pdf';path.write_bytes(data)
    return path, hashlib.sha256(data).hexdigest()


def right(x, y, text):
    return (x-6*len(text), y, text)


def block_header():
    return [(40, 40, 'Unrelated Example Bank'), (40, 60, 'EUR statement'),
            (40, 110, 'Description'), (410, 110, 'Incoming'), (475, 110, 'Outgoing')]


def test_wrapped_description_refund_and_repeated_id(tmp_path):
    lines = block_header()+[(40,150,'Card purchase of 90.00 USD'),right(520,150,'-82.00'),right(580,150,'100.00'),
      (40,164,'a wrapped merchant name'),(40,180,'18 October 2023 Transaction: CARD-123 Reference: BILL-9'),
      (40,210,'Refund'),right(455,210,'82.00'),right(580,210,'182.00'),
      (40,230,'19 October 2023 Transaction: CARD-123')]
    result=extract(*pdf_file(tmp_path,[lines]))
    assert len(result['rows'])==2
    assert [r['amount'] for r in result['rows']]==['-82.00','82.00']
    assert result['rows'][0]['description']=='Card purchase of 90.00 USD a wrapped merchant name'
    assert result['rows'][0]['reference']=='BILL-9'


@pytest.mark.parametrize('headers,date,amount',[
    (('Date','Description','Amount','Balance'),'2023-10-18','-82.00'),
    (('Date','Libellé','Montant','Solde'),'18/10/2023','-82,00'),
    (('Datum','Buchungstext','Betrag','Saldo'),'18.10.2023','-1.082,00'),
])
def test_conventional_tables_repeated_headers(tmp_path,headers,date,amount):
    header=[(40,40,'Currency: EUR'),(40,100,headers[0]),(160,100,headers[1]),right(490,100,headers[2]),right(580,100,headers[3])]
    page=header+[(40,130,date),(160,130,'Supplier INV-900'),right(490,130,amount),right(580,130,'100.00')]
    result=extract(*pdf_file(tmp_path,[page,page]))
    assert len(result['rows'])==2
    assert result['rows'][0]['amount']==amount
    assert result['rows'][1]['page']==2


def test_debit_credit_columns(tmp_path):
    header=[(40,40,'Currency: EUR'),(40,100,'Date'),(160,100,'Reference'),right(440,100,'Debit'),right(510,100,'Credit'),right(580,100,'Balance')]
    lines=header+[(40,130,'2023-10-18'),(160,130,'Invoice 7'),right(440,130,'82.00'),right(580,130,'100.00'),
                 (40,150,'2023-10-19'),(160,150,'Refund 7'),right(510,150,'82.00'),right(580,150,'182.00')]
    result=extract(*pdf_file(tmp_path,[lines]))
    assert [r['amount'] for r in result['rows']]==['-82.00','82.00']
    assert result['rows'][0]['amount_literal']=='82.00'


def test_incomplete_transaction_is_rejected(tmp_path):
    lines=block_header()+[(40,150,'Purchase'),right(520,150,'-82.00'),right(580,150,'100.00')]
    with pytest.raises(ValueError,match='incomplete_transactions'):
        extract(*pdf_file(tmp_path,[lines]))


def test_source_hash_mismatch(tmp_path):
    path,_=pdf_file(tmp_path,[block_header()])
    with pytest.raises(ValueError,match='source_hash_mismatch'):
        extract(path,'0'*64)


def test_unknown_layout_is_not_guessed(tmp_path):
    with pytest.raises(ValueError,match='layout_unsupported'):
        extract(*pdf_file(tmp_path,[[(40,40,'Random report'),(40,60,'82.00 100.00')]]))
