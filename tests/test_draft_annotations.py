import hashlib
import json

from eisledger import draft_annotations


def saved(workspace, path, value):
    target = workspace / path
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(value).encode()
    target.write_bytes(payload)
    return {'path': path, 'sha256': hashlib.sha256(payload).hexdigest()}


def receipt(key, move_id, state='draft', move_type='out_invoice'):
    return {'key': key, 'state': 'verified', 'readbacks': [{'model': 'account.move', 'records': [
        {'id': move_id, 'state': state, 'move_type': move_type, 'ref': 'INV-' + str(move_id)}]}]}


def setup(tmp_path):
    workspace = tmp_path / 'workspace'; job = tmp_path / 'job'; job.mkdir()
    (job / 'job.json').write_text('{}')
    receipts = saved(workspace, 'internal/job_1/invoices-01/receipts.json', {'receipts': [
        receipt('sale-1', 10), receipt('sale-2', 11), receipt('posted', 12, state='posted'),
        receipt('entry', 13, move_type='entry')]})
    template = {'receipt_evidence': [receipts], 'plan': {'documents': [
        {'source_id': 1, 'native_receipts': [{'path': receipts['path'], 'key': 'sale-1'},
                                             {'path': receipts['path'], 'key': 'posted'},
                                             {'path': receipts['path'], 'key': 'entry'}]},
        {'source_id': 2, 'native_receipts': [{'path': receipts['path'], 'key': 'sale-2'}]}]}}
    decisions = {'documents': {'1': {'disposition': 'Retained net-only draft pending VAT treatment'},
                               '2': {'disposition': 'Recorded'}},
                 'exceptions': {'VAT': {'message': 'Explain the 19% VAT label', 'source': [1, 3]},
                                'LOOKUP': {'message': 'Adapter unavailable', 'source': []}}}
    return workspace, job, decisions, template


class Client:
    def __init__(self, rows):
        self.rows = rows; self.writes = []

    def execute_kw(self, model, method, args, kwargs):
        assert model == 'account.move'
        if method == 'read':
            return [self.rows[i] for i in args[0] if i in self.rows]
        assert method == 'write'
        self.writes.append(args)
        return True


def test_plan_reuses_recorded_words_for_source_draft_invoices_only(tmp_path):
    workspace, job, decisions, template = setup(tmp_path)
    plan = draft_annotations.plan(decisions, template, workspace)
    assert [item['move_id'] for item in plan] == [10]
    assert plan[0]['exceptions'] == ['VAT'] and plan[0]['source_ids'] == [1]
    assert 'Retained net-only draft pending VAT treatment' in plan[0]['narration']
    assert 'VAT: Explain the 19% VAT label' in plan[0]['narration']
    assert 'Adapter unavailable' not in plan[0]['narration']


def test_runtime_writes_only_empty_current_draft_notes(tmp_path):
    workspace, job, decisions, template = setup(tmp_path)
    decisions['exceptions']['SECOND'] = {'message': 'Second source question', 'source': [2]}
    folder = workspace / 'internal/job_1/finish-01'
    assert draft_annotations.record(job, workspace, folder, decisions, template)
    client = Client({10: {'id': 10, 'state': 'draft', 'move_type': 'out_invoice', 'narration': '<p><br></p>', 'ref': 'INV-10'},
                     11: {'id': 11, 'state': 'draft', 'move_type': 'out_invoice', 'narration': '<p>Agent note</p>', 'ref': 'INV-11'}})
    outcome = draft_annotations.apply(client, job, workspace)
    assert [args[0] for args in client.writes] == [[10]]
    assert outcome['written'][0]['exceptions'] == ['VAT']
    assert outcome['skipped'] == [{'move_id': 11, 'reason': 'existing_note_preserved'}]
    assert json.loads((job / 'draft-annotation-results.json').read_text())['written'][0]['move_id'] == 10
    # A posted invoice is never touched, even when planned earlier.
    client = Client({10: {'id': 10, 'state': 'posted', 'move_type': 'out_invoice', 'narration': False, 'ref': 'INV-10'},
                     11: {'id': 11, 'state': 'draft', 'move_type': 'out_invoice', 'narration': 'x', 'ref': 'INV-11'}})
    assert draft_annotations.apply(client, job, workspace)['written'] == [] and client.writes == []


def test_no_exceptions_clears_a_stale_pointer(tmp_path):
    workspace, job, decisions, template = setup(tmp_path)
    folder = workspace / 'internal/job_1/finish-01'
    draft_annotations.record(job, workspace, folder, decisions, template)
    assert (job / 'draft-annotations.json').exists()
    decisions['exceptions'] = {}
    assert draft_annotations.record(job, workspace, workspace / 'internal/job_1/finish-02', decisions, template) is None
    assert not (job / 'draft-annotations.json').exists()
    assert draft_annotations.apply(Client({}), job, workspace) is None


def test_invoice_linked_to_its_document_and_a_processor_report_keeps_both_exceptions(tmp_path):
    workspace, job, decisions, template = setup(tmp_path)
    receipts = template['receipt_evidence'][0]['path']
    # Shared pattern: the processor CSV (source 3) is linked first, the invoice PDF (source 1) second.
    template['plan']['documents'].insert(0, {'source_id': 3, 'native_receipts': [{'path': receipts, 'key': 'sale-1'}]})
    decisions['documents']['3'] = {'disposition': 'Recorded processor collections'}
    decisions['exceptions']['STRIPE'] = {'message': 'Confirm processor fee identity', 'source': [3]}
    item, = draft_annotations.plan(decisions, template, workspace)
    assert item['source_ids'] == [3, 1]
    assert set(item['exceptions']) == {'STRIPE', 'VAT'}
    assert 'Explain the 19% VAT label' in item['narration'] and 'Confirm processor fee identity' in item['narration']
    assert item['narration'].count('Explain the 19% VAT label') == 1
    assert 'Source 1: Retained net-only draft' in item['narration'] and 'Source 3: Recorded processor' in item['narration']
