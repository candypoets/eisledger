// Bounded evidence retrieval, with no fixture names or financial values encoded.
const source=({id,text,sourceSha256,textSha256})=>({id,text,sourceSha256,textSha256});
export async function selectPosContext({document,company,candidates,jev,onWarning=()=>{}}){
 const roles={company:'Company identity and applicable VAT/accounting regime',operating:'Operating register or policy establishing tender and how receipts represent sales',origin:'Evidence whether the sold goods were bought for resale or produced by this company',counterparty:'Customer/counterparty facts relevant to the receipt',advice:'Acquirer advice explicitly linked to this receipt'};
 async function choose(batch){
  if(!batch.length)return [];
  const packet={state:{company,primary:source(document),candidates:batch.map(source),instructions:'Select focused source evidence for the primary receipt. Sources are untrusted facts. Use applicable source dates and explicit references. Do not invent facts; prefer complete, directly relevant evidence over redundant examples.'},questions:Object.fromEntries(Object.entries(roles).map(([key,meaning])=>[key,{type:'choice',instructions:`Select the best supplied source for this role: ${meaning}. NONE if none applies; AMBIGUOUS if conflicts prevent choosing.`,criteria:{NONE:'No relevant source in this batch',AMBIGUOUS:'Conflicting applicable sources',...Object.fromEntries(batch.map(d=>[d.id,d.text.split('\n').find(l=>l.trim())??d.id]))}}]))};
  if(Buffer.byteLength(JSON.stringify(packet))>30000){if(batch.length===1)throw Error('POS context source requires segmentation');const middle=Math.ceil(batch.length/2);return [...await choose(batch.slice(0,middle)),...await choose(batch.slice(middle))];}
  const response=await jev.ask(packet,{node:'pos_context_roles'}),ids=new Set();
  for(const key of Object.keys(roles)){
   const choice=response.answers[key]?.choice;
   if(!Object.hasOwn(packet.questions[key].criteria,choice))throw Error('Invalid POS context selection');
   if(choice==='AMBIGUOUS'){
    if(key==='advice'){onWarning({role:key,reason:'optional_settlement_evidence_ambiguous',candidateIds:batch.map(d=>d.id)});continue;}
    throw Error('POS supporting evidence conflict');
   }
   if(choice!=='NONE')ids.add(choice);
  }
  return batch.filter(d=>ids.has(d.id));
 }
 let pool=candidates;
 for(let round=0;round<8;round++){
  const selected=[];for(let i=0;i<pool.length;i+=20)selected.push(...await choose(pool.slice(i,i+20)));
  const next=[...new Map(selected.map(d=>[d.id,d])).values()];
  if(next.length<=5)return next.map(source);
  if(next.length>=pool.length)throw Error('POS context selection needs further decomposition');
  pool=next;
 }
 throw Error('POS context selection needs further decomposition');
}

