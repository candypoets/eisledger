// The native currency evidence API accepts at most 32 requests per call.
// Deduplicate source dates, preserving each exact requested date/range.
export function currencyRequirementBatches(requested){
 const unique=[...new Map(requested.map(r=>[JSON.stringify(r),r])).values()]
  .sort((a,b)=>JSON.stringify(a).localeCompare(JSON.stringify(b)));
 const batches=[];
 for(let i=0;i<unique.length;i+=32)batches.push(unique.slice(i,i+32));
 return batches;
}
