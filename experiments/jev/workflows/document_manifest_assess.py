"""Assess retained real extraction/Jev evidence and actual Vault discovery."""
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import sys

from eisledger.config import Settings
from eisledger.store import Store
from eisledger.vault import VaultProjectionBuilder
from eisledger.workspace import WorkspaceManager


def assess(output):
    output = Path(output).resolve()
    config = json.loads((output / 'runner.json').read_text())
    workspace = Path(config['workspace'])
    audits = list((workspace / 'internal/jev').glob('manifest-*'))
    assert len(audits) == 1, 'Assess one frozen run at a time'
    audit = audits[0]
    result = json.loads((audit / 'result.json').read_text())
    manifest = json.loads((Path(config['jobPath']).parent / 'document-extraction.json').read_text())
    assert len(result['results']) == 4
    assert result['budget']['calls'] == 4, 'Every source must reach real Jev'
    assert len(list(audit.glob('*-response.json'))) == 4
    for row in manifest['attachments']:
        assert row['status'] == 'processed'
        assert len(row['page_images']) == len(row['ocr_text_paths']) == 1
        text = Path(row['ocr_text_paths'][0]).read_text()
        assert 'BANK STATEMENT' in text and 'Example SARL' in text

    # Real workspace discovery; no ledger read is needed for source documents.
    settings = replace(Settings.from_env(), data_root=output, host_data_root=output,
                       odoo_provisioner='mock', workspace_uid=None, workspace_gid=None,
                       vault_reader_gid=None, vault_public_root=output / 'vault')
    store = Store(settings.database_path)
    WorkspaceManager(output, output).prepare_vault_view(config['identity']['tenantId'])
    documents, downloads = VaultProjectionBuilder(settings, store)._documents({'id': config['identity']['tenantId']})
    assert len(documents) == 4
    discovered = {entry['path']: entry for entry in downloads.values()}
    summary = []
    for case in result['results']:
        nodes = {node['id']: node for node in case['nodes']}
        source = case['evidence'][0]
        assert nodes['classify']['status'] == nodes['archive']['status'] == 'completed'
        assert nodes['classify']['output']['suggestedCategory'] == 'bank_statements'
        archived = nodes['archive']['output']
        assert archived['path'] in discovered
        original = workspace / source['provenance']['sourcePath']
        assert hashlib.sha256(original.read_bytes()).hexdigest() == archived['sha256']
        assert original.read_bytes() == (workspace / archived['path']).read_bytes()
        assert discovered[archived['path']]['sha256'] == archived['sha256']
        summary.append({'source': original.name, 'textKind': source['provenance']['textKind'],
                        'suggestedCategory': nodes['classify']['output']['suggestedCategory'],
                        'readiness': nodes['readiness']['status'], 'reason': nodes['readiness']['reason'],
                        'archivePath': archived['path']})
    report = {'checks': 'passed', 'realOcrSources': 4, 'realJevCalls': 4,
              'vaultDocuments': len(documents), 'documents': summary, 'budget': result['budget']}
    (output / 'assessment.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    assess(sys.argv[1])
