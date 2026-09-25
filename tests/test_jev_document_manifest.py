import io
import json
from PIL import Image
from pathlib import Path
import subprocess

import pytest

from eisledger.document_extract import prepare_document_inputs
from eisledger.service import EisledgerService
from eisledger.vault import VaultProjectionBuilder
from test_document_extract import FakeDocumentTools, attachment
from test_service import settings

ROOT = Path(__file__).resolve().parents[1]
BRIDGE = """
import {Registry} from './packages/workflow-runtime/index.mjs';
import {runManifestIntake} from './experiments/jev/workflows/document_manifest.mjs';
const [jobPath, workspace] = process.argv.slice(1);
const registry = new Registry({path:workspace+'/internal/workflows/registry.sqlite',tenantId:'manifest-test',ledgerId:'fake',companyId:1});
let calls=0;
try {
 const results=await runManifestIntake({registry,jobPath,workspace,company:{name:'Example SARL'},ask:async packet=>{
  calls++;
  if(!packet.state.source.text.includes('Invoice 2026-001')) throw Error('Extraction text did not reach Jev');
  const choices={kind:'invoice',companyRole:'buyer',documentDate:'NONE',accountingPeriod:'NONE',periodBasis:'NONE',category:'purchase_invoices',scope:'tenant',completeness:'single'};
  return {answers:Object.fromEntries(Object.entries(packet.questions).map(([name,q])=>[name,{
   choice:choices[name],confidence:.99,probabilities:Object.fromEntries(Object.keys(q.criteria).map(k=>[k,k===choices[name]?1:0]))
  }]))};
 }});
 console.log(JSON.stringify({calls,results}));
}finally{registry.close();}
"""


def run(job_path, workspace, check=True):
    return subprocess.run(
        ['node', '--experimental-sqlite', '--input-type=module', '-e', BRIDGE,
         str(job_path), str(workspace)], cwd=ROOT, check=check, capture_output=True, text=True,
    )


def prepared(tmp_path, image=False):
    workspace = tmp_path / 'tenants/manifest-test/workspace'
    job_dir = tmp_path / 'jobs/job-1'
    job_dir.mkdir(parents=True)
    png_buffer, jpeg_buffer = io.BytesIO(), io.BytesIO()
    image_fixture = Image.new('RGB', (20, 20), 'white')
    image_fixture.save(png_buffer, format='PNG')
    image_fixture.save(jpeg_buffer, format='JPEG')
    png, jpeg = png_buffer.getvalue(), jpeg_buffer.getvalue()
    content = jpeg if image == 'jpeg' else png if image else b'%PDF-1.7\nfixture'
    filename = 'scan.jpg' if image == 'jpeg' else 'scan.png' if image else 'invoice.pdf'
    item = attachment(workspace, content, filename)
    payload = {'id': 'job-1', 'tenant': {'id': 'manifest-test'},
               'message': {'external_message_id': '<manifest-test@example.invalid>', 'attachments': [item]}}
    job_path = job_dir / 'job.json'
    job_path.write_text(json.dumps(payload))
    manifest = prepare_document_inputs(payload, workspace, job_dir, runner=FakeDocumentTools(pages=2)).manifest_path
    return workspace, job_path, manifest


@pytest.mark.parametrize('image', [False, True, 'jpeg'])
def test_real_extraction_manifest_drives_intake_and_vault(tmp_path, image):
    workspace, job_path, manifest = prepared(tmp_path, image)
    first = json.loads(run(job_path, workspace).stdout)
    assert first['calls'] == 2
    result = first['results'][0]
    provenance = result['evidence'][0]['provenance']
    assert provenance['textKind'] == ('ocr' if image else 'embedded')
    context = provenance['extractionContext']
    assert len(context['images']) == (1 if image else 2)
    assert len(context['ocr']) == (1 if image else 2)
    assert context['visualReviewStatus'] == 'not_reviewed'
    assert all(page['sha256'] and page['text'] for page in context['ocr'])
    nodes = {node['id']: node for node in result['nodes']}
    assert nodes['readiness']['reason'] == 'fiscal_period_resolution_required'
    service = EisledgerService(settings(tmp_path))
    service.workspaces.prepare_vault_view('manifest-test')
    documents, _ = VaultProjectionBuilder(service.settings, service.store)._documents({'id': 'manifest-test'})
    assert len(documents) == 1
    assert documents[0]['category'] == 'purchase_invoices'
    second = json.loads(run(job_path, workspace).stdout)
    assert second['results'][0]['evidence'][0]['id'] == result['evidence'][0]['id']
    assert second['results'][0]['nodes'][0]['output'] == result['nodes'][0]['output']


@pytest.mark.parametrize('mutation', ['hash', 'outside', 'tenant', 'missing'])
def test_invalid_manifest_binding_is_rejected_before_inference(tmp_path, mutation):
    workspace, job_path, manifest = prepared(tmp_path)
    data = json.loads(manifest.read_text())
    if mutation == 'hash':
        data['attachments'][0]['sha256'] = 'a' * 64
    elif mutation == 'outside':
        data['attachments'][0]['embedded_text_path'] = str(job_path)
    elif mutation == 'missing':
        data['attachments'] = []
    else:
        job = json.loads(job_path.read_text())
        job['tenant']['id'] = 'another-tenant'
        job_path.write_text(json.dumps(job))
    manifest.write_text(json.dumps(data))
    result = run(job_path, workspace, check=False)
    assert result.returncode != 0
    assert not (workspace / 'archive').exists()


def test_container_paths_are_mapped_to_same_job_and_warnings_retained(tmp_path):
    workspace, job_path, manifest = prepared(tmp_path)
    data = json.loads(manifest.read_text())
    row = data['attachments'][0]
    row['warnings'].append('Page 2 needs review')
    for key in ['embedded_text_path', 'ocr_text_paths', 'page_images']:
        paths = row[key] if isinstance(row[key], list) else [row[key]]
        mapped = ['/run/job/' + str(Path(path).relative_to(job_path.parent)) for path in paths]
        row[key] = mapped if isinstance(row[key], list) else mapped[0]
    manifest.write_text(json.dumps(data))
    result = json.loads(run(job_path, workspace).stdout)
    assert result['calls'] == 0
    assert result['results'][0]['evidence'][0]['provenance']['warnings'] == ['Page 2 needs review']
    assert next(n for n in result['results'][0]['nodes'] if n['id'] == 'readiness')['reason'] == 'extraction_requires_review'


def test_scanned_pdf_uses_complete_ocr_despite_no_embedded_text_warning(tmp_path):
    workspace, job_path, manifest = prepared(tmp_path)
    data = json.loads(manifest.read_text())
    row = data['attachments'][0]
    row['embedded_text_path'] = None
    row['warnings'] = ['Embedded PDF text was empty or exceeded its limit.']
    manifest.write_text(json.dumps(data))
    result = json.loads(run(job_path, workspace).stdout)
    assert result['calls'] == 2
    provenance = result['results'][0]['evidence'][0]['provenance']
    assert provenance['warnings'] == row['warnings']
    assert provenance['extractionContext']['completeOcrFallback'] is True
    assert next(n for n in result['results'][0]['nodes'] if n['id'] == 'readiness')['reason'] == 'fiscal_period_resolution_required'
