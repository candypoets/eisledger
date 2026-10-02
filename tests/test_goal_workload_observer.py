import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'acceptance'))
from goal_workload_observer import freeze_stage_evidence


def test_freeze_verifies_original_bytes_and_retains_loss(tmp_path):
    folder=tmp_path/'route';job=folder/'job-01';job.mkdir(parents=True)
    current=folder/'workspace/internal';current.mkdir(parents=True)
    good=b'original audit';changed=b'overwritten audit'
    (current/'good.json').write_bytes(good)
    (current/'old.json').write_bytes(changed)
    hashes={'internal/good.json':hashlib.sha256(good).hexdigest(),
            'internal/old.json':hashlib.sha256(b'old version').hexdigest()}
    (job/'evidence-hashes.json').write_text(json.dumps(hashes))
    freeze_stage_evidence(folder,{'job_directory':'job-01'})
    index=json.loads((job/'frozen-evidence/index.json').read_text())
    assert (job/'frozen-evidence/internal/good.json').read_bytes()==good
    assert index['missing_or_changed']==[{'path':'internal/old.json','sha256':hashes['internal/old.json'],
                                         'reason':'changed_since_stage_completion'}]
    (current/'good.json').write_bytes(b'later changed')
    freeze_stage_evidence(folder,{'job_directory':'job-01'})
    assert (job/'frozen-evidence/internal/good.json').read_bytes()==good
