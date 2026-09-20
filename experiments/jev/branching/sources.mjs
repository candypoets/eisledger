import {readFileSync,mkdirSync,copyFileSync} from 'node:fs';import {resolve,dirname} from 'node:path';import {hash} from '../mapping/packet.mjs';
export function materializeSources(documents,{sourceWorkspace,targetWorkspace,audit}){
 const sourceRoot=resolve(sourceWorkspace),targetRoot=resolve(targetWorkspace);
 if(sourceRoot===targetRoot)throw Error('Separate source and disposable workspaces required');
 for(const doc of documents){const source=resolve(sourceRoot,doc.sourcePath),destination=resolve(targetRoot,doc.sourcePath);
  if(!source.startsWith(sourceRoot+'/inbox/')||!destination.startsWith(targetRoot+'/inbox/'))throw Error('Source path outside inbox');
  const data=readFileSync(source);if(hash(data)!==doc.sourceSha256)throw Error('Original source hash mismatch');mkdirSync(dirname(destination),{recursive:true,mode:0o700});copyFileSync(source,destination);if(hash(readFileSync(destination))!==doc.sourceSha256)throw Error('Source copy hash mismatch');audit.append({event:'source_materialized',path:doc.sourcePath,sha256:doc.sourceSha256});
 }
}
