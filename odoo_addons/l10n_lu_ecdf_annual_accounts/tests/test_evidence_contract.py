"""Native regression: malformed evidence must fail before accounting/allocator work."""
import json
from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase


class TestAnnualEvidenceContract(TransactionCase):
    def test_shape_error_precedes_ledger_work_and_does_not_create_version(self):
        record = self.env['lu.annual.accounts'].create({
            'period_start': '2025-01-01', 'period_end': '2025-12-31',
            'xml_source_evidence_json': json.dumps({'sources': [
                {'path': 'DO_NOT_ECHO', 'sha256': 'a' * 64}]}),
        })
        with patch.object(type(record), '_profile_inputs') as profile:
            with self.assertRaisesRegex(UserError, 'JSON array') as error:
                record.action_prepare_xml_package()
            profile.assert_not_called()
        self.assertNotIn('DO_NOT_ECHO', str(error.exception))
        self.assertFalse(record.filing_version_id)
