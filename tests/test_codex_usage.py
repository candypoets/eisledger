import importlib.util
import json
from pathlib import Path

spec = importlib.util.spec_from_file_location('codex_usage', Path(__file__).parents[1] / 'scripts/summarize_codex_usage.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def test_resumed_receipts_count_only_incremental_usage_and_independent_threads(tmp_path):
    def receipt(name, thread, usage):
        path = tmp_path / name
        path.write_text('\n'.join(map(json.dumps, [
            {'type': 'thread.started', 'thread_id': thread},
            {'type': 'turn.completed', 'usage': usage}])))
        return path
    recovery = receipt('recovery', 'shared', {'input_tokens': 614217, 'cached_input_tokens': 521856, 'output_tokens': 8484})
    reply = receipt('reply', 'shared', {'input_tokens': 1065046, 'cached_input_tokens': 847232, 'output_tokens': 10843})
    other = receipt('other', 'independent', {'input_tokens': 100, 'output_tokens': 10})
    summary = module.summarize([reply, other, recovery])
    assert summary['thread_count'] == 2
    assert summary['input_tokens'] == 1065146
    assert summary['output_tokens'] == 10853
    phase = next(row for row in summary['phases'] if row['path'] == str(reply))
    assert phase['input_tokens'] == 450829
    assert phase['output_tokens'] == 2359
    assert summary['missing_receipts'] == []


def test_successful_retry_does_not_hide_missing_usage_for_previous_thread(tmp_path):
    path = tmp_path / 'attempts.jsonl'
    events = [{'type': 'thread.started', 'thread_id': 'timed-out'}, {'type': 'turn.started'},
              {'type': 'thread.started', 'thread_id': 'retry'},
              {'type': 'turn.completed', 'usage': {'input_tokens': 100, 'output_tokens': 5}}]
    path.write_text('\n'.join(map(json.dumps, events)))
    summary = module.summarize([path])
    assert summary['input_tokens'] == 100
    assert summary['missing_threads'] == [{'thread_id': 'timed-out', 'paths': [str(path)]}]
    assert summary['missing_receipts'] == [str(path)]
