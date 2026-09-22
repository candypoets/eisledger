// Report input selection reads every supplied source, in bounded text windows.
// Offsets and selected facts always refer to the original immutable extraction.
export function reportEvidenceBatches(sources,spans,maxTextBytes=8000){
 const pieces=[];
 for(const source of sources){
  let start=0,text='',bytes=0;
  const add=()=>{
   const end=start+Buffer.byteLength(text);
   pieces.push({source:{id:source.id,kind:source.kind??null,sourceSha256:source.sourceSha256,textSha256:source.textSha256,text,...(start||end<Buffer.byteLength(source.text)?{fragment:{startByte:start,endByte:end,completeTextBytes:Buffer.byteLength(source.text)},headerContext:source.text.slice(0,200)}:{})},spans:spans.filter(s=>s.doc===source.id&&s.startByte>=start&&s.startByte<end)});
   start=end;text='';bytes=0;
  };
  for(const char of source.text){const size=Buffer.byteLength(char);if(bytes+size>maxTextBytes&&text)add();text+=char;bytes+=size;}
  if(text||!source.text)add();
 }
 const batches=[];let current={sources:[],spans:[]},bytes=0;
 for(const piece of pieces){const size=Buffer.byteLength(JSON.stringify(piece.source));if(bytes+size>maxTextBytes&&current.sources.length){batches.push(current);current={sources:[],spans:[]};bytes=0;}current.sources.push(piece.source);current.spans.push(...piece.spans);bytes+=size;}
 if(current.sources.length||!batches.length)batches.push(current);
 return batches;
}
export function mergeReportAnswers(results,spans){
 const merged={};
 for(const answers of results)for(const [key,answer] of Object.entries(answers)){
  const prior=merged[key];
  if(!prior){merged[key]=answer;continue;}
  if(prior.choice==='AMBIGUOUS'||answer.choice==='NONE')continue;
  if(answer.choice==='AMBIGUOUS'||prior.choice==='NONE'){merged[key]=answer;continue;}
  const literal=a=>spans.find(s=>s.id===a.choice)?.text??a.choice;
  if(literal(prior)!==literal(answer))merged[key]={choice:'AMBIGUOUS',confidence:1,probabilities:{AMBIGUOUS:1},conflict:true};
  // Retain uncertainty in any contradictory/weakly supported occurrence; do not
  // select the most confident answer and silently discard the other evidence.
  else if((answer.confidence??0)<(prior.confidence??0))merged[key]=answer;
 }
 return merged;
}
