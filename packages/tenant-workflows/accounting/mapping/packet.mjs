import { createHash } from 'node:crypto';
import { FIELDS, RECORDS, VERSION, COMMIT, POLICY } from './contract.mjs';
export const hash = x => createHash('sha256').update(typeof x === 'string' || Buffer.isBuffer(x) ? x : JSON.stringify(x)).digest('hex');
export const specials = {NONE:'Required input is absent or no valid extraction candidate exists.',AMBIGUOUS:'Conflicting source facts or indistinguishable valid candidates prevent a unique selection.'};
export function extract(doc) {
 const text=doc.text, found=new Map();
 function add(start,end,type) {
  while (/\s/.test(text[start]??'') && start<end) start++;
  while (/\s/.test(text[end-1]??'') && end>start) end--;
  if(end<=start)return;
  const key=`${start}:${end}`; const old=found.get(key);
  if(old){if(!old.types.includes(type))old.types.push(type);return;}
  found.set(key,{doc:doc.id,startByte:Buffer.byteLength(text.slice(0,start)),endByte:Buffer.byteLength(text.slice(0,end)),text:text.slice(start,end),types:[type],context:text.slice(Math.max(0,start-32),Math.min(text.length,end+32))});
 }
 for(const m of text.matchAll(/\d{4}-\d{2}-\d{2}|\b(?:[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+|[A-Z]+\d+[A-Z0-9]*|\d{10,13}|\d+(?:\.\d+)?|EUR)\b/g)) {
  const v=m[0],type=/^\d{4}-\d{2}-\d{2}$/.test(v)?'date':/^\d+(\.\d+)?$/.test(v)?'number':'identifier';
  add(m.index,m.index+v.length,type);if(/^\d{10,13}$/.test(v))add(m.index,m.index+v.length,'identifier');
 }
 // Generic clause, line, label-value and capitalized-name candidates, independent of gold.
 for(const re of [/[^\n]+/g,/[^;\n]+/g,/[^,;\n]+/g,/[^;\n]+?(?=;|\n|$|(?<=\.)\s+(?=[A-Z])|,\s+(?=address|no other employment|not a))/g])
  for(const m of text.matchAll(re))add(m.index,m.index+m[0].length,'phrase');
 for(const m of text.matchAll(/(?:^|[\n;]|\. )([^\n;]+)/g)) {
  const offset=m.index+m[0].indexOf(m[1]);
  for(const part of m[1].split(/,\s+(?=address|no other employment|not a)/)) {const i=text.indexOf(part,offset);add(i,i+part.length,'phrase');}
 }
 for(const m of text.matchAll(/(?:Company|Employee|name|address):\s*([^\n;]+)/g)) {const i=m.index+m[0].indexOf(m[1]);add(i,i+m[1].length,'phrase');}
 for(const m of text.matchAll(/\b[A-Z][a-z]+(?: [A-Z][a-z]+)+/g)) {
  add(m.index,m.index+m[0].length,'phrase');
  const words=m[0].split(' ');let off=m.index;
  for(let i=0;i<words.length-1;i++){add(off,m.index+m[0].length,'phrase');off+=words[i].length+1;}
 }
 return [...found.values()].sort((a,b)=>a.startByte-b.startByte||a.endByte-b.endByte).map((c,i)=>({...c,id:`${doc.id}c${i}`}));
}
export function packet(fixture, metadata) {
 const candidates=fixture.sources.filter(s=>s.primary).flatMap(extract).filter(c=>!fixture.omitCandidate || !(c.doc===fixture.omitCandidate.doc && c.text===fixture.omitCandidate.text));
 const questions={};
 for(const f of FIELDS){const docs=new Set(fixture.sources.filter(d=>d.role===f.role&&d.primary).map(d=>d.id));
  const eligible=candidates.filter(c=>docs.has(c.doc)&&c.types.includes(f.type));
  questions[f.id]={type:'choice',instructions:`${f.meaning}. Target ${f.target}. Source role: ${f.role}. Select exact source occurrence.`,criteria:{...specials,...Object.fromEntries(eligible.map(c=>[c.id,`Source candidate ${c.id}: ${c.text}`]))}};
 }
 for(const r of RECORDS)questions[r.id]={type:'choice',instructions:r.meaning,criteria:{...specials,...(['employee','contract','tax_card'].some(x=>r.id==='record_'+x)?{NEW:'No matching record in the supplied complete pre-operation scoped list; a source-supported record must be created.'}:{}),...Object.fromEntries(fixture.records.filter(c=>c.model===r.model).map(c=>[c.key,`Record candidate ${c.key}: ${c.name ?? c.code ?? c.id}`]))}};
 const state={contract:VERSION,commit:COMMIT,policy:POLICY,tenant:fixture.tenant,recordScope:fixture.recordScope,configuration:fixture.configuration,sources:fixture.sources,candidates,records:fixture.records,installedFields:metadata.fields,evidenceContracts:metadata.evidenceContracts};
 return {request:{state:JSON.stringify(state),questions},candidates,records:fixture.records,contract:VERSION};
}
export function selected(packet, answers, threshold=.8) {
 const out={}, errors=[];
 for(const [key,q] of Object.entries(packet.request.questions)){
  const a=answers?.[key]; const support=a?.probabilities?.[a?.choice]??a?.probability;
  if(!a || !Object.hasOwn(q.criteria,a.choice) || !Number.isFinite(support)){errors.push(`${key}:invalid_answer`);continue;}
  const source=packet.candidates.find(c=>c.id===a.choice);const record=packet.records.find(c=>c.key===a.choice);
  out[key]={choice:a.choice,support,accepted:support>=threshold&&!['NONE','AMBIGUOUS'].includes(a.choice),...(source?{source:{...source,...(()=>{const d=JSON.parse(packet.request.state).sources.find(d=>d.id===source.doc);return {sourceSha256:d.sourceSha256,textSha256:d.textSha256,sourcePath:d.sourcePath};})()},value:source.text}:{}),...(record?{record}: {})};
 }
 return {values:out,errors};
}

