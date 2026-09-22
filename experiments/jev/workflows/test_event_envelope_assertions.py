import copy
import os
import sqlite3
import subprocess
from pathlib import Path
import sys

import pytest
sys.path.insert(0, str(Path(__file__).resolve().parent))
from event_envelope_assertions import verify_immutable_envelopes


def test_durable_envelope_checks_do_not_depend_on_summary_fields(tmp_path):
    repo = Path(__file__).resolve().parents[3]
    path = tmp_path / 'internal/workflows/registry.sqlite'
    path.parent.mkdir(parents=True)
    subprocess.run([os.environ.get('EISLEDGER_NODE', 'node'), '--input-type=module', '-e', '''
import {Registry,defineEventCatalog,upsertEvent} from './packages/workflow-runtime/index.mjs';
const registry=new Registry({path:process.argv[1],tenantId:'test',ledgerId:'test',companyId:1});
registry.createCase({caseId:'test',workflow:'test',version:'1'});
const catalog=defineEventCatalog({'test.evidence':{terminal:true}});
upsertEvent(registry,{id:'old',kind:'test.evidence',caseId:'test',content:{source:'evidence'},dependencies:['later.evidence'],tags:{run_id:'original'}},{catalog,actor:'test'});
registry.close();
''', str(path)], cwd=repo, check=True, capture_output=True, text=True)
    first = verify_immutable_envelopes(tmp_path, {})
    assert first['old']['timestamp']
    assert first['old']['dependencies'] == ['later.evidence']
    assert first['old']['tags'] == {'run_id': 'original'}
    # Reporting projections intentionally omit timestamp. Durable verification
    # still works and ignores changes to operational bookkeeping.
    summary = {key:value for key,value in first['old'].items() if key != 'timestamp'}
    assert 'timestamp' not in summary
    with sqlite3.connect(path) as db:
        db.execute("UPDATE domain_events SET reason='operational note' WHERE id='old'")
    assert verify_immutable_envelopes(tmp_path, first) == first
    for field in ['id', 'timestamp', 'kind', 'content', 'dependencies', 'tags']:
        changed = copy.deepcopy(first)
        changed['old'][field] = 'changed'
        with pytest.raises(AssertionError, match='Persisted event envelope changed'):
            verify_immutable_envelopes(tmp_path, changed)
