import {build} from 'esbuild';
import {mkdir,writeFile,copyFile,readFile,rm} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
import {createHash} from 'node:crypto';
import {execFileSync} from 'node:child_process';
import {workflows} from './workflows.mjs';
import {graphSource} from './graph.mjs';
const here=fileURLToPath(new URL('.',import.meta.url)),out=here+'.build';
const hash=bytes=>createHash('sha256').update(bytes).digest('hex');
const git=(...args)=>execFileSync('git',args,{cwd:here,encoding:'utf8'}).trim();
const ids=new Set(workflows.map(w=>w.id));
if(ids.size!==workflows.length)throw Error('Duplicate workflow');
for(const flow of workflows){
 const nodes=new Set(flow.nodes.map(n=>n.id));
 if(nodes.size!==flow.nodes.length)throw Error(`Duplicate node: ${flow.id}`);
 for(const edge of flow.edges)if(!nodes.has(edge.from)||!nodes.has(edge.to))throw Error(`Unknown edge: ${flow.id}`);
 for(const node of flow.nodes){
  if(!node.detail)throw Error(`Missing explanation: ${flow.id}/${node.id}`);
  if(node.link&&!ids.has(node.link))throw Error(`Unknown workflow link: ${node.link}`);
  if(node.kind==='decision'&&flow.edges.filter(e=>e.from===node.id).length<2)throw Error(`Missing decision alternatives: ${flow.id}/${node.id}`);
 }
 const reached=new Set([flow.nodes[0].id]);let changed=true;
 while(changed){changed=false;for(const e of flow.edges)if(reached.has(e.from)&&!reached.has(e.to)){reached.add(e.to);changed=true;}}
 if(reached.size!==nodes.size)throw Error(`Unreachable documentation nodes: ${flow.id}`);
}
const sourceFiles=[...new Set(workflows.flatMap(w=>w.sources))].sort();
const sources=Object.fromEntries(await Promise.all(sourceFiles.map(async p=>[p,hash(await readFile(here+'../'+p))])));
const contentHash=hash(JSON.stringify({workflows,sources}));
const snapshot={branch:git('branch','--show-current'),commit:git('rev-parse','HEAD'),builtAt:new Date().toISOString(),includesWorkingTree:true,contentHash,sources,workflowCount:workflows.length,nodeCount:workflows.reduce((sum,w)=>sum+w.nodes.length,0)};
await rm(out,{recursive:true,force:true});await mkdir(out,{recursive:true});
await writeFile(out+'/snapshot.json',JSON.stringify(snapshot,null,2)+'\n');
await writeFile(out+'/workflows.json',JSON.stringify(workflows));
await copyFile(here+'STATE_MACHINE.md',out+'/STATE_MACHINE.md');
const guide=['# Eisledger — Accountant’s workflow walkthrough',`\nBranch: ${snapshot.branch}; base commit: ${snapshot.commit}. Includes working-tree changes.`,
`\nReviewed source snapshot: ${contentHash}. Built ${snapshot.builtAt}.`,
'\nOpen index.html through the local HTTP server or docs.eisledger.com for the interactive canvas. Each graph has clickable decisions, evidence explanations and review notes.',
'\n## How to read coverage',
'\n**Tenant workflow:** connected to the current tenant runner. **Experimental:** executable bounded handlers or mechanisms outside that runner. **Declared only:** workflow contracts, not a general executable adapter. These labels are not claims of accounting certification or live acceptance.',
'\nThe tenant runner currently performs intake, archive and correspondence, with an explicit accounting-execution integration gap. Odoo owns all calculations. External filing, authority submission and salary payment require human review and remain outside agent authority.',
'\nThe diagrams describe reviewed business branches and significant stopping conditions. Side-panel detail supplies the conditions behind condensed graph nodes. Technical source references and the retained state-machine document provide implementation detail; this walkthrough is not proof of exhaustive accounting coverage.',
'\n## Contents',...workflows.map(w=>`- [${w.title}](#${w.id})`)];
for(const w of workflows){
 guide.push(`\n<a id="${w.id}"></a>\n\n## ${w.title}\n\n**${w.status}** · ${w.summary}\n\n\`\`\`mermaid\n${graphSource(w)}\n\`\`\``, '\n### Decisions and actions');
 for(const n of w.nodes){guide.push(`\n#### ${n.title}\n\n${n.detail}`);if(n.link)guide.push(`\n[Open related workflow: ${workflows.find(w=>w.id===n.link).title}](#${n.link})`);const edges=w.edges.filter(e=>e.from===n.id);if(edges.length)guide.push('\n'+edges.map(e=>`- ${e.label||'Next'} → ${w.nodes.find(n=>n.id===e.to).title}`).join('\n'));}
 guide.push('\n### Cases to challenge\n',...w.cases.map(c=>`- ${c}`),'\n### Implementation references\n',...w.sources.map(p=>`- ${p} — SHA-256 ${sources[p]}`));
}
const markdown=guide.join('\n')+'\n';await writeFile(here+'ACCOUNTANT_WALKTHROUGH.md',markdown);await writeFile(out+'/ACCOUNTANT_WALKTHROUGH.md',markdown);
const result=await build({entryPoints:[here+'app.js',here+'reference.js'],outdir:out,bundle:true,format:'esm',splitting:true,minify:true,legalComments:'linked',entryNames:'[name]-[hash]',chunkNames:'chunks/[name]-[hash]',metafile:true});
for(const [html,entry,css] of [['index.html','app.js','style.css'],['reference.html','reference.js','reference.css']]){
 const output=Object.entries(result.metafile.outputs).find(([,v])=>v.entryPoint?.endsWith('/'+entry)||v.entryPoint===entry)?.[0];
 if(!output)throw Error('Missing entry bundle '+entry);
 const cssBytes=await readFile(here+css),cssName=css.replace('.css','-'+hash(cssBytes).slice(0,12)+'.css');await writeFile(out+'/'+cssName,cssBytes);
 let text=await readFile(here+html,'utf8');text=text.replace(/(?:\.\/)?app\.js/,output.split('/').at(-1)).replace(/(?:\.\/)?style\.css/,cssName);
 if(html==='reference.html')text=text.replace('</header>','<a href="./index.html" style="margin-left:1rem">← Workflow atlas</a></header>');
 await writeFile(out+'/'+html,text);
}
console.log(`Staged ${snapshot.workflowCount} workflows / ${snapshot.nodeCount} steps in docs/.build (not published).`);
