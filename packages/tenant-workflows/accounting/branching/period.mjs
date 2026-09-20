// Source absence is not necessarily an unresolved accounting input: an installed
// Odoo field may explicitly support deriving it. This routes ownership, not math.
export function scheduledHoursRoute({explicitSource,field}){
 if(explicitSource)return {owner:'source',value:explicitSource.value,source:explicitSource.source};
 if(field?.type==='float'&&/derive.*contract calendar/i.test(field.help??''))return {owner:'odoo',action:'leave_override_unset',requires:['verified company calendar','verified applicable contract calendar','Odoo period preparation'],value:null};
 return {owner:'unresolved',reason:'installed_derivation_contract_unavailable'};
}

