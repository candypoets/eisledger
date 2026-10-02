import json
from eisledger.codex_usage import summarize


def trace(path, rows):
    path.write_text('\n'.join(json.dumps(row) for row in rows))
    return path


def start(thread):
    return [{'type': 'thread.started', 'thread_id': thread}, {'type': 'turn.started'}]


def complete(i, c, o):
    return {'type': 'turn.completed', 'usage': {'input_tokens': i, 'cached_input_tokens': c, 'output_tokens': o}}


def test_thread_maxima_even_when_snapshots_repeat_across_files(tmp_path):
    a = trace(tmp_path/'a', start('A') + [complete(100, 40, 10)])
    b = trace(tmp_path/'b', start('A') + [complete(300, 200, 25)])
    c = trace(tmp_path/'c', start('B') + [complete(50, 0, 5)])
    result = summarize([b, a, c, b])
    assert result['usage_complete']
    assert result['known_usage'] == {'input_tokens': 350, 'cached_input_tokens': 200, 'output_tokens': 30, 'uncached_input_tokens': 150}


def test_late_failed_turn_is_unknown_even_with_earlier_completed_usage(tmp_path):
    path = trace(tmp_path/'events', start('A') + [complete(100, 40, 10), {'type': 'turn.started'}, {'type': 'turn.failed'}])
    result = summarize([path])
    assert not result['usage_complete'] and result['incomplete_threads'] == ['A']
    assert result['known_usage']['input_tokens'] == 100


def test_tool_start_completion_deduplicated_and_missing_usage_retained(tmp_path):
    item = {'type': 'command_execution', 'id': 'cmd1'}
    path = trace(tmp_path/'events', start('A') + [{'type': 'item.started', 'item': item}, {'type': 'item.completed', 'item': item}])
    result = summarize([path, path])
    assert result['shell_calls'] == result['tool_calls'] == 1
    assert not result['usage_complete']


def test_resumed_turn_item_ids_can_restart_at_zero(tmp_path):
    item = {'type': 'command_execution', 'id': 'item_0'}
    rows = start('A') + [{'type': 'item.completed', 'item': item}, complete(100, 40, 10)]
    rows += start('A') + [{'type': 'item.completed', 'item': item}, complete(300, 200, 25)]
    path = trace(tmp_path/'events', rows)
    result = summarize([path])
    assert result['shell_calls'] == 2
    assert result['known_usage']['input_tokens'] == 300


def test_rollout_includes_images_and_thread_maxima_without_payload_leak(tmp_path):
    from eisledger.codex_usage import rollout_summary
    usage={'input_tokens':100,'cached_input_tokens':40,'output_tokens':10}
    rows=[{'type':'session_meta','payload':{'id':'A'}}]
    rows += [{'type':'token_usage_record','payload':{'thread_id':'A','thread_token_usage':usage}}]*2
    for kind,identity in [('CommandExecution','shell'),('ImageView','image'),('FileChange','patch')]:
        event={'type':'event_msg','payload':{'type':'item_completed','thread_id':'A','turn_id':'turn',
            'item':{'type':kind,'id':identity,'command':'PRIVATE SOURCE','path':'PRIVATE PATH'}}}
        rows += [event,event]
    rows += [{'type':'response_item','payload':{'type':'custom_tool_call','call_id':'model1','input':'PRIVATE ARGS'}}]*2
    path=trace(tmp_path/'rollout',rows)
    result=rollout_summary([path,path])
    assert result['tool_calls']==3 and result['shell_calls']==result['image_views']==result['file_change_calls']==1
    assert result['model_tool_calls']==1
    assert result['known_usage']['input_tokens']==100
    assert 'PRIVATE' not in json.dumps(result)
    assert result['completion_source']=='workflow_and_cli_events'


def test_partial_native_counters_do_not_clear_failed_turn_unknown_usage(tmp_path):
    path=trace(tmp_path/'events',start('A')+[{'type':'turn.failed'}])
    counters={'usage_observed':True,'threads':{'A':{'input_tokens':300,'cached_input_tokens':200,'output_tokens':25}},
              'tool_calls':3,'shell_calls':2,'image_views':1,'model_tool_calls':1}
    result=summarize([path],rollout_counters=counters)
    assert result['known_usage']['input_tokens']==300
    assert result['tool_calls']==3 and result['image_views']==1
    assert not result['usage_complete']


def test_cli_file_changes_deduplicate_and_legacy_native_projection_is_not_double_counted(tmp_path):
    item={'type':'file_change','id':'patch1'}
    path=trace(tmp_path/'events',start('A')+[{'type':'item.started','item':item},
        {'type':'item.completed','item':item},complete(100,40,10)])
    cli=summarize([path,path])
    assert cli['tool_calls']==cli['file_change_calls']==1 and cli['shell_calls']==0
    legacy={'usage_observed':True,'threads':{'A':{'input_tokens':100,'cached_input_tokens':40,'output_tokens':10}},
            'tool_calls':3,'shell_calls':2,'image_views':1,'model_tool_calls':2,'completed_item_counts':{'FileChange':2}}
    old=summarize([path],rollout_counters=legacy)
    current=summarize([path],rollout_counters={**legacy,'tool_calls':5,'file_change_calls':2})
    assert old==current
    assert old['tool_calls']==5 and old['file_change_calls']==2 and old['known_usage']['input_tokens']==100
