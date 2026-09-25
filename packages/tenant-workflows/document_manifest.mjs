import {readFileSync, realpathSync, lstatSync, mkdirSync, copyFileSync} from 'node:fs';
import {dirname, join, relative, resolve, sep, extname} from 'node:path';
import {upsertEvent, runEventLoop} from '../workflow-runtime/index.mjs';
import {registerDocument, digest} from './document_intake.mjs';
import {documentArchive} from './document_archive.mjs';
import {eventCatalog} from './event_catalog.mjs';
import {currentCase} from './correspondence.mjs';

function contained(root, supplied) {
  const base = realpathSync(root), file = resolve(base, supplied);
  const rel = relative(base, file);
  if (!rel || rel.startsWith('..' + sep) || rel === '..' || resolve(base, rel) !== file)
    throw Error('Extraction path escapes its root');
  let current = base;
  for (const part of rel.split(sep)) {
    current = join(current, part);
    if (lstatSync(current).isSymbolicLink()) throw Error('Symlinked evidence path');
  }
  if (!lstatSync(current).isFile()) throw Error('Evidence must be a regular file');
  return current;
}

// Only the trusted wrapper's manifest beside job.json is accepted. Never load a
// manifest or paths nominated in an email. Container /run/job paths are mapped
// only into this same job's document-extraction directory.
export function documentsFromManifest({job, jobDirectory, workspace}) {
  const manifestPath = contained(jobDirectory, 'document-extraction.json');
  const manifestBytes = readFileSync(manifestPath);
  const manifest = JSON.parse(manifestBytes);
  const attachments = job.message?.attachments;
  if (typeof job.id !== 'string' || !job.id || manifest.version !== 2 || !Array.isArray(manifest.attachments) || !Array.isArray(attachments) ||
      !job.message.external_message_id || manifest.attachments.length !== attachments.length)
    throw Error('Extraction manifest does not match the inbound job');
  const seen = new Set();
  return attachments.map(attachment => {
    const matches = manifest.attachments.filter(row => row.source_path === attachment.stored_path);
    if (seen.has(attachment.stored_path) || matches.length !== 1) throw Error('Duplicate or missing manifest source');
    seen.add(attachment.stored_path);
    const row = matches[0];
    if (!attachment.stored_path.startsWith('inbox/') || row.sha256 !== attachment.sha256)
      throw Error('Manifest source identity mismatch');
    const source = readFileSync(contained(workspace, attachment.stored_path));
    if (source.length !== attachment.size || digest(source) !== attachment.sha256)
      throw Error('Preserved original does not match inbound metadata');
    if (!Array.isArray(row.warnings) || !Array.isArray(row.ocr_text_paths) || !Array.isArray(row.page_images))
      throw Error('Incomplete extraction provenance');
    const warnings = [...row.warnings];
    function artifact(supplied, kind) {
      let mapped = supplied;
      if (typeof mapped !== 'string') throw Error('Invalid extraction artifact path');
      if (mapped.startsWith('/run/job/document-extraction/')) mapped = join(jobDirectory, mapped.slice('/run/job/'.length));
      // All text and images must be products of this job's extraction directory.
      const file = contained(join(jobDirectory, 'document-extraction'), mapped);
      const bytes = readFileSync(file);
      if (bytes.length > (kind === 'image' ? 8 : 4) * 1024 * 1024) throw Error('Extraction artifact exceeds limit');
      const result = {path: relative(jobDirectory, file), sha256: digest(bytes), size: bytes.length};
      if (kind !== 'image') result.text = new TextDecoder('utf-8', {fatal: true}).decode(bytes);
      return result;
    }
    const embedded = row.embedded_text_path ? artifact(row.embedded_text_path, 'text') : null;
    const ocr = row.ocr_text_paths.map(path => artifact(path, 'text'));
    const images = row.page_images.map(path => artifact(path, 'image'));
    // Retry runs must retain their original pages after the job mount changes.
    const pageRoot = join(workspace, 'internal', 'evidence', 'document-pages', attachment.sha256);
    mkdirSync(pageRoot, {recursive: true, mode: 0o700});
    const durableImages = images.map((image, index) => {
      const name = `page-${index + 1}-${image.sha256}${extname(image.path)}`;
      copyFileSync(join(jobDirectory, image.path), join(pageRoot, name));
      return {...image, path: relative(workspace, join(pageRoot, name))};
    });
    if (row.status === 'processed' && (!Number.isInteger(row.page_count) || images.length !== row.page_count))
      warnings.push('Prepared image coverage does not match page count.');
    const hasEmbedded = Boolean(embedded?.text.trim());
    if (!hasEmbedded && row.status === 'processed' && ocr.length !== row.page_count)
      warnings.push('OCR text does not cover every source page.');
    // Retain both complete text views in the immutable provenance. Classification
    // prefers embedded text; OCR pages keep explicit boundaries and original order.
    const text = hasEmbedded ? embedded.text : ocr.map((page, i) => `[OCR page ${i + 1}]\n${page.text}`).join('\n\n');
    return {messageId: job.message.external_message_id, sourcePath: attachment.stored_path,
      sourceHash: attachment.sha256, text, status: row.status, warnings,
      textKind: hasEmbedded ? 'embedded' : 'ocr', engine: 'eisledger.document_extract.manifest-v2',
      extractionContext: {manifestSha256: digest(manifestBytes), manifestPath,
        jobDirectory: resolve(jobDirectory), jobId: job.id,
        pageCount: row.page_count, detectedContentType: row.detected_content_type,
        visualReviewStatus: row.visual_review_status,
        completeOcrFallback: !hasEmbedded && row.status === 'processed' &&
          Number.isInteger(row.page_count) && row.page_count > 0 &&
          images.length === row.page_count && ocr.length === row.page_count && ocr.every(page => page.text.trim()),
        embedded, ocr, images:durableImages, imageRoot:resolve(workspace)}};
  });
}

export async function runManifestIntake({registry, jobPath, workspace, company, ask}) {
  const job = JSON.parse(readFileSync(jobPath, 'utf8'));
  if (job.tenant?.id !== registry.identity.tenantId) throw Error('Job and registry tenant mismatch');
  const documents = documentsFromManifest({job, workspace, jobDirectory: dirname(resolve(jobPath))});
  const archive = documentArchive(workspace);
  // Hold one tenant registry lease across registration and execution. The host
  // orchestrator retains its existing job exclusivity against legacy jobs too.
  // This standalone intake classifies and archives only; accounting admission
  // stays with the tenant job engine.
  return registry.withJob(async () => {
    const actor = `document-intake:${job.id}`;
    const caseIds = [];
    for (const document of documents) {
      const caseId = registerDocument(registry, {...document, company});
      caseIds.push(caseId);
      const extraction = registry.evidence(caseId).find(e => e.role === 'document');
      upsertEvent(registry, {id: `${caseId}:${extraction?.id ?? 'none'}`, kind: 'document.received', caseId,
        content: {documentId: caseId.slice('document:'.length), extractionId: extraction?.id ?? null}},
        {actor, catalog: eventCatalog});
    }
    await runEventLoop(registry, eventCatalog, {actor,
      services: {ask, archive, workspace, rpc: null, admitAccounting: false}});
    return caseIds.map(caseId => ({
      case: registry.case(caseId),
      evidence: registry.evidence(caseId),
      nodes: currentCase(registry, caseId).nodes,
    }));
  });
}
