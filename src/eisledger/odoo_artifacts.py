"""Copy existing Odoo payroll artifacts; never render or calculate them locally."""
import base64
import binascii
import hashlib
import os
from pathlib import Path
import re


def export_payslip(client, payslip_id, destination):
    if type(payslip_id) is not int or payslip_id <= 0:
        raise ValueError('A positive payslip ID is required')
    rows = client.execute_kw('hr.payslip', 'read', [[payslip_id],
        ['lu_payslip_pdf_attachment_id', 'lu_payslip_pdf_sha256']], {})
    if len(rows) != 1 or rows[0].get('id') != payslip_id:
        raise ValueError('The requested payslip was not returned')
    relation = rows[0].get('lu_payslip_pdf_attachment_id')
    expected = rows[0].get('lu_payslip_pdf_sha256')
    if (not isinstance(relation, list) or not relation or type(relation[0]) is not int or
            relation[0] <= 0 or not isinstance(expected, str) or
            not re.fullmatch(r'[a-f0-9]{64}', expected)):
        raise ValueError('Stored payslip PDF or SHA-256 missing; prepare it through Odoo first')
    attachment_id = relation[0]
    rows = client.execute_kw('ir.attachment', 'read', [[attachment_id],
        ['res_model', 'res_id', 'mimetype', 'datas']], {'context': {'bin_size': False}})
    if (len(rows) != 1 or rows[0].get('id') != attachment_id or
            rows[0].get('res_model') != 'hr.payslip' or rows[0].get('res_id') != payslip_id):
        raise ValueError('Attachment ownership does not match the requested payslip; no file written')
    record = rows[0]
    if record.get('mimetype') != 'application/pdf' or not isinstance(record.get('datas'), str):
        raise ValueError('Stored payslip attachment is not a PDF; no file written')
    try:
        payload = base64.b64decode(record['datas'], validate=True)
    except (ValueError, binascii.Error):
        raise ValueError('Stored payslip PDF is not valid base64; no file written') from None
    digest = hashlib.sha256(payload).hexdigest()
    if not payload.startswith(b'%PDF-') or digest != expected:
        raise ValueError('Stored payslip PDF signature or SHA-256 mismatch; no file written')
    destination = Path(destination)
    fd = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'wb') as output:
        output.write(payload)
        output.flush()
        os.fsync(output.fileno())
    return {'path': str(destination), 'bytes': len(payload), 'sha256': digest,
            'odoo_model': 'hr.payslip', 'odoo_id': payslip_id, 'attachment_id': attachment_id}
