import json
from jev_request_profile import profile


def test_retries_and_unchanged_initial_packets_are_counted_separately(tmp_path):
    packets=[({'evidence':'same'},0),({'evidence':'same'},1),({'evidence':'same'},0),({'evidence':'new'},0)]
    for index,(packet,attempt) in enumerate(packets):
        (tmp_path/f'{index}-request.json').write_text(json.dumps({'node':'selection','packet':packet,'attempt':attempt,'estimate':.001}))
    (tmp_path/'0-error.json').write_text(json.dumps({'statusCode':502}))
    (tmp_path/'context-reuse.jsonl').write_text(json.dumps({'node':'retrieve_invoice_context','packetSha256':'same','inFlight':False})+'\n')
    result=profile(tmp_path)
    assert result['contextReuseHits']==1
    assert result['contextReuseByNode']=={'retrieve_invoice_context':1}
    assert result['dispatches']==4
    assert result['initialDecisions']==3
    assert result['retries']==1
    assert result['identicalInitialRepeats']==1
    assert result['nodes']['selection']['errors']=={'502':1}
    assert result['nodes']['selection']['reservedEstimate']==.004
