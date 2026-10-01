import json
import pytest
from test_codex_workflow import setup_run
from eisledger import codex_workflow as workflow


def test_solo_completes_with_one_session_and_no_ceremonial_passes(tmp_path, monkeypatch):
    job, calls, build, _ = setup_run(tmp_path, monkeypatch)
    final = workflow.run_workflow(job, tmp_path, 'Initial work', build,
                                  validation_feedback=lambda _: [])
    assert len(calls) == 1
    assert json.loads(final.read_text()) == {'phase': 0}
    report = json.loads((job / 'codex-workflow.json').read_text())
    assert report['strategy'] == 'solo'
    assert [p['phase'] for p in report['passes']] == ['account']


@pytest.mark.parametrize('failures', [1, 2])
def test_solo_only_one_targeted_continuation(tmp_path, monkeypatch, failures):
    job, calls, build, _ = setup_run(tmp_path, monkeypatch)
    validations = []
    def feedback(path):
        validations.append(path)
        return ['Precise validation failure'] if len(validations) <= failures else []
    if failures == 2:
        with pytest.raises(RuntimeError, match='correction limit'):
            workflow.run_workflow(job, tmp_path, 'initial', build, validation_feedback=feedback)
    else:
        final = workflow.run_workflow(job, tmp_path, 'initial', build, validation_feedback=feedback)
        assert json.loads(final.read_text()) == {'phase': 1}
    assert len(calls) == 2
    assert 'resume' in calls[1][0]
    assert 'Precise validation failure' in calls[1][1]['input']
    assert 'Do not repeat completed accounting operations' in calls[1][1]['input']
