"""Pinned official rate/field evidence, separate from Odoo runtime regression."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FORMS = ROOT / 'odoo_addons/l10n_lu_ecdf_base/resources/forms'


def test_domestic_rate_fieldlists_match_official_pins():
    sources = {row['file']: row for row in json.loads((FORMS / 'sources.json').read_text())}
    for year in (2023, 2024):
        for form in ('TVA_DECM', 'TVA_DECT'):
            name = f'{form}-{year}.fieldlist'
            content = (FORMS / name).read_bytes()
            assert hashlib.sha256(content).hexdigest() == sources[name]['sha256']
            assert sources[name]['url'].startswith('https://ecdf.b2g.etat.lu/')
            text = content.decode('utf-8-sig')
            assert '17%;701;702' in text and '16%;901;902' in text
            assert "l'intérieur du pays (art.48/1/a);458" in text


def test_official_temporary_rate_circular_pin():
    path = ROOT / 'product/examples/ecdf/ordinary-domestic-rates/references/circulaire-812.pdf'
    assert hashlib.sha256(path.read_bytes()).hexdigest() == 'd951623b3b3d49f9f1c409adb1a1fe95a24e59d8e6b0a445e4816763ddae2b7d'
