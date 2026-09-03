from decimal import Decimal

from odoo import tools
from odoo.tests.common import TransactionCase

from odoo.addons.l10n_lu_ecdf.services.tva_form import (
    build_tva_xml,
    normalize_tva_fields,
    validate_tva_xml,
)


class TestTvaForm(TransactionCase):
    def _build(self):
        return build_tva_xml(
            file_reference="ABCDEFX20260602T11120801",
            interface="ABCDEF",
            agent={"MatrNbr": "20210000000", "RCSNbr": "B123456", "VATNbr": "12345678"},
            declarer={"MatrNbr": "20210000000", "RCSNbr": "B123456", "VATNbr": "12345678"},
            year=2026,
            period=1,
            fields={"751": "287.56", "752": "48.90", "458": "216.36", "461": "48.90"},
        )

    def test_q1_2026_regression_values(self):
        _xml, fields = self._build()
        self.assertEqual(fields["752"], Decimal("48.89"))
        self.assertEqual(fields["409"], Decimal("287.56"))
        self.assertEqual(fields["410"], Decimal("48.89"))
        self.assertEqual(fields["093"], Decimal("265.25"))
        self.assertEqual(fields["105"], Decimal("-216.36"))

    def test_q1_2026_golden_xml(self):
        xml_content, _fields = self._build()
        with tools.file_open("l10n_lu_ecdf/tests/fixtures/tva_dect_model_1_q1_2026.xml") as fixture:
            self.assertEqual(xml_content.strip(), fixture.read().strip())

    def test_generation_is_deterministic(self):
        first, _fields = self._build()
        second, _fields = self._build()
        self.assertEqual(first, second)

    def test_local_semantic_validation(self):
        xml_content, _fields = self._build()
        self.assertEqual(
            validate_tva_xml(xml_content, "ABCDEFX20260602T11120801"),
            [],
        )

    def test_validator_rejects_wrong_rounded_total(self):
        xml_content, _fields = self._build()
        invalid = xml_content.replace(
            '<NumericField id="410">48,89</NumericField>',
            '<NumericField id="410">48,90</NumericField>',
        )
        errors = validate_tva_xml(invalid, "ABCDEFX20260602T11120801")
        self.assertTrue(any("field 410" in error for error in errors))

    def test_validator_rejects_unsupported_language(self):
        xml_content, _fields = self._build()
        invalid = xml_content.replace('language="FR"', 'language="IT"')
        errors = validate_tva_xml(invalid, "ABCDEFX20260602T11120801")
        self.assertIn("unsupported eCDF language", errors)

    def test_normalizer_uses_rounded_components(self):
        fields = normalize_tva_fields({"751": "20.65", "741": "3.01"})
        self.assertEqual(fields["752"], Decimal("3.51"))
        self.assertEqual(fields["742"], Decimal("0.51"))
        self.assertEqual(fields["410"], Decimal("4.02"))
