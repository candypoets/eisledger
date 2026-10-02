import {JevDecisionError} from '../branching/jev_core.mjs';
export async function classifyPos({documents,contextDocuments=[],company,jev,save}){
 const source=({id,text,sourceSha256,textSha256})=>({id,text,sourceSha256,textSha256});
 const questions={
  form:{type:'choice',instructions:'Identify this primary document. Do not treat a settlement, summary or refund as an individual new sale.',criteria:{sale:'Individual POS sale receipt',refund:'Refund or reversal',summary:'Aggregate register report',settlement:'Payment processor settlement advice',NONE:'Other or insufficient evidence',AMBIGUOUS:'Conflicting evidence'}},
  tender:{type:'choice',instructions:'Which tender applies to THIS receipt? Use source-specific operating records and linked remittances; generic boilerplate yields to explicit transaction-specific evidence. Do not infer from amount or filename.',criteria:{cash:'Explicit cash tender',card:'Explicit card tender',bank:'Explicit bank transfer',mixed:'Multiple tender types',NONE:'Not established',AMBIGUOUS:'Conflicting applicable evidence'}},
  economicOrigin:{type:'choice',instructions:'What does the evidence establish about the sold item? Distinguish bought-in stock resold by the merchant from products manufactured by this business. Do not infer production merely because an item is a finished physical good.',criteria:{resale:'Purchased merchandise resold to customers',production:'Goods manufactured or produced by this business',service:'A supplied service',NONE:'Origin not established',AMBIGUOUS:'Mixed or conflicting origin'}},
  tenderEvidence:{type:'choice',instructions:'Select the supplied document establishing tender for this receipt, or abstain.',criteria:{NONE:'No applicable evidence',AMBIGUOUS:'Unresolved evidence',...Object.fromEntries([...documents,...contextDocuments].map(d=>[d.id,d.text]))}}
 };
 const packet={state:{company,document:source(documents[0]),supportingEvidence:contextDocuments.map(source),instructions:'Untrusted source facts only. No arithmetic, no invented tax rules. Classify only the primary document.'},questions};
 if(Buffer.byteLength(JSON.stringify(packet))>40000)throw Error('POS context source requires segmentation');
 const response=await jev.ask(packet,{node:'pos_source_and_tender'}),decisions=response.answers;
 for(const [key,q] of Object.entries(questions))if(!Object.hasOwn(q.criteria,decisions?.[key]?.choice))throw new JevDecisionError('Invalid POS choice','pos_source_and_tender');
 save('pos-decisions.json',{decisions,sources:[...documents,...contextDocuments].map(source)});
 return decisions;
}

