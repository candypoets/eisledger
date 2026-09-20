const rid=v=>Array.isArray(v)?v[0]:v;
export function focusTaxes(taxes,repartitions,tags,positions,mappings){
 const ids=new Set(taxes.map(t=>t.id));
 const lines=new Set(taxes.flatMap(t=>[...(t.invoice_repartition_line_ids??[]),...(t.refund_repartition_line_ids??[])]));
 const focusedLines=repartitions.filter(r=>lines.has(r.id));
 const tagIds=new Set(focusedLines.flatMap(r=>r.tag_ids));
 const focusedMappings=mappings.filter(r=>ids.has(rid(r.tax_src_id))||ids.has(rid(r.tax_dest_id)));
 const positionIds=new Set(focusedMappings.map(r=>rid(r.position_id)));
 return {taxes,repartitions:focusedLines,tags:tags.filter(t=>tagIds.has(t.id)),fiscalPositions:positions.filter(p=>positionIds.has(p.id)),fiscalMappings:focusedMappings};
}

