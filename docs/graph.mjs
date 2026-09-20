// Keep Mermaid source and accountant prose generated from the same reviewed nodes.
const label = text => text.replaceAll('&','&amp;').replaceAll('"','&quot;').replaceAll('<','&lt;').replaceAll('>','&gt;');
export function graphSource(flow,direction='TB') {
 const lines=[`flowchart ${direction}`];
 for(const n of flow.nodes){
  const text=label(n.title+(n.link?' ↗':''));
  lines.push(n.kind==='decision'?`  ${n.id}{"${text}"}:::decision`:`  ${n.id}["${text}"]:::${n.kind==='end'?'terminal':n.kind}`);
 }
 for(const e of flow.edges)lines.push(`  ${e.from} -->${e.label?`|"${label(e.label)}"|`:''} ${e.to}`);
 lines.push('classDef start fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12',
 'classDef terminal fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12',
 'classDef action fill:#fafff9,stroke:#98b39a,color:#2a4b35,rx:7,ry:7',
 'classDef decision fill:#fff9e5,stroke:#b9a268,color:#5e5029',
 'classDef review fill:#fff1df,stroke:#c3a070,color:#79532d,rx:7,ry:7',
 'classDef gap fill:#f9e8e1,stroke:#bc8b7e,color:#824e42,rx:7,ry:7',
 'classDef stop fill:#edf0ea,stroke:#a3af9e,color:#61705c,rx:12,ry:12');
 return lines.join('\n');
}
