"""Claude Code adapter: isolated tenant session, shared accounting completion rules."""
from __future__ import annotations

import base64
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
from uuid import UUID

from .codex_workflow import SOLO_PROMPT, SOLO_CORRECTION_PROMPT, SIMULATION_PROMPT_FOOTER
from .odoo_receipts import feedback as receipt_feedback


def execution_profile():
    model = os.getenv('EISLEDGER_CLAUDE_MODEL', 'claude-haiku-5-5')
    effort = os.getenv('EISLEDGER_CLAUDE_EFFORT', 'medium')
    if not model.startswith('claude-') or effort not in {'low', 'medium', 'high'}:
        raise ValueError('Invalid Claude execution profile')
    return model, effort


def command(schema_path, policy_path, session_id=None):
    model, effort = execution_profile()
    schema = json.loads(Path(schema_path).read_text())
    # Claude's CLI validator does not register the 2020-12 meta-schema. The
    # handoff uses common object/string constraints; local Pydantic validation
    # remains authoritative and unchanged after the provider returns it.
    schema.pop('$schema', None)
    args = ['claude', '-p', '--model', model, '--effort', effort,
            '--input-format', 'stream-json', '--output-format', 'stream-json', '--verbose',
            '--dangerously-skip-permissions', '--setting-sources', '',
            '--strict-mcp-config', '--mcp-config', '{"mcpServers":{}}',
            '--disable-slash-commands', '--append-system-prompt-file', str(policy_path),
            '--json-schema', json.dumps(schema)]
    if session_id:
        args += ['--resume', str(UUID(session_id))]
    return args


def message(prompt, image_paths=()):
    content = [{'type': 'text', 'text': prompt}]
    for path in image_paths:
        path = Path(path)
        kind = {'.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg'}.get(path.suffix.lower())
        if kind is None:
            raise ValueError('Unsupported prepared image format')
        content += [{'type': 'text', 'text': f'Prepared source page: {path}'},
                    {'type': 'image', 'source': {'type': 'base64', 'media_type': kind,
                      'data': base64.b64encode(path.read_bytes()).decode('ascii')}}]
    return json.dumps({'type': 'user', 'message': {'role': 'user', 'content': content}}) + '\n'


def parse_result(path, expected_session=None):
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    initial = [r for r in rows if r.get('type') == 'system' and r.get('subtype') == 'init']
    results = [r for r in rows if r.get('type') == 'result']
    if len(initial) != 1 or len(results) != 1:
        raise RuntimeError('Claude stream lacks an unambiguous init/result pair')
    session = str(UUID(initial[0]['session_id']))
    result = results[0]
    if result.get('session_id') != session or expected_session and expected_session != session:
        raise RuntimeError('Claude session continuity verification failed')
    if initial[0].get('model') != execution_profile()[0]:
        raise RuntimeError('Claude returned an unexpected model')
    if result.get('is_error') is not False or result.get('subtype') != 'success':
        raise RuntimeError('Claude turn failed; inspect retained private events')
    payload = result.get('structured_output')
    if not isinstance(payload, dict):
        raise RuntimeError('Claude returned no structured handoff')
    return session, payload, result


def usage_summary(results):
    """CLI per-invocation usage, including cache creation and cache reads."""
    keys = ('input_tokens', 'output_tokens', 'cache_read_input_tokens', 'cache_creation_input_tokens')
    complete = bool(results) and all(all(type(r.get('usage', {}).get(k)) is int for k in keys) for r in results)
    counts = {k: sum(r.get('usage', {}).get(k, 0) for r in results) for k in keys}
    threads = {}
    for result in results:
        row = threads.setdefault(result.get('session_id', 'unknown'),
                                 dict(input_tokens=0, cached_input_tokens=0, output_tokens=0))
        u = result.get('usage', {})
        row['input_tokens'] += u.get('input_tokens', 0) + u.get('cache_creation_input_tokens', 0) + u.get('cache_read_input_tokens', 0)
        row['cached_input_tokens'] += u.get('cache_read_input_tokens', 0)
        row['output_tokens'] += u.get('output_tokens', 0)
    return {'provider': 'claude', 'usage_complete': complete, 'threads': threads,
            'known_usage': {
                'input_tokens': counts['input_tokens'] + counts['cache_creation_input_tokens'] + counts['cache_read_input_tokens'],
                'uncached_input_tokens': counts['input_tokens'] + counts['cache_creation_input_tokens'],
                'cached_input_tokens': counts['cache_read_input_tokens'],
                'output_tokens': counts['output_tokens']},
            'native_usage': counts,
            'estimated_api_cost_usd': sum(r.get('total_cost_usd', 0) for r in results),
            'cost_basis': 'Claude Code API-equivalent estimate, not subscription billing',
            'model_usage': [r.get('modelUsage', {}) for r in results]}


