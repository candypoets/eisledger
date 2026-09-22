import {packet} from '../mapping/packet.mjs';
import {construct} from '../mapping/plan.mjs';
// Reuse the existing inert CLI/RPC builder. This packet is local only, never an evaluator request.
export function planBuilder(fixture,metadata){return state=>{
 const classified=new Map(state.documents.map(d=>[d.id,d.role]));
 const localFixture={...fixture,sources:fixture.sources.filter(d=>classified.has(d.id)).map(d=>({...d,role:classified.get(d.id)}))};
 const p=packet(localFixture,metadata),answers={};
 for(const key of Object.keys(p.request.questions)){
  let choice='NONE';const fact=state.facts[key];
  if(fact?.usable){const candidate=p.candidates.find(c=>c.doc===fact.source.doc&&c.startByte===fact.source.startByte&&c.endByte===fact.source.endByte);if(candidate)choice=candidate.id;}
  if(key.startsWith('record_')){const kind=key.slice(7),r=state.records[kind];if(r?.choice==='NEW')choice='NEW';else if(r?.id){const old=fixture.records.find(c=>c.id===r.id&&p.request.questions[key].criteria[c.key]);if(old)choice=old.key;}}
  // This is a deterministic projection of already-routed choices, not a model confidence claim.
  answers[key]={choice,probabilities:{[choice]:1}};
 }
 const out=construct(p,answers,{...metadata,sourceRoutes:state.sourceRoutes},1);return {...out,decisionMetadata:'Compiler projection uses 1 only as a transport sentinel; original Jev distributions belong to the branch trace. No confidence inference.',dispatchAllowed:false};
};}

