import {constants, lstatSync, mkdirSync, readFileSync, realpathSync, openSync,
  closeSync, fsyncSync, writeFileSync, linkSync, unlinkSync} from 'node:fs';
import {dirname, join, resolve, sep} from 'node:path';
import {randomUUID, createHash} from 'node:crypto';
const digest = value => createHash('sha256').update(value).digest('hex');
import {json} from '../workflow-runtime/registry.mjs';

// File I/O only: the caller supplies the already-decided archive destination.
// Called only by the tenant job owner. The host must subsequently apply the
// existing WorkspaceManager.prepare_vault_view ownership boundary and refresh.
export function documentArchive(workspace) {
  const root = realpathSync(workspace);
  function path(relative, createParents = false) {
    if (typeof relative !== 'string' || relative.includes('\\') || relative.split('/').some(p => !p || p === '.' || p === '..'))
      throw Error('Invalid workspace-relative path');
    const absolute = resolve(root, relative);
    if (!absolute.startsWith(root + sep)) throw Error('Path escapes workspace');
    let current = root;
    const parts = relative.split('/');
    for (let i = 0; i < parts.length; i++) {
      current = join(current, parts[i]);
      let stat;
      try { stat = lstatSync(current); }
      catch (error) {
        if (error.code !== 'ENOENT') throw error;
        if (i < parts.length - 1 && createParents) { mkdirSync(current, {mode: 0o700}); stat = lstatSync(current); }
        else if (i === parts.length - 1) return absolute;
        else throw error;
      }
      if (stat.isSymbolicLink() || (i < parts.length - 1 ? !stat.isDirectory() : !stat.isFile()))
        throw Error('Unsafe workspace path');
    }
    return absolute;
  }
  function bytes(relative, expected) {
    const target = path(relative);
    const fd = openSync(target, constants.O_RDONLY | constants.O_NOFOLLOW);
    try {
      const content = readFileSync(fd);
      if (expected !== undefined && digest(content) !== expected) throw Error('Source or archive checksum mismatch');
      return content;
    } finally { closeSync(fd); }
  }
  function verifySource({sourcePath, sourceHash}) {
    if (typeof sourcePath !== 'string' || !sourcePath.startsWith('inbox/')) throw Error('Source must be in preserved inbox');
    const content = bytes(sourcePath, sourceHash);
    return {sha256: sourceHash, size: content.length};
  }
  // Atomic exact-byte copy. Existing destinations are verified, never overwritten.
  function writeOnce(relative, content) {
    const target = path(relative, true);
    let exists = true;
    try { lstatSync(target); } catch (error) { if (error.code !== 'ENOENT') throw error; exists = false; }
    if (exists) { bytes(relative, digest(content)); return; }
    const temporary = join(dirname(target), `.${randomUUID()}.tmp`);
    try {
      writeFileSync(temporary, content, {flag: 'wx', mode: 0o600, flush: true});
      try { linkSync(temporary, target); }
      catch (error) { if (error.code !== 'EEXIST') throw error; }
      bytes(relative, digest(content));
    } finally { try { unlinkSync(temporary); } catch (error) { if (error.code !== 'ENOENT') throw error; } }
    const fd = openSync(dirname(target), constants.O_RDONLY);
    try { fsyncSync(fd); } finally { closeSync(fd); }
  }
  function copy({documentId, sourcePath, sourceHash, archivePath}) {
    if (typeof documentId !== 'string' || !/^[a-zA-Z0-9_-]+$/.test(documentId)) throw Error('Stable document identity required');
    if (typeof archivePath !== 'string' || !archivePath.startsWith('archive/')) throw Error('Destination must be in archive');
    verifySource({sourcePath, sourceHash});
    // Pin the chosen destination so retries cannot publish the same occurrence
    // elsewhere after a changed decision or a lost response. Private metadata only.
    const intent = `internal/evidence/publications/${documentId}.json`;
    let pinned;
    try { pinned = JSON.parse(bytes(intent).toString('utf8')); }
    catch (error) { if (error.code !== 'ENOENT') throw error; }
    if (pinned) {
      if (pinned.documentId !== documentId || pinned.sourcePath !== sourcePath || pinned.sourceHash !== sourceHash ||
          typeof pinned.archivePath !== 'string' || !pinned.archivePath.startsWith('archive/'))
        throw Error('Archive publication source identity mismatch');
      // A new immutable classification changes logical metadata, not the
      // original's storage identity. Recover the first exact-byte publication.
      archivePath = pinned.archivePath;
    } else writeOnce(intent, Buffer.from(json({documentId, sourcePath, sourceHash, archivePath}) + '\n'));
    const content = bytes(sourcePath, sourceHash);
    writeOnce(archivePath, content);
    return {path: archivePath, sha256: sourceHash};
  }
  return {verifySource, copy, publishText(relative,text){const content=Buffer.from(text);writeOnce(relative,content);return {path:relative,sha256:digest(content),size:content.length};}};
}
