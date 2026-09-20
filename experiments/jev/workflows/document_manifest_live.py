"""Explicit live probe: real Poppler/Tesseract, real Jev, synthetic documents.

Run with system Python (Pillow) and PYTHONPATH=src. No Odoo or email calls.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

from PIL import Image, ImageDraw, ImageFont
from eisledger.document_extract import prepare_document_inputs


def text_pdf(lines):
    commands = ['BT /F1 15 Tf 45 790 Td']
    for line in lines:
        escaped = line.replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')
        commands.append(f'({escaped}) Tj 0 -25 Td')
    stream = ('\n'.join(commands) + '\nET\n').encode('ascii')
    objects = [b'<< /Type /Catalog /Pages 2 0 R >>',
               b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
               b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>',
               b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
               b'<< /Length ' + str(len(stream)).encode() + b' >>\nstream\n' + stream + b'endstream']
    content = b'%PDF-1.4\n'
    offsets = []
    for number, obj in enumerate(objects, 1):
        offsets.append(len(content))
        content += f'{number} 0 obj\n'.encode() + obj + b'\nendobj\n'
    start = len(content)
    content += b'xref\n0 6\n0000000000 65535 f \n'
    content += b''.join(f'{offset:010d} 00000 n \n'.encode() for offset in offsets)
    content += f'trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n'.encode()
    return content


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[3]
    output = args.out.resolve()
    output.mkdir(mode=0o700)  # Never reuse or overwrite retained evidence.
    local_ocr = root / 'experiments/jev/local-ocr/root'
    os.environ['PATH'] = str(local_ocr / 'usr/bin') + os.pathsep + os.environ['PATH']
    os.environ['LD_LIBRARY_PATH'] = str(local_ocr / 'usr/lib/x86_64-linux-gnu')
    os.environ['TESSDATA_PREFIX'] = str(local_ocr / 'usr/share/tesseract-ocr/5/tessdata')
    os.environ['OMP_THREAD_LIMIT'] = '1'
    versions = {}
    for name, arguments in [('tesseract', ['--version']), ('pdfinfo', ['-v']), ('pdftotext', ['-v']), ('pdftoppm', ['-v'])]:
        result = subprocess.run([name, *arguments], capture_output=True, text=True, check=True)
        versions[name] = (result.stdout + result.stderr).splitlines()[0]
    versions['languages'] = subprocess.run(['tesseract', '--list-langs'], capture_output=True, text=True, check=True).stdout
    (output / 'tools.json').write_text(json.dumps(versions, indent=2))

    tenant_id = 'synthetic-real-extraction'
    workspace = output / 'tenants' / tenant_id / 'workspace'
    inbox = workspace / 'inbox/message'
    inbox.mkdir(parents=True)
    lines = ['BANK STATEMENT', 'Account holder: Example SARL',
             'Company registration: B123456', 'Bank: Synthetic Example Bank',
             'Account: LU001234567890', 'Period: 01 September 2026 to 30 September 2026',
             'Date              Reference              Credit EUR',
             '03/09/2026        Customer INV-001       100.00',
             'End of statement - Page 1 of 1']
    (inbox / 'embedded.pdf').write_bytes(text_pdf(lines))
    image = Image.new('RGB', (1800, 1600), 'white')
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', 42)
    for index, line in enumerate(lines):
        draw.text((80, 100 + index * 110), line, font=font, fill='black')
    image.save(inbox / 'scan.png')
    image.save(inbox / 'scan.jpg', quality=95)
    image.save(inbox / 'scanned.pdf', 'PDF', resolution=150)
    attachments = []
    for path in sorted(inbox.iterdir()):
        content = path.read_bytes()
        attachments.append({'filename': path.name, 'stored_path': str(path.relative_to(workspace)),
                            'size': len(content), 'sha256': hashlib.sha256(content).hexdigest(),
                            'content_type': {'.pdf': 'application/pdf', '.png': 'image/png', '.jpg': 'image/jpeg'}[path.suffix]})
    job_dir = output / 'jobs/job-live-extraction'
    job_dir.mkdir(parents=True)
    job = {'id': 'job-live-extraction', 'tenant': {'id': tenant_id},
           'message': {'external_message_id': '<live-extraction@synthetic.invalid>', 'attachments': attachments}}
    job_path = job_dir / 'job.json'
    job_path.write_text(json.dumps(job, indent=2))
    # No injected runner: uses the actual installed executables.
    prepared = prepare_document_inputs(job, workspace, job_dir)
    manifest = json.loads(prepared.manifest_path.read_text())
    for row in manifest['attachments']:
        print(json.dumps({'source': row['filename'], 'status': row['status'],
                          'ocr_pages': len(row['ocr_text_paths']), 'warnings': row['warnings']}), flush=True)
    config = {'jobPath': str(job_path), 'workspace': str(workspace),
              'identity': {'tenantId': tenant_id, 'ledgerId': 'synthetic-no-odoo', 'companyId': 1},
              'company': {'name': 'Example SARL', 'registration': 'B123456'},
              'maxCalls': 4, 'maxReserved': .02}
    config_path = output / 'runner.json'
    config_path.write_text(json.dumps(config, indent=2))
    result = subprocess.run(['node', '--experimental-sqlite',
                             str(root / 'experiments/jev/workflows/document_manifest_run.mjs'), str(config_path)],
                            cwd=root, capture_output=True, text=True, timeout=180)
    (output / 'runner.stdout').write_text(result.stdout)
    (output / 'runner.stderr').write_text(result.stderr)
    print(result.stdout, flush=True)
    if result.returncode:
        raise RuntimeError(f'Manifest runner failed; inspect {output / "runner.stderr"}')
    if not all(row['status'] == 'processed' and row['ocr_text_paths'] for row in manifest['attachments']):
        raise RuntimeError('Real extraction was incomplete; inspect retained manifest')
    print(f'Retained real extraction and Jev evidence: {output}', flush=True)


if __name__ == '__main__':
    main()
