"""Keep exact XSD validator pins aligned across developer and Odoo images."""
from pathlib import Path
import tomllib

import xmlschema

ROOT = Path(__file__).resolve().parents[1]


def test_odoo_validator_dependency_pins_match_dev_and_images():
    dev = tomllib.loads((ROOT / 'pyproject.toml').read_text())['project']['optional-dependencies']['dev']
    requirements = (ROOT / 'docker/odoo-python-requirements.txt').read_text()
    for pin in ('xmlschema==4.2.0', 'elementpath==5.1.4'):
        assert pin in dev and pin + ' --hash=sha256:' in requirements
    for name in ('Dockerfile.odoo-bootstrap', 'Dockerfile.odoo-serving'):
        dockerfile = (ROOT / name).read_text()
        assert 'docker/odoo-python-requirements.txt' in dockerfile
        assert '--require-hashes' in dockerfile and '--only-binary=:all:' in dockerfile


def test_xsd_bracketed_unicode_category_complement():
    # Preserve the official regex semantics; never rewrite the original XSD.
    schema = xmlschema.XMLSchema(r'''<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema">
      <xs:element name="value"><xs:simpleType><xs:restriction base="xs:string">
        <xs:pattern value="[\P{Cc}]+"/>
      </xs:restriction></xs:simpleType></xs:element>
    </xs:schema>''')
    assert schema.is_valid('<value>EUR</value>')
    assert schema.is_valid('<value>é €</value>')
    assert not schema.is_valid('<value>&#9;</value>')
    assert not schema.is_valid('<value></value>')
