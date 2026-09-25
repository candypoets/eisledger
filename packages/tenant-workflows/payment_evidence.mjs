const rid=v=>Array.isArray(v)?v[0]:v;
const escape=value=>value.replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
const anchor=(text,ref)=>new RegExp(`(?<![\\p{L}\\p{N}./_-])${escape(ref)}(?![\\p{L}\\p{N}./_-])`,'iu').test(text);

// Older PDF imports combined narrative and metadata in payment_ref. Recover
// their labelled reference without treating booking dates or transaction IDs
// as invoice identifiers. New imports retain these fields separately as well.
export function paymentEvidence(line,source=null){
 const raw=line.payment_ref??'';
 const labelled=/(?:\bReference|\bRéférence|\bVerwendungszweck)\s*:\s*([^\n|]+)/iu.exec(raw)?.[1]?.trim()??null;
 return {id:line.id,bookingDate:line.date,amount:line.amount,currency:line.currency_id,
  partner:line.partner_id??null,raw,
  description:source?.description?.value??raw.split(' | ')[0],
  paymentReference:source?.paymentReference?.value??labelled,
  transactionId:source?.transactionId?.value??/\bTransaction\s*:\s*(\S+)/i.exec(raw)?.[1]??null,
  source:source?{quote:source.reference?.quote??source.reference?.value,
   sourceSha256:source.reference?.sourceSha256,documentId:source.documentId}:null};
}
export function paymentReferenceMatches(evidence,reference){
 if(typeof reference!=='string'||!reference.trim()||reference!==reference.trim())return false;
 if(evidence.raw.trim()===reference)return true;
 if(evidence.paymentReference!==null)return anchor(evidence.paymentReference,reference);
 // Numeric/date-shaped identifiers need an explicit invoice label. Never use
 // a bare day, year, amount, card suffix or transaction-ID fragment as an anchor.
 if(/^[\d\s./-]+$/.test(reference)){
  const labelled=/(?:\binvoices?|\bfactures?|\brechnungen?)\s*(?:no\.?|number|n°|nr\.?|#)?\s*[:#]?\s*([^|\n]+)/iu.exec(evidence.description)?.[1];
  return Boolean(labelled&&anchor(labelled,reference));
 }
 const narrative=evidence.description.replace(/\b(?:Transaction|Card ending in|Booking date|Date)\s*:\s*.*$/iu,'');
 return anchor(narrative,reference);
}
export function paymentSources(registry){
 const result=new Map();
 for(const row of registry.all("SELECT content FROM domain_events WHERE kind='bank_statement.imported' ORDER BY rowid")){
  const content=JSON.parse(row.content);
  for(const movement of content.rows??[])if(movement.id&&movement.source)
   result.set(movement.id,{...movement.source,documentId:content.documentId});
 }
 return result;
}
export function plausiblePayment(evidence,line,move,item){
 if((line.amount<0)!==(item.amount_residual<0))return false;
 if(paymentReferenceMatches(evidence,move.ref))return true;
 // An explicitly different payment reference is not overridden by a shared
 // counterparty or a recurring amount.
 if(evidence.paymentReference)return false;
 if(rid(line.partner_id)&&rid(line.partner_id)===rid(move.partner_id))return true;
 const normalize=s=>String(s??'').normalize('NFKD').replace(/\p{M}/gu,'').toLowerCase().replace(/[^\p{L}\p{N}]+/gu,' ').trim();
 const partner=normalize(move.partner_id?.[1]);
 return partner.length>=6&&normalize(evidence.description).includes(partner);
}