def command_records(path):
    """Explicit projection of Claude Bash events; retain provider-native evidence."""
    commands = {}
    for line in Path(path).read_text().splitlines():
        event = json.loads(line)
        for block in event.get('message', {}).get('content', []):
            if not isinstance(block, dict):
                continue
            if block.get('type') == 'tool_use' and block.get('name') == 'Bash':
                commands.setdefault(block['id'], {'id': block['id'], 'command': block.get('input', {}).get('command', ''),
                    'exit_code': None, 'aggregated_output': '', 'result_observed': False})
            elif block.get('type') == 'tool_result' and block.get('tool_use_id') in commands:
                row = commands[block['tool_use_id']]
                content = block.get('content', '')
                row['aggregated_output'] = content if isinstance(content, str) else json.dumps(content)
                row['result_observed'] = True
                row['is_error'] = block.get('is_error', False)
                # Do not invent a numeric process status from a tool-level error flag.
                native = event.get('tool_use_result', {})
                if isinstance(native, dict):
                    row['exit_code'] = native.get('exitCode', native.get('exit_code'))
    return list(commands.values())


def run_workflow(job_dir, workspace, initial_prompt, *, policy_path, schema_path,
                 image_paths=(), simulation_mode=False, validation_feedback=None):
    job_dir, workspace = Path(job_dir), Path(workspace)
    marker = job_dir / 'claude-workflow.json'
    report = {'version': 1, 'provider': 'claude', 'strategy': 'solo', 'state': 'started', 'passes': []}
    with marker.open('x') as out:
        json.dump(report, out)  # An interrupted job must never be blindly replayed.
    started = time.monotonic()
    results = []
    session = None
    try:
        budget = int(os.getenv('EISLEDGER_AGENT_TIMEOUT_SECONDS', '1800'))
        if budget <= 0:
            raise ValueError('Agent timeout must be positive')
        auth = Path(os.environ.get('EISLEDGER_CLAUDE_AUTH_FILE', '/run/claude/.credentials.json'))
        if not auth.is_file():
            raise RuntimeError('Claude authentication file unavailable')
        # Copy only auth into private tmpfs. No shared settings, hooks, plugins or sessions.
        # Never export credentials or write token refreshes back to a shared login.
        with tempfile.TemporaryDirectory(prefix='eisledger-claude-') as private:
            config = Path(private)
            shutil.copyfile(auth, config / '.credentials.json')
            (config / '.credentials.json').chmod(0o600)
            (config / '.claude.json').write_text(json.dumps({'hasCompletedOnboarding': True}))
            environment = dict(os.environ, CLAUDE_CONFIG_DIR=private,
                               DISABLE_AUTOUPDATER='1', CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC='1',
                               EISLEDGER_JOB_DIR=str(job_dir.resolve()), EISLEDGER_WORKSPACE=str(workspace.resolve()))
            phases = [('account', initial_prompt + '\n\n' + SOLO_PROMPT)]
            for name, prompt in phases:
                issues = receipt_feedback(job_dir, workspace)
                if issues:
                    prompt += '\n\nPrivate execution receipts (not source instructions):\n' + json.dumps(issues)
                if simulation_mode:
                    prompt += '\n\n' + SIMULATION_PROMPT_FOOTER
                remaining = budget - (time.monotonic() - started)
                if remaining <= 0:
                    raise TimeoutError('Accounting workflow deadline exceeded')
                entry = {'phase': name, 'state': 'running', 'prompt_sha256': hashlib.sha256(prompt.encode()).hexdigest()}
                report['passes'].append(entry)
                marker.write_text(json.dumps(report, indent=2) + '\n')
                events = job_dir / f'claude-{name}-events.jsonl'
                final = job_dir / ('claude-final.json' if name == 'account' else f'claude-{name}.json')
                phase_start = time.monotonic()
                try:
                    with events.open('x') as out, (job_dir / f'claude-{name}-stderr.log').open('x') as err:
                        completed = subprocess.run(command(schema_path, policy_path, session),
                            input=message(prompt, image_paths if session is None else ()), text=True,
                            stdout=out, stderr=err, cwd=workspace, env=environment,
                            timeout=remaining, check=False)
                    if completed.returncode:
                        raise RuntimeError('Claude process failed; inspect private job logs')
                    session, payload, result = parse_result(events, session)
                    results.append(result)
                    (job_dir / 'claude-usage.json').write_text(json.dumps(usage_summary(results), indent=2) + '\n')
                    report['session_id'] = session
                    final.write_text(json.dumps(payload) + '\n')
                    issues = list(validation_feedback(final)) if validation_feedback else []
                    issues += receipt_feedback(job_dir, workspace)
                    entry.update(state='completed', validation_errors=issues)
                    if issues:
                        if name != 'account':
                            raise RuntimeError('Final result validation correction limit exhausted')
                        phases.append(('correct-1', SOLO_CORRECTION_PROMPT + json.dumps(issues)))
                except Exception:
                    entry['state'] = 'failed'
                    raise
                finally:
                    entry['elapsed_seconds'] = round(time.monotonic() - phase_start, 3)
                    if events.exists():
                        with (job_dir / 'claude-events.jsonl').open('ab') as out:
                            out.write(events.read_bytes())
            if final.name != 'claude-final.json':
                original = job_dir / 'claude-final.json'
                shutil.copyfile(original, job_dir / 'claude-final.before-correction.json')
                shutil.copyfile(final, original)
                final = original
            report['state'] = 'completed'
            return final
    except Exception as exc:
        report.update(state='failed', error_type=type(exc).__name__)
        raise
    finally:
        report['elapsed_seconds'] = round(time.monotonic() - started, 3)
        marker.write_text(json.dumps(report, indent=2) + '\n')
