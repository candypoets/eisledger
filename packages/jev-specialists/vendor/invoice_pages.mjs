import {readFileSync,realpathSync,lstatSync,copyFileSync} from 'node:fs';
import {resolve,relative,sep,join,extname} from 'node:path';
import {createHash} from 'node:crypto';

// Paths are supplied by the trusted extraction manifest, never model output.
// Copy the verified bytes into the invocation directory to bind the exact
// attachments to the page hashes persisted with the interpretation.
export function prepareInvoicePages(document,directory){
 const extraction=document.extraction;
 if(!extraction?.images?.length)return [];
 if(!Number.isInteger(extraction.pageCount)||extraction.pageCount!==extraction.images.length)
  throw Error('Invoice image coverage does not match source page count');
 const root=realpathSync(extraction.imageRoot??extraction.jobDirectory);
 return extraction.images.map((artifact,index)=>{
  const file=resolve(root,artifact.path),rel=relative(root,file);
  if(!rel||rel==='..'||rel.startsWith('..'+sep))throw Error('Invoice image escapes extraction directory');
  let current=root;
  for(const part of rel.split(sep)){current=join(current,part);if(lstatSync(current).isSymbolicLink())throw Error('Symlinked invoice image');}
  if(!lstatSync(file).isFile())throw Error('Invoice image is not a regular file');
  const bytes=readFileSync(file);
  if(bytes.length>8*1024*1024||bytes.length!==artifact.size||createHash('sha256').update(bytes).digest('hex')!==artifact.sha256)
   throw Error('Invoice image integrity mismatch');
  const target=join(directory,`page-${index+1}${extname(file)}`);
  copyFileSync(file,target);
  return {page:index+1,sha256:artifact.sha256,path:target};
 });
}
