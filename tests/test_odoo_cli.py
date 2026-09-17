import hashlib
import json
import sys
from types import SimpleNamespace

import pytest
from eisledger import odoo_cli


XML = '<?xml version="1.0" encoding="utf-8"?>\n<root>Comptes clôturés</root>'


def client_for(xml=XML, digest=None):
    def execute(model, method, args, kwargs):
        assert (model, method, args, kwargs) == ('ecdf.filing.version', 'read', [[17], ['xml_content', 'xml_sha256']], {})
        return [{'id':17, 'xml_content':xml, 'xml_sha256': digest or hashlib.sha256(xml.encode()).hexdigest()}]
    return SimpleNamespace(execute_kw=execute)


@pytest.mark.parametrize('xml', [XML, XML + '\n'])
def test_export_xml_preserves_exact_bytes_and_stored_digest(tmp_path, xml):
    target = tmp_path / 'accounts.xml'
    result = odoo_cli.export_xml(client_for(xml), 17, target)
    assert target.read_bytes() == xml.encode('utf-8')
    assert result['sha256'] == hashlib.sha256(target.read_bytes()).hexdigest()
    assert result['bytes'] == len(xml.encode('utf-8'))
    assert target.stat().st_mode & 0o777 == 0o600


def test_export_refuses_bad_hash_and_existing_artifact(tmp_path):
    target = tmp_path / 'accounts.xml'
    with pytest.raises(ValueError, match='SHA-256'):
        odoo_cli.export_xml(client_for(digest='0' * 64), 17, target)
    assert not target.exists()
    target.write_bytes(b'old retained evidence')
    with pytest.raises(FileExistsError):
        odoo_cli.export_xml(client_for(), 17, target)
    assert target.read_bytes() == b'old retained evidence'


def test_export_subcommand_never_streams_xml_through_print(tmp_path, monkeypatch, capsys):
    target = tmp_path / 'accounts.xml'
    monkeypatch.setattr(odoo_cli, '_client', lambda: client_for())
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', 'export-xml', '17', str(target)])
    odoo_cli.main()
    metadata = json.loads(capsys.readouterr().out)
    assert metadata['sha256'] == hashlib.sha256(XML.encode()).hexdigest()
    assert target.read_bytes() == XML.encode()
