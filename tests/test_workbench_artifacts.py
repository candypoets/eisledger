import hashlib
import json
import pytest
from eisledger.workbench_artifacts import (compare_fields, xml_fields, pdf_fields,
    page_layout, private_path, result_scaffold, result_check, save_private, xml_comparison)
from eisledger.accounting_workbench import validate_operations


def test_preflight_rejects_failed_envelope_before_native_dispatch():
    operation = {'key': 'source:classified', 'sources': [{'reference': 'inbox/source.pdf', 'sha256': 'a'*64}],
        'steps': [{'id': 'new', 'model': 'account.move', 'method': 'create', 'args': [{}]}],
        'verify': [{'model': 'account.move', 'ids': [{'$ref': 'new'}], 'fields': ['ref'], 'expected': {'ref': 'source'}}]}
    with pytest.raises(ValueError, match='kwargs'):
        validate_operations([operation])
    operation['steps'][0]['kwargs'] = {}
    assert validate_operations([operation]) == [operation]


def test_export_comparison_checks_zero_fields_and_does_not_round():
    expected = {'TVA_DECT': {'01': '0.00', '02': '12.50'}}
    assert not compare_fields({'TVA_DECT': {'01': '0', '02': '12,50'}}, expected)
    assert compare_fields({'TVA_DECT': {'02': '12.50'}}, expected)[0]['field'] == '01'
    assert compare_fields({'TVA_DECT': {'01': '0', '02': '12.501'}}, expected)
    assert compare_fields({'OTHER': {'01': '0', '02': '12.50'}}, expected)


def test_xml_duplicate_and_dtd_are_explicit_errors():
    xml = b'<Root><Declaration type="FORM"><FormData><NumericField id="1">0.00</NumericField></FormData></Declaration></Root>'
    assert xml_fields(xml) == {'FORM': {'1': '0.00'}}
    with pytest.raises(ValueError, match='Duplicate'):
        xml_fields(xml.replace(b'</FormData>', b'<Choice id="1">0</Choice></FormData>'))
    with pytest.raises(ValueError, match='DTD'):
        xml_fields(b'<!DOCTYPE Root []>' + xml)


def test_xml_native_optional_zero_omission_does_not_hide_missing_nonzero():
    xml = b'<Root><Declaration type="FORM"><FormData><NumericField id="1">12,00</NumericField><Choice id="PRESENTATION">1</Choice></FormData></Declaration></Root>'
    snapshot = {'forms': {'FORM': {'1':'12.00','2':'0.00'}}}
    errors, omitted = xml_comparison(xml, snapshot)
    assert not errors and omitted == 1
    snapshot['forms']['FORM']['2'] = '0.01'
    assert xml_comparison(xml, snapshot)[0][0]['field'] == '2'


def test_native_statement_current_previous_field_ids_without_calculations():
    snapshot = {'forms': {'CA_BILANABR': {'101':'12.00','102':'0.00'}}}
    found = pdf_fields('101   A. Subscribed capital   12.00   0.00\n', 'balance', snapshot)
    assert found == {'CA_BILANABR': {'101':'12.00','102':'0.00'}}
    assert not compare_fields(found, snapshot['forms'])
    assert pdf_fields('FORM 001 0.00\nFORM 002 12.00\n', 'pdf', {}) == {'FORM': {'001':'0.00','002':'12.00'}}


def test_every_page_layout_is_accounted_for_and_clipping_flagged():
    bbox=b'<html><page width="100" height="100"><word xMin="1" xMax="99" yMin="1" yMax="20">safe</word></page><page width="100" height="100"><word xMin="1" xMax="101" yMin="1" yMax="20">clipped</word></page><page width="100" height="100"/></html>'
    pages, flagged = page_layout(bbox)
    assert len(pages) == 3
    assert flagged == [2,3]


def test_private_outputs_reject_escape_symlinks_and_overwrites(tmp_path):
    with pytest.raises(ValueError):
        private_path(tmp_path, '../external')
    (tmp_path/'internal').symlink_to(tmp_path, target_is_directory=True)
    with pytest.raises(ValueError, match='symlinks'):
        private_path(tmp_path, 'internal/result.json')
    (tmp_path/'internal').unlink()
    save_private(tmp_path, 'internal/result.json', {'one': 1})
    with pytest.raises(FileExistsError):
        save_private(tmp_path, 'internal/result.json', {'one': 2})


def test_scaffold_retains_exact_artifact_metadata_without_readiness_claim(tmp_path):
    path=tmp_path/'reports'/'review.pdf';path.parent.mkdir();path.write_bytes(b'%PDF-native-fixture')
    sha=hashlib.sha256(path.read_bytes()).hexdigest()
    report={'kind':'year_end','model':'lu.annual.accounts','record_id':27,'version_id':91,
        'scope':{'period_start':'2023-08-01','period_end':'2024-07-31'},'blockers':[],
        'artifacts':{'snapshot_sha256':'a'*64},'delivered_artifacts':[{'path':str(path),'sha256':sha}]}
    receipt=result_scaffold({'reports':[report]},tmp_path,'internal/result.json')
    value=json.loads((tmp_path/'internal/result.json').read_text())
    case=value['filing_preparations'][0]
    assert case['state']=='preparing' and all(c['status']=='unknown' for c in case['checks'])
    assert case['artifacts'][0]['path']=='reports/review.pdf'
    assert receipt['artifacts']==1
    assert result_check(tmp_path/'internal/result.json',tmp_path)['valid']
    path.write_bytes(b'changed')
    assert not result_check(tmp_path/'internal/result.json',tmp_path)['valid']
