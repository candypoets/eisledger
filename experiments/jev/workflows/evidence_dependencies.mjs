import {hash} from '../mapping/packet.mjs';

// A serializable, tenant-scoped queue. Signatures include extraction and routing
// revisions: the same PDF can gain useful text or a corrected evidence role.
export class EvidenceDependencies {
 constructor({tenant,entries=[]}){
  if(!tenant)throw Error('Tenant required');
  this.tenant=tenant;this.entries=new Map(entries.map(e=>[e.key,structuredClone(e)]));
  if(entries.some(e=>e.tenant!==tenant))throw Error('Dependency tenant mismatch');
 }
 signature(evidence){
  if(evidence.some(e=>e.tenant!==this.tenant))throw Error('Evidence tenant mismatch');
  return hash([...new Set(evidence.map(e=>JSON.stringify([e.sourceSha256,e.textSha256,e.kind])))].sort());
 }
 watch(key,evidence){
  const signature=this.signature(evidence);
  if(!this.entries.has(key))this.entries.set(key,{key,tenant:this.tenant,status:'pending',attempted:[signature]});
 }
 claim(key,evidence){
  const signature=this.signature(evidence),entry=this.entries.get(key);
  if(!entry||entry.status!=='pending'||entry.attempted.includes(signature))return false;
  entry.attempted.push(signature);entry.status='running';return true;
 }
 finish(key,resolved,review=false){
  const entry=this.entries.get(key);if(entry?.status!=='running')throw Error('Dependency not running');
  entry.status=review?'needs_review':resolved?'resolved':'pending';
 }
 snapshot(){return [...this.entries.values()].map(e=>structuredClone(e));}
}
