"""Manually gated model/image capability probe; no tenant or ledger mounted."""
import json
import os
from pathlib import Path
import secrets
import subprocess
import time

from proactive_preparation import LIBRARY, pdf, preflight


def main():
    if os.getenv('EISLEDGER_RUN_HTTP_ACCEPTANCE') != '1':
        raise SystemExit('Requires EISLEDGER_RUN_HTTP_ACCEPTANCE=1')
    preflight()
    import docker
    run = secrets.token_hex(12)
    destination = LIBRARY / ('luna-probe-' + run)
    destination.mkdir(mode=0o700, parents=True)
    (destination / 'image.pdf').write_bytes(pdf(['VISUAL PROBE: BLUE 7391']))
    subprocess.run(['pdftoppm', '-singlefile', '-png', '-scale-to', '1000',
                    str(destination / 'image.pdf'), str(destination / 'image')],
                   check=True, capture_output=True, timeout=30)
    os.chown(destination, 10001, 10001)
    command = ['codex', 'exec', '--model', 'gpt-5.6-luna', '-c',
               'model_reasoning_effort="low"', '--ephemeral', '--ignore-user-config',
               '--skip-git-repo-check', '--dangerously-bypass-approvals-and-sandbox',
               '--json', '--image', '/run/job/image.png', '--output-last-message',
               '/run/job/final.txt', 'Read the image. Return only the two tokens after VISUAL PROBE. Do not use tools.']
    client = docker.from_env()
    container = None
    started = time.monotonic()
    report = {'run_id': run, 'model': 'gpt-5.6-luna', 'reasoning': 'low', 'passed': False}
    try:
        container = client.containers.create(
            'eisledger-agent:local', entrypoint=command, network='eisledger-agent-egress',
            read_only=True, cap_drop=['ALL'], security_opt=['no-new-privileges:true'],
            mem_limit='1g', pids_limit=256, tmpfs={'/tmp': 'rw,noexec,nosuid,size=64m'},
            environment={'CODEX_HOME': '/run/codex'},
            volumes={str(destination): {'bind': '/run/job', 'mode': 'rw'},
                     '/srv/eisledger-test/codex': {'bind': '/run/codex', 'mode': 'rw'}})
        container.start()
        result = container.wait(timeout=180)
        (destination / 'events.private.log').write_bytes(container.logs())
        assert result['StatusCode'] == 0, 'Model probe failed; inspect private logs'
        report['passed'] = (destination / 'final.txt').read_text().strip() == 'BLUE 7391'
        assert report['passed'], 'Image fact mismatch'
    finally:
        if container is not None:
            container.remove(force=True)
        client.close()
        report['elapsed_seconds'] = round(time.monotonic() - started, 3)
        (destination / 'report.json').write_text(json.dumps(report, indent=2))
        print(json.dumps(report))
        print('Evidence: ' + str(destination / 'report.json'))


if __name__ == '__main__':
    main()
