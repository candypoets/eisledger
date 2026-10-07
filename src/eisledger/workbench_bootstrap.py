"""Prepare public facts/contracts once before a tenant operator starts.

This uses the same tenant-bound workbench API as the CLI. It never classifies,
mutates accounting state or selects a no-work lane. Sol retains those decisions.
"""
from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path

from .odoo_receipts import CURRENT, CommandReceipt, RecordedClient
from .workbench_artifacts import private_path
from .workbench_intake import _atomic, prepare
from .workbench_job_context import admitted_input, prepare_job_context


ENTRY_BYTES = 32 * 1024


def bounded_entry(value, evidence, limit=ENTRY_BYTES):
    """Bound delivery only; retain full public facts behind exact hash pointers."""
    result = deepcopy(value)
    if result.get('eligible') is True and 'native_work' in result:
        # Empty native state is not an accounting classification. Keep the
        # contract available without charging simple intake every model turn.
        result['native_work'] = {'evidence': evidence, 'exact_pointer': '/native_work',
            'inspect_argv': ['eisledger-odoo', 'inspect', '--saved', evidence['path'],
                '--sha256', evidence['sha256'], '--field', '/native_work'],
            'meaning': 'Local exact contract; inspect if Sol selects supported native work. Empty state does not decide the accounting lane.'}
    result['entry_projection'] = {'evidence': evidence, 'has_more': False,
        'omitted': [], 'meaning': 'Select omitted fields by exact JSON pointer; delivery does not establish review.'}
    def size():
        return len(json.dumps(result, ensure_ascii=False, separators=(',', ':')).encode())
    # Prefer current sources over historical context and native record listings.
    assigned = result.get('assigned_work', {})
    if size() > limit and isinstance(assigned.get('prior_preparations'), dict):
        prior = assigned['prior_preparations']
        assigned['prior_preparations'] = {key: deepcopy(prior[key]) for key in
            ('evidence', 'input_evidence', 'count', 'exact_pointer', 'freshness', 'meaning') if key in prior}
        assigned['prior_preparations']['has_more'] = True
        result['entry_projection']['omitted'].append('/assigned_work/prior_preparations')
    for key in ('prior_work', 'projection'):
        if size() <= limit:
            break
        if key in result:
            result[key] = {'has_more': True, 'evidence': evidence, 'exact_pointer': '/' + key}
            result['entry_projection']['omitted'].append('/' + key)
    sources = result.get('sources', {})
    rows = sources.get('source_texts', [])
    original_count = len(rows)
    while rows and size() > limit:
        rows.pop()
    if len(rows) < original_count:
        sources['has_more'] = True
        sources['source_texts_has_more'] = True
        sources['entry_source_selection'] = {'evidence': evidence,
            'exact_pointer': '/sources/source_texts', 'projected_count': len(rows),
            'retained_count': original_count, 'meaning': 'Omitted sources still require operator inspection and disposition.'}
        result['entry_projection']['omitted'].append('/sources/source_texts')
    result['entry_projection']['has_more'] = bool(result['entry_projection']['omitted'])
    if size() > limit:
        result = {'eligible': False, 'fallback': 'ordinary_workbench', 'owner': 'internal',
            'reason': 'Prepared public inputs exceed entry budget; inspect exact retained fields before selecting work.',
            'entry_projection': {'evidence': evidence, 'has_more': True, 'exact_pointer': '',
                'available_fields': list(value), 'meaning': 'Full source/native contracts retained; no accounting classification.'}}
    return result


MENU_BYTES = 28 * 1024


def account_menu(client, job, workspace, destination):
    """Official chart menu for this company, once per job; reading it needs no call.

    Unavailable or oversized menus are reported, never guessed; account choice then
    uses ordinary --chart navigation.
    """
    try:
        clock = json.loads((Path(job) / 'job.json').read_text()).get('preparation_context', {}).get('current_date')
        response = client.execute_kw('eisledger.accounting.workbench', 'inspect',
            [{'candidate_context': {'direction': 'purchase', 'account_menu': True,
                                    **({'accounting_date': clock} if clock else {})}, 'limit': 10}], {})
        menu = response['candidate_context']['account_menu']
        evidence = _atomic(workspace, destination / 'account-menu.json', menu)
    except Exception as error:  # Preparation aid only; account choice stays available natively.
        return {'state': 'unavailable', 'error_type': type(error).__name__,
                'fallback': 'Use inspect --candidates purchase|sale --chart [CODE].'}
    if menu.get('state') != 'resolved':
        return {**menu, 'evidence': evidence, 'fallback': 'Use inspect --candidates purchase|sale --chart [CODE].'}
    if len(json.dumps(menu, ensure_ascii=False, separators=(',', ':')).encode()) > MENU_BYTES:
        return {'state': 'retained_only', 'evidence': evidence, 'reason': 'menu_exceeds_prompt_budget',
                'fallback': 'Read the retained menu file or use --chart.'}
    return {**menu, 'evidence': evidence}


