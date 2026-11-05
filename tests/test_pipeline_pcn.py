import json

import pytest

from eisledger.pipeline import pcn


def _job(tmp_path, accounts=None, year=None):
    lists = tmp_path / 'lists'
    lists.mkdir(parents=True, exist_ok=True)
    if accounts is not None:
        (lists / 'accounts.json').write_text(json.dumps(accounts))
    if year is not None:
        (lists / 'pcn_leaves.json').write_text(json.dumps({'year': year, 'leaves': []}))
    return tmp_path


def _codes(level):
    return [(c.code, c.label) for c in level.children]


def test_classes_are_the_seven_official_classes():
    [level] = pcn.pcn_children(2026, [])
    assert [c.code for c in level.children] == ['1', '2', '3', '4', '5', '6', '7']
    assert level.children[5].label == 'Class 6. CHARGES ACCOUNTS'


def test_descent_path_6_61_612_6122_61223():
    [kind] = pcn.pcn_children(2026, ['6'])
    assert ('61', 'Other external charges') in _codes(kind)
    [group] = pcn.pcn_children(2026, ['61'])
    assert ('612', 'Subcontracting, servicing, repairs and maintenance') in _codes(group)
    [parent] = pcn.pcn_children(2026, ['612'])
    assert _codes(parent) == [('6121', 'General subcontracting (not included in the production of goods and services)'),
                              ('6122', 'Servicing, repairs and maintenance')]
    [leaf_level] = pcn.pcn_children(2026, ['6122'])
    assert _codes(leaf_level) == [('61221', 'Buildings'), ('61223', 'Rolling stock'), ('61228', 'Other')]
    assert all(c.postable and not c.heading for c in leaf_level.children)
    [leaf] = pcn.pcn_children(2026, ['61223'])
    assert leaf.state == 'leaf' and leaf.label == 'Rolling stock'


def test_batch_returns_one_level_per_code_and_flags_unknown():
    levels = pcn.pcn_children(2026, ['6', '7', '99'])
    assert [lv.state for lv in levels] == ['node', 'node', 'unknown']
    assert levels[1].children[0].code == '70'


def test_postable_rules_match_annual_xml():
    tree = pcn.pcn_tree(2026)
    assert not tree['6122']['postable']        # heading
    assert tree['61223']['postable']
    assert not tree['142']['postable']         # unclosed result
    assert pcn.pcn_leaf(tree, '612230') == ('61223', None)
    assert pcn.pcn_leaf(tree, '6122')[1] == 'leaf_allocation_or_unclosed_balance_required'
    assert pcn.pcn_leaf(tree, '999')[1] == 'unmapped_code'
    leaves = pcn.postable_leaves(2026)
    assert '61223' in leaves and '6122' not in leaves
    # 747 childless nodes (the PCN tree page); 51 of them are 106* / 142, never postable.
    assert len(leaves) == 696


def test_account_leaf_override_default_then_own_code():
    tree = pcn.pcn_tree(2026)
    assert pcn.account_leaf({'code': '612230'}, tree) == '61223'
    assert pcn.account_leaf({'code': '612230', 'lu_pcn_code': '61221'}, tree) == '61221'
    assert pcn.account_leaf({'code': '512000', 'lu_default_pcn_code': '5131'}, tree) == '5131'


def test_leaf_level_shows_tenant_accounts(tmp_path, monkeypatch, capsys):
    job = _job(tmp_path, accounts=[{'code': '612230', 'pcn_leaf': '61223'}, {'code': '612210'},
                                   {'code': '615000', 'lu_pcn_code': '61221'}])
    monkeypatch.setenv('EISLEDGER_JOB_DIR', str(job))
    assert pcn.main(['6122']) == 0
    assert capsys.readouterr().out.splitlines() == [
        '61221 Buildings → 612210, 615000',
        '61223 Rolling stock → 612230',
        '61228 Other → none yet',
    ]
    # Headings carry no accounts; a leaf among headings still does.
    assert pcn.main(['612']) == 0
    assert capsys.readouterr().out.splitlines()[1] == '6122 Servicing, repairs and maintenance'
    assert pcn.main(['6']) == 0
    assert '→' not in capsys.readouterr().out


def test_cli_classes_batch_and_exit_codes(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv('EISLEDGER_JOB_DIR', str(_job(tmp_path)))
    assert pcn.main([]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0].startswith('1 Class 1.') and len(out) == 7
    assert pcn.main(['612', '70']) == 0
    blocks = capsys.readouterr().out.strip().split('\n\n')
    assert blocks[0].splitlines()[1] == '6122 Servicing, repairs and maintenance'
    assert blocks[1].splitlines()[0].startswith('702 Sales of goods')
    assert pcn.main(['61223']) == 0
    assert capsys.readouterr().out.strip() == '61223 Rolling stock is a leaf'
    assert pcn.main(['99']) == 1
    assert 'not a PCN code' in capsys.readouterr().out


def test_year_comes_from_the_job(tmp_path):
    assert pcn.job_year(_job(tmp_path, year=2024)) == 2024
    with pytest.raises(ValueError):
        pcn.pcn_tree(2019)
