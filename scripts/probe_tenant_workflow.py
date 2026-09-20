"""Explicit live-model probe of the Python tenant runner, using synthetic sources.

Uses real extraction executables, real Jev, and one real Codex correspondent.
No mailbox or Odoo operations. Supply the retained synthetic live-probe source
directory from document_manifest_live.py, not a client workspace.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile

from eisledger.agent_runner import run_job


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sources', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--ocr-root', type=Path)
    parser.add_argument('--live', action='store_true', required=True)
    parser.add_argument('--docker-image')
    parser.add_argument('--codex-home', type=Path, default=Path('/srv/eisledger/codex'))
    parser.add_argument('--typesafe-key-file', type=Path, default=Path('/root/.config/eisledger-lab/typesafe.key'))
    args = parser.parse_args()
    output = args.out.resolve()
    output.mkdir(mode=0o700)
    if args.ocr_root:
        ocr = args.ocr_root.resolve()
        os.environ['PATH'] = str(ocr / 'usr/bin') + os.pathsep + os.environ['PATH']
        os.environ['LD_LIBRARY_PATH'] = str(ocr / 'usr/lib/x86_64-linux-gnu')
        os.environ['TESSDATA_PREFIX'] = str(ocr / 'usr/share/tesseract-ocr/5/tessdata')
        os.environ['OMP_THREAD_LIMIT'] = '1'
    os.environ.pop('EISLEDGER_ODOO_SECRET', None)
    os.environ.pop('EISLEDGER_WORKSPACE', None)
    workspace = output / 'workspace'
    inbox = workspace / 'inbox/message'
    inbox.mkdir(parents=True)
    (workspace / 'company').mkdir()
    (workspace / 'company/profile.json').write_text(json.dumps({'legal_name': 'Example SARL', 'rcs_number': 'B123456'}))
    attachments = []
    for name in ('embedded.pdf', 'scan.jpg', 'scan.png', 'scanned.pdf'):
        source = args.sources / name
        destination = inbox / name
        shutil.copyfile(source, destination)
        content = destination.read_bytes()
        attachments.append({'filename': name, 'stored_path': str(destination.relative_to(workspace)),
                            'sha256': hashlib.sha256(content).hexdigest(), 'size': len(content),
                            'content_type': {'.pdf': 'application/pdf', '.png': 'image/png', '.jpg': 'image/jpeg'}[source.suffix]})
    job_dir = output / 'job'
    job_dir.mkdir()
    job = {'id': 'job_real_architecture_probe', 'workspace': str(workspace),
           'tenant': {'id': 'synthetic-architecture', 'odoo_database': 'synthetic-no-odoo', 'odoo_provisioner': 'mock'},
           'message': {'external_message_id': '<architecture-probe@synthetic.invalid>',
                       'subject': 'September bank documents',
                       'body': 'Hello, here are the bank statement and image copies for Example SARL. Please let me know what is still needed.',
                       'attachments': attachments}}
    job_path = job_dir / 'job.json'
    job_path.write_text(json.dumps(job, indent=2))
    if args.docker_image:
        from eisledger.runtime import DockerAgentRuntime
        # Dedicated disposable secret mount, outside retained tenant evidence.
        # Never mount root's normal Codex profile into a worker.
        if args.codex_home.resolve() == Path('/root/.codex'):
            raise ValueError('Use the dedicated Eisledger Codex profile')
        with tempfile.TemporaryDirectory(prefix='eisledger-probe-secret-') as private:
            key = Path(private) / 'typesafe.key'
            shutil.copyfile(args.typesafe_key_file, key)
            key.chmod(0o400)
            os.chown(key, 10001, 10001)
            for path in [output, *output.rglob('*')]:
                os.chown(path, 10001, 10001)
            runtime = DockerAgentRuntime(args.docker_image, 'jev', 'bridge', None, 1800,
                                         args.codex_home, args.codex_home, key)
            result = runtime.run(job_path, job_dir, workspace)
    else:
        result = run_job(job_path, engine='jev')
    assert result['summary']['agent_runtime'] == 'jev-state-machine'
    assert result['summary']['odoo_records'] == []
    assert (job_dir / 'correspondence/reply.json').is_file()
    authored = json.loads((job_dir / 'correspondence/reply.json').read_text())
    assert authored['outcome'] == 'drafted'
    events = [json.loads(line) for line in (job_dir / 'correspondence/events.jsonl').read_text().splitlines() if line.strip()]
    assert not any(event.get('item', {}).get('type') in {'command_execution', 'mcp_tool_call'} for event in events), 'Correspondence must use the supplied snapshot without tools'
    workflow = json.loads((job_dir / 'workflow-result.json').read_text())
    assert workflow['snapshot']['tenantId'] == job['tenant']['id']
    assert len(workflow['snapshot']['archived']) == 4
    assert workflow['budget']['calls'] == 5  # Routing + four documents.
    print(json.dumps({'output': str(output), 'stateMachineCases': len(workflow['snapshot']['cases']),
                      'jevCalls': workflow['budget']['calls'], 'reply': result['reply'],
                      'status': result['status'], 'accountingWrites': 0}, indent=2))


if __name__ == '__main__':
    main()
