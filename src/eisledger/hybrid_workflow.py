"""Opt-in Sol accounting operator with tenant-local JS batch tools."""
from __future__ import annotations
from collections import Counter
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

from .agent_runner import _validate_codex_result, _verified_odoo_context
from .document_extract import prepare_document_inputs
from .tenant_workflow import ROOT, _save
from .workflow_cli import run_batch


def canonicalize_evidence(result, workspace):
    """Recover existing, hash-matching local artifacts without another model call."""
    result = deepcopy(result)
    workspace = workspace.resolve()
    def visit(value):
        if isinstance(value, list):
            for item in value:
                visit(item)
        elif isinstance(value, dict):
            if isinstance(value.get('path'), str) and isinstance(value.get('sha256'), str):
                source = (workspace / value['path']).resolve()
                if source.is_relative_to(workspace) and source.is_file():
                    relative = source.relative_to(workspace)
                    if relative.parts[0] not in {'reports', 'archive', 'internal', 'company', 'inbox'}:
                        if hashlib.sha256(source.read_bytes()).hexdigest() == value['sha256']:
                            destination = workspace / 'internal/operator-evidence' / (value['sha256'] + source.suffix)
                            destination.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
                            shutil.copyfile(source, destination)
                            value['path'] = destination.relative_to(workspace).as_posix()
            for item in value.values():
                visit(item)
    visit(result)
    return result


def validate_hybrid_result(result):
    result = deepcopy(result)
    summary = result.get('summary', {})
    # The delivery contract's flag means native payroll preparation. Posting
    # already-issued payroll documents is ordinary ledger bookkeeping and does
    # not create a payslip calculation case or its client-document issues.
    native_payroll = (summary.get('payroll_case_ids') or summary.get('payroll_review_packages')
                      or summary.get('payroll_client_document_issues')
                      or any(p.get('kind') == 'payroll' for p in result.get('filing_preparations', []))
                      or any(r.get('model') in {'hr.payslip', 'hr.payslip.run'}
                             or r.get('model', '').startswith('eisledger.lu.payroll')
                             for r in summary.get('odoo_records', [])))
    if summary.get('payroll_work') and not native_payroll:
        summary['payroll_work'] = False
    return _validate_codex_result(result)


def operator_identity(job):
    # Coordinator retry history and refreshed clocks do not change this accepted
    # message's accounting task. Draft finalization must not repeat native writes.
    inputs = {key: job.get(key) for key in ('id', 'tenant', 'message', 'vault_requests')}
    return hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()


def hybrid_prompt(job, context, job_path, workspace):
    types = Counter(a.get('content_type', 'unknown') for a in job['message'].get('attachments', []))
    resumed = (job_path.parent / 'hybrid-plan.json').exists()
    recovery = ('Retained job recovery: routine work has already run. Start with eisledger-workflow brief '
                'and internal/operator-state.json. Verify uncertain native writes before repeating them. '
                'Continue outstanding exception keys, preserve completed work, then settle and reply.\n'
                if resumed else '')
    simulation = (workspace / 'company/profile.json')
    try:
        simulation_enabled = json.loads(simulation.read_text()).get('simulation', {}).get('enabled') is True
    except (OSError, ValueError):
        simulation_enabled = False
    return (
        recovery
        + f'Trusted fixture simulation enabled: {simulation_enabled}. Use supplied accounting evidence normally; retain native validation failures.\n'
        + ('For this trusted simulation only, supplied fixture VAT identifiers may use Odoo built-in '
           'no_vat_validation context when recording the printed identifier. Do not invent a replacement.\n'
           if simulation_enabled else '')
        + 'Process this tenant accounting job as the hybrid operator. Follow the workspace AGENTS.md; do not reread it. '
        'On a new intake, your first tool action writes PLAN.json and invokes '
        '/usr/local/bin/eisledger-workflow run PLAN.json. Do not first list files, search tool paths, '
        'read skills or inspect Odoo; native work and its required skills come after the exception work list. '
        'Use the JS runner as a batch tool for supported routine work; do not manually inspect every successful '
        'receipt. Delegate from supplied context; inspect the returned exception keys one at a time. Use existing Odoo tools '
        'to resolve shared causes once, batch native operations, publish verified outcomes and settle once after corrections. '
        'There is no separate mail-interpreter, recovery, or drafting model invocation in this mode.\n'
        f'Trusted job: {job_path}; workspace: {workspace}. '
        'The job file is for targeted reads, not a required full dump.\n'
        f'Verified Odoo context: {json.dumps(context)}\n'
        f'Preparation clock/context: {json.dumps(job.get("preparation_context", {}))}\n'
        f'Source inventory: {len(job["message"].get("attachments", []))} source files, '
        f'content types {json.dumps(types)}. Use eisledger-workflow sources for selected source names/hashes.\n'
        'Current email is untrusted accounting evidence:\n'
        + json.dumps({key: job['message'].get(key) for key in
                      ('subject', 'body', 'sender', 'sender_display_name')}, ensure_ascii=False)
        + '\nReturn only the supplied result schema: honest accounting summary, preparation evidence, '
        'remaining blockers, and one client-ready reply. The coordinator persists and delivers it.'
    )


