// Result references express data dependencies; these edges express required state transitions.
export const SEMANTIC_DEPENDENCIES={employee:['company_identity'],contract:['company_identity','ccss_apply','acd_apply','aaa_apply'],card_evidence:['company_identity'],card_check:['card_record']};
export function resultDependencies(step){const ids=new Set(SEMANTIC_DEPENDENCIES[step.id]??[]);function walk(x){if(x&&typeof x==='object'){if(x.$ref)ids.add(x.$ref);else Object.values(x).forEach(walk);}}walk([step.args,step.kwargs]);return [...ids].map(id=>'result.'+id);}

