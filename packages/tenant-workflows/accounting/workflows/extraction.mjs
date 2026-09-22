import {extract,hash} from '../mapping/packet.mjs';
export const VERSION='source-spans/v5';
const words={zero:'0',one:'1',two:'2',three:'3',four:'4',five:'5',six:'6',seven:'7',eight:'8',nine:'9',ten:'10',un:'1',une:'1',deux:'2',trois:'3',quatre:'4',cinq:'5',sept:'7',huit:'8',neuf:'9',dix:'10',eins:'1',eine:'1',ein:'1',zwei:'2',drei:'3',vier:'4',fünf:'5',sechs:'6',sieben:'7',acht:'8',neun:'9',zehn:'10'};
export function numeralLiteral(value){return /^\d+(?:\.\d+)?$/.test(value)?value:words[value.toLowerCase()]??null;}
// Preserve the frozen payroll extractor. New domains use span-addressed keys so
// adding a candidate never shifts another candidate's identity.
export function extractSpans(doc){
 const spans=extract(doc),text=doc.text;
 // Keep formatted numbers whole. The legacy extractor must not offer the
 // fragments of 50,000.00 or 1.750,00 as independent monetary candidates.
 const compound=[...text.matchAll(/\b\d+(?:(?:[.,]|[ \u00a0\u202f])\d+)+\b/g)].map(m=>({start:Buffer.byteLength(text.slice(0,m.index)),end:Buffer.byteLength(text.slice(0,m.index+m[0].length)),index:m.index,text:m[0]}));
 for(const span of spans)if(compound.some(c=>span.startByte>=c.start&&span.endByte<=c.end&&(span.startByte!==c.start||span.endByte!==c.end)))span.types=span.types.filter(t=>t!=='number');

 const add=(start,end,type)=>{const startByte=Buffer.byteLength(text.slice(0,start)),endByte=Buffer.byteLength(text.slice(0,end));const old=spans.find(s=>s.startByte===startByte&&s.endByte===endByte);if(old){if(!old.types.includes(type))old.types.push(type);return;}spans.push({doc:doc.id,startByte,endByte,text:text.slice(start,end),types:[type],context:text.slice(Math.max(0,start-32),end+32)});};
 for(const c of compound)add(c.index,c.index+c.text.length,'number');
 for(const m of text.matchAll(/\b[A-Za-z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)+\b/g))add(m.index,m.index+m[0].length,'identifier');
 // Currency and opaque uppercase codes are source literals, not an allowlist.
 // Their meaning is resolved against the source and actual Odoo currencies.
 for(const m of text.matchAll(/\b[A-Z][A-Z0-9]{1,}\b/g))add(m.index,m.index+m[0].length,'identifier');
 for(const m of text.matchAll(/\b\d{4}-\d{1,2}-\d{1,2}\b/g))add(m.index,m.index+m[0].length,'date');
 // Odoo character references are not restricted to numeric/hyphenated tokens.
 // Offer complete labelled values; Jev determines which label/value is the ID.
 for(const m of text.matchAll(/(?:^|\n)[^:\n]+:\s*([^;\n]+)/g)){const start=m.index+m[0].indexOf(m[1]);add(start,start+m[1].length,'phrase');add(start,start+m[1].length,'identifier');}
 for(const m of text.matchAll(/\b[\p{L}]+\b/gu))if(Object.hasOwn(words,m[0].toLowerCase()))add(m.index,m.index+m[0].length,'numeral_word');
 const bytes=Buffer.from(text);
 return spans.map(s=>{
  const before=Array.from(bytes.subarray(0,s.startByte).toString()).at(-1)??'',after=Array.from(bytes.subarray(s.endByte).toString())[0]??'';
  const insideWord=(/\p{L}/u.test(before)&&/^\p{L}/u.test(s.text))||(/\p{L}$/u.test(s.text)&&/\p{L}/u.test(after));
  return {...s,types:insideWord?s.types.filter(t=>t!=='phrase'):s.types,id:`s_${hash([doc.textSha256,s.startByte,s.endByte]).slice(0,24)}`};
 }).filter(s=>s.types.length);
}