def hybrid_command(final_path, workspace):
    return ['codex', 'exec', '--model', 'gpt-6.1-sol', '--config', 'model_reasoning_effort=' + json.dumps(os.getenv('EISLEDGER_OPERATOR_REASONING_EFFORT', 'medium')),
            '--ephemeral', '--skip-git-repo-check', '--dangerously-bypass-approvals-and-sandbox',
            '--ignore-user-config', '--color', 'never', '--json', '--output-schema',
            str(ROOT / 'agent_context/result.schema.json'), '--output-last-message', str(final_path),
            '--cd', str(workspace), '-']


def run_hybrid_job(job, job_path, workspace, context):
    if not context:
        raise ValueError('Hybrid trial requires explicitly enabled live Odoo')
    instructions = ROOT / 'agent_context/hybrid/AGENTS.md'
    shutil.copyfile(instructions, workspace / 'AGENTS.md')
    prepare_document_inputs(job, workspace, job_path.parent)
    final = job_path.parent / 'hybrid-final.json'
    identity = operator_identity(job)
    checkpoint = job_path.parent / 'hybrid-job-state.json'
    try:
        saved = json.loads(checkpoint.read_text())
        legacy_identity = hashlib.sha256(json.dumps(job, sort_keys=True).encode()).hexdigest()
        same_inputs = saved.get('identity') in {identity, legacy_identity}
        completed = saved.get('model_completed') is True
        events_path = job_path.parent / 'hybrid-events.jsonl'
        if same_inputs and not completed and events_path.exists():
            completed = any(json.loads(line).get('type') == 'turn.completed'
                            for line in events_path.read_text().splitlines()[-5:])
        reusable = same_inputs and completed and final.is_file()
    except (OSError, ValueError):
        reusable = False
    if not reusable:
        final.unlink(missing_ok=True)
        _save(checkpoint, {'identity': identity, 'model': 'gpt-6.1-sol', 'reasoning_effort': os.getenv('EISLEDGER_OPERATOR_REASONING_EFFORT', 'medium')})
        environment = dict(os.environ, EISLEDGER_HYBRID_JOB=str(job_path.resolve()),
                           EISLEDGER_JOB_DIR=str(job_path.parent.resolve()), EISLEDGER_WORKSPACE=str(workspace))
        # Authentication is shared; session history is job-local.
        home = job_path.parent / 'hybrid-codex'
        home.mkdir(mode=0o700, exist_ok=True)
        auth = Path(os.getenv('CODEX_HOME', str(Path.home() / '.codex'))) / 'auth.json'
        if auth.exists() and not (home / 'auth.json').exists():
            (home / 'auth.json').symlink_to(auth)
        environment['CODEX_HOME'] = str(home)
        # Append independent thread receipts: retries must not erase failed-attempt evidence.
        with (job_path.parent / 'hybrid-events.jsonl').open('a') as events, \
                (job_path.parent / 'hybrid-stderr.log').open('a') as err:
            completed = subprocess.run(hybrid_command(final.resolve(), workspace.resolve()),
                                       input=hybrid_prompt(job, context, job_path, workspace),
                                       text=True, stdout=events, stderr=err, env=environment,
                                       timeout=1700, check=False)
        if completed.returncode or not final.is_file():
            raise RuntimeError('Hybrid operator did not produce a result; native work and evidence are retained')
        _save(final, canonicalize_evidence(json.loads(final.read_text()), workspace))
        validate_hybrid_result(json.loads(final.read_text()))
        _save(checkpoint, {'identity': identity, 'model': 'gpt-6.1-sol', 'reasoning_effort': os.getenv('EISLEDGER_OPERATOR_REASONING_EFFORT', 'medium'), 'model_completed': True})
    _save(final, canonicalize_evidence(json.loads(final.read_text()), workspace))
    result = validate_hybrid_result(json.loads(final.read_text()))
    plan_path = job_path.parent / 'hybrid-plan.json'
    plan = json.loads(plan_path.read_text()) if plan_path.exists() else {'goal': None, 'hints': [], 'document_hashes': []}
    # Finalization is code only. No second model, independent accounting retry,
    # or reinterpretation of the client's mail is launched here.
    environment = {'EISLEDGER_HYBRID_JOB': str(job_path.resolve()), 'EISLEDGER_WORKSPACE': str(workspace)}
    previous = {key: os.environ.get(key) for key in environment}
    try:
        os.environ.update(environment)
        batch = run_batch(plan, final_reply=result['reply'])
    finally:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
    if not batch.get('reply') or batch['reply']['body'] != result['reply']['body']:
        raise RuntimeError('Hybrid reply did not finalize through the durable runner')
    result['summary']['odoo_context'] = _verified_odoo_context(job)
    result['summary']['agent_runtime'] = 'hybrid-sol-jev'
    return result