def prepare_operator_inputs(client, job, workspace, job_id, *, tenant_id=None):
    """Return the ordinary public projection with durable native-call telemetry.

    A pre-existing preparation is a recovery signal, not permission to overwrite
    its evidence or retry an accounting operation. Failed/unknown native reads
    remain recorded and require the ordinary receipt disposition.
    """
    job, workspace = Path(job), Path(workspace)
    destination = Path('internal') / job_id / 'bootstrap'
    directory = private_path(workspace,destination/'bundle.json').parent
    if directory.exists():
        return {'eligible':False,'fallback':'ordinary_workbench','owner':'internal',
                'reason':'Prior preparation exists; inspect retained artifacts and exact native status before new work.',
                'retained_directory':str(destination)}
    receipt = CommandReceipt(job)
    token = CURRENT.set(receipt)
    receipt.event('runtime_preparation', adapter='existing tenant accounting workbench',
                  model_classification=False, accounting_mutation=False)
    try:
        admitted = admitted_input(job, job_id, tenant_id)
        observations = []
        result = prepare(RecordedClient(client,receipt),job,workspace,destination,
                         observation_callback=observations.append)
        result['assigned_work'] = prepare_job_context(job, workspace, job_id, admitted, _atomic)
        # Give the workspace-only inspector a byte-identical manifest target.
        from .workbench_operator_input import retain_stdin
        manifest_bytes = (job / 'document-extraction.json').read_bytes()
        mirror = retain_stdin(workspace, destination / 'source-manifest.json', io.BytesIO(manifest_bytes))
        result['sources']['document_manifest']['evidence'] = {
            'path': str(mirror.relative_to(workspace.resolve())),
            'sha256': hashlib.sha256(manifest_bytes).hexdigest()}
        observation = observations[0] if observations else {}
        observed_ref = _atomic(workspace, destination / 'native-observation.json', observation)
        result['native_observation'] = {'evidence': observed_ref, 'exact_pointer': '',
            'meaning': 'Retained actual inspection response; fields absent after an unavailable read remain unknown. Draft fingerprint is a stored settlement checkpoint, not freshly compared current ledger input. No current completeness, review or readiness inferred.'}
        for index, row in enumerate(result.get('projection', {}).get('settlement', {}).get('drafts', [])):
            row['observation'] = {'evidence': observed_ref, 'exact_pointer': '/settlement/drafts/' + str(index)}
        from .workbench_native_contract import native_work_contract
        result['native_work'] = native_work_contract(workspace, destination / 'native-work',
            source_manifest=result['sources']['document_manifest']['evidence'])
        evidence = _atomic(workspace, destination / 'public-projection.json', result)
        # Only after a successful native observation: an uncertain read gets no follow-up calls.
        menu = (account_menu(RecordedClient(client, receipt), job, workspace, destination)
                if observations and receipt.rpc_uncertain == 0 else
                {'state': 'not_loaded', 'reason': 'native_preparation_unobserved',
                 'fallback': 'Use inspect --candidates purchase|sale --chart [CODE].'})
        receipt.event('succeeded')
        return {**bounded_entry(result, evidence, ENTRY_BYTES - 512),'runtime_preparation':{'receipt_id':receipt.id,
                'semantics':'Facts/contract preparation only; Sol selects accounting treatment and the work lane.'},
                'account_menu': menu}
    except Exception as error:
        receipt.event('failed',error_type=type(error).__name__,
                      ledger_dispatch='not_called' if receipt.rpc_started==0 else 'recorded')
        return {'eligible':False,'fallback':'ordinary_workbench','owner':'internal',
                'reason':'Prepared inputs unavailable; inspect exact receipt/evidence and continue supported ordinary work.',
                'error_type':type(error).__name__,'receipt_id':receipt.id}
    finally:
        CURRENT.reset(token)
        receipt.output.close()
