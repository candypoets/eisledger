import base64
import hashlib
import shutil
import subprocess
import tempfile
from pathlib import Path
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestImmutableXmlPdfDigest(TransactionCase):
    def test_cached_xml_digest_is_printed_in_cached_pdf(self):
        if not shutil.which('pdftotext'):
            self.skipTest('PDF text extraction requires pdftotext')
        xml = '<?xml version="1.0" encoding="utf-8"?>\n<root>Comptes clôturés</root>'
        model = self.env['ecdf.filing.version']
        version = model.browse(model.prepare_version('Synthetic exact-byte review',
            'res.company', self.env.company.id, {'forms':{}}, xml, {'state':'generated'}))
        expected = hashlib.sha256(xml.encode('utf-8')).hexdigest()
        self.assertEqual(version.xml_sha256, expected)
        version.with_context(force_report_rendering=True).action_generate_pdf()
        pdf = base64.b64decode(version.pdf_file)
        self.assertTrue(pdf.startswith(b'%PDF-'),
                        'Expected actual PDF bytes, not Odoo test-mode HTML')
        self.assertEqual(hashlib.sha256(pdf).hexdigest(), version.pdf_sha256)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'review.pdf'
            path.write_bytes(pdf)
            extraction = subprocess.run(['pdftotext', str(path), '-'],
                                        capture_output=True, text=True, timeout=30)
            self.assertEqual(extraction.returncode, 0,
                             'pdftotext failed: ' + extraction.stderr)
            text = extraction.stdout
        self.assertIn(expected, ''.join(text.split()))
        self.assertEqual(version.xml_content.encode('utf-8'), xml.encode('utf-8'))
        version.with_context(force_report_rendering=True).action_generate_pdf()
        self.assertEqual(base64.b64decode(version.pdf_file), pdf)
