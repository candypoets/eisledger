// Read-only import of one explicitly nominated, retained simulation job.
import { readFileSync, writeFileSync, realpathSync, mkdirSync } from 'node:fs';
import { resolve, relative, isAbsolute, join } from 'node:path';
import { parseArgs } from 'node:util';
import { sha256 } from './core.mjs';

const { values } = parseArgs({ options: {
  'job-dir': { type: 'string' }, workspace: { type: 'string' }, out: { type: 'string' },
} });
if (!values['job-dir'] || !values.workspace || !values.out) {
  throw new Error('Use --job-dir RETAINED_JOB --workspace MATCHING_WORKSPACE --out NEW_DIRECTORY');
}
const jobDir = realpathSync(values['job-dir']);
const workspace = realpathSync(values.workspace);
function contained(root, file) {
  const result = realpathSync(resolve(root, file));
  const rel = relative(root, result);
  if (!rel || rel === '..' || rel.startsWith('../') || isAbsolute(rel)) throw new Error('Source path escapes its evidence root');
  return result;
}
const job = JSON.parse(readFileSync(contained(jobDir, 'job.json'), 'utf8'));
if (job.tenant?.simulation_mode !== true) throw new Error('Only retained simulation jobs are eligible for this lab importer');
if (!/^tnt_[a-f0-9]{20}$/.test(job.tenant.id) || !/^job_[a-f0-9]{20}$/.test(job.id)) throw new Error('Invalid retained job identity');
if (workspace !== realpathSync(join(workspace, '..', '..', job.tenant.id, 'workspace'))) throw new Error('Workspace must match the nominated tenant');
const manifest = JSON.parse(readFileSync(contained(jobDir, 'document-extraction.json'), 'utf8'));
const cases = [{ id: `${job.id}-email`, group: job.id, split: 'unlabeled-replay', task: 'email',
  input: { text: job.message.body, complete: true, sourceKind: 'email' },
  provenance: { jobId: job.id, messageId: job.message.external_message_id }, expected: {} }];
for (const [index, attachment] of job.message.attachments.entries()) {
  const raw = readFileSync(contained(join(workspace, 'inbox'), relative('inbox', attachment.stored_path)));
  if (sha256(raw) !== attachment.sha256 || raw.length !== attachment.size) throw new Error('Preserved attachment digest/size mismatch');
  const record = manifest.attachments[index];
  if (!record || record.sha256 !== attachment.sha256 || record.source_path !== attachment.stored_path) throw new Error('Extraction/source mismatch');
  const sources = [record.embedded_text_path, ...(record.ocr_text_paths ?? [])].filter(Boolean);
  for (const [view, sourcePath] of sources.entries()) {
    // Workers use /run/job; retained host files have the same relative layout.
    const path = contained(jobDir, sourcePath.startsWith('/run/job/') ? sourcePath.slice('/run/job/'.length) : sourcePath);
    if (!relative(jobDir, path).startsWith('document-extraction/')) throw new Error('Unexpected extraction path');
    const text = readFileSync(path, 'utf8');
    const embedded = sourcePath === record.embedded_text_path;
    cases.push({ id: `${job.id}-document-${index + 1}-${view}`, group: attachment.sha256,
      split: 'unlabeled-replay', task: 'document',
      input: { text, complete: record.status === 'processed' && !record.warnings?.length && (embedded || record.page_count === 1),
        sourceKind: embedded ? 'embedded' : 'ocr' },
      provenance: { jobId: job.id, messageId: job.message.external_message_id, filename: attachment.filename,
        sourcePath: attachment.stored_path, sourceSha256: attachment.sha256, extractionPath: sourcePath,
        textSha256: sha256(text), status: record.status, pageCount: record.page_count, warnings: record.warnings },
      expected: {} });
  }
  if (!sources.length) cases.push({ id: `${job.id}-document-${index + 1}-no-text`, group: attachment.sha256,
    split: 'unlabeled-replay', task: 'document', input: { text: '', complete: false, sourceKind: 'text' },
    provenance: { jobId: job.id, filename: attachment.filename, sourceSha256: attachment.sha256,
      status: record.status, warnings: record.warnings }, expected: {} });
}
const out = resolve(values.out);
mkdirSync(out, { mode: 0o700 });
writeFileSync(join(out, 'cases.jsonl'), cases.map(c => JSON.stringify(c)).join('\n') + '\n', { flag: 'wx', mode: 0o600, flush: true });
writeFileSync(join(out, 'snapshot.json'), JSON.stringify({ jobId: job.id, simulationMode: true,
  cases: cases.length, sourceJobSha256: sha256(readFileSync(join(jobDir, 'job.json'))),
  sourceManifestSha256: sha256(readFileSync(join(jobDir, 'document-extraction.json'))),
  note: 'Unlabeled source replay. Assign independent labels before measuring accuracy. Model outputs are not labels. OCR and embedded views share one document group.' }, null, 2) + '\n', { flag: 'wx', mode: 0o600, flush: true });
console.log(JSON.stringify({ out, cases: cases.length }));
