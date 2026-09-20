// Generate only public source templates, never runs, fixtures, credentials or tenant data.
import {readFileSync,writeFileSync,readdirSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {execFileSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {parse} from 'acorn';
import {workflows} from '../experiments/jev/workflows/catalog.mjs';

const root=fileURLToPath(new URL('../',import.meta.url));
const marker='<!-- GENERATED INVENTORY: START -->';
const doc=root+'docs/STATE_MACHINE.md';
const prefix=readFileSync(doc,'utf8').split(marker)[0]+marker+'\n';
const hash=s=>createHash('sha256').update(s).digest('hex');
const fence=(s,lang='javascript')=>'\n```'+lang+'\n'+s+'\n```\n';
const esc=s=>String(s).replaceAll('|','\\|').replaceAll('\n',' ');
const files=['workflows','branching'].flatMap(dir=>readdirSync(root+'experiments/jev/'+dir).filter(f=>f.endsWith('.mjs')&&!f.endsWith('.test.mjs')).map(f=>'experiments/jev/'+dir+'/'+f)).sort();
const descriptions={
 'pos_routes.mjs':'Shape gate before sale execution: sixteen declared routes, exact primary/supporting evidence questions, per-route required facts and executor availability. Unsupported shapes are recognized and retained rather than forced through sale posting.',
 'invoice.mjs':'Source-to-invoice flow: wrapper constructs shared company/source context; successive decisions establish scope, exact inputs, records, account/tax treatment and posting. Early returns are coverage boundaries.',
 'pos.mjs':'POS entry point: classify sale scope and pass economic/tender evidence into native receipt execution.',
 'pos_classification.mjs':'The exact POS form, origin, tender and evidence questions; primary and supporting documents are explicitly represented.',
 'pos_context.mjs':'Construct candidate document roles, choose sources, recursively reduce batches, preserve ambiguity behavior.',
 'invoice_context.mjs':'One include/exclude question per available supporting document, with recursive byte-budget splitting.',
 'document_form.mjs':'Physical document form decision independent of economic domain.',
 'facets.mjs':'Domain instruction definitions, exact candidate spans, candidate segmentation and source-span validation.',
 'settlement.mjs':'Card settlement: explicit advice spans, supported shape, bank row, sale identity, fee account, native split and reconciliation.',
 'cash_settlement.mjs':'Cash sale receipt and deposit: row linkage, explicit deposit reference, identity/configuration, three native movements and two reconciliations.',
 'cash_sources.mjs':'Retrieves cashbook and matching bank source using original sale/deposit references.',
 'bank_rows.mjs':'Table-column questions, original row mapping, currency, duplicate checks, native import and open-item matching.',
 'bank_identity.mjs':'Select and verify source account identity/holder; bind or create company bank identity and journal.',
 'bank_statement.mjs':'Source opening/closing selection and native statement read-back. No inferred opening balance.',
 'bank_vat.mjs':'Focused source opening, single bank movement and periodic TVA artifact probe; explicit existing-record resume exceptions.',
 'reconcile.mjs':'Relationship checks and native reconciliation verification; distinguishes full, partial and already-complete states.',
 'source_table.mjs':'Deterministic table and reference parsing; preserves source cells before Jev assigns column meaning.',
 'extraction.mjs':'Deterministic enumeration of source occurrences, typed candidates and supported numeral literals.',
 'values.mjs':'Supported literal representation conversion and validation, not accounting calculations.',
 'tax_context.mjs':'Joins taxes to repartitions, tags and fiscal-position mappings; this is the provenance of tax candidate meaning.',
 'account_selection.mjs':'Iterative chart hierarchy selection, complete candidate guards and final account selection.',
 'evidence_dependencies.mjs':'Tenant-scoped evidence signature, watch/claim/finish lifecycle and serializable pending work.',
 'pos_resume.mjs':'Re-evaluates pending tender without an Odoo write interface; conflicting posted-sale interpretation requires review.',
 'machine.mjs':'PayrollMachine state ownership, grouping, classification, source selection, record matching, configuration and handoffs.',
 'configuration.mjs':'Actual installed payroll-link metadata and company/account/journal candidates; packet builder and selection validation.',
 'context.mjs':'Payroll Odoo read context, company/employee scope and completeness checks.',
 'account_creation.mjs':'Supported payroll account-definition choice, installed-contract checks, creation and verification.',
 'payroll_continuation.mjs':'Apply supported configuration, establish period/case identity, create original-input payslip and invoke native preparation.',
 'scheduler.mjs':'Fact dependencies, readiness, intent logging, execution, verification and result publication.',
 'dependencies.mjs':'Explicit semantic ordering plus recursive result-reference dependencies.',
 'plan.mjs':'Build compiled payroll operations from established source facts and selected records.',
 'rpc_actions.mjs':'Bind compiled operations to RPC tasks and read-back verification.',
 'actions.mjs':'Employee creation and refresh actions, returning verified facts for downstream context.',
 'decision.mjs':'Reusable finite-choice packet contract and exact-source/record/operation selection validation.',
 'period.mjs':'Select scheduled-hours owner from explicit source or installed Odoo derivation contract.',
 'sources.mjs':'Materialize source files with workspace-bound paths and hash verification.',
 'retain_vat.mjs':'Retain local VAT artifacts and verification metadata.',
};
const snapshots=files.map(path=>({path,source:readFileSync(root+path,'utf8')}));
let text='\n## 17. Source snapshot and inventory method\n\n';
text+=`Generated ${new Date().toISOString()}. Base Git revision: \`${execFileSync('git',['rev-parse','HEAD'],{cwd:root,encoding:'utf8'}).trim()}\`. Working files may be uncommitted; the per-file hashes below identify the actual source examined.\n\n`;
text+='This inventory parses JavaScript syntax. It lists direct decision calls, direct RPC calls and conditional branch expressions, including dynamic expressions. Indirect helper calls and generated operation plans must be read with their helper recipes. These are source templates, not a list of paid requests or proof of live execution. Catalog declarations appear separately from implemented call sites.\n\n';
text+='## 18. Complete declarative workflow catalog\n\nEvery catalog node below is a declaration. Concrete implementation status is described in the coverage matrix and implementation reference; method existence alone does not establish an executable workflow.\n';
for(const flow of workflows){
 text+=`\n### Catalog: ${flow.id}\n\nDocuments: ${flow.documents.map(x=>'`'+x+'`').join(', ')}. Knowledge topics: ${flow.topics.join(', ')||'none declared'}.\n\n`;
 const producer=new Map(flow.nodes.flatMap(n=>n.produces.map(f=>[f,n.id])));
 const graph=['flowchart TD'];let external=0;const externalIds=new Map();
 for(const n of flow.nodes)graph.push(`  ${n.id}["${n.kind}: ${n.id}"]`);
 for(const n of flow.nodes)for(const fact of n.requires){let from=producer.get(fact);if(!from){if(!externalIds.has(fact)){externalIds.set(fact,'external_'+external++);graph.push(`  ${externalIds.get(fact)}["External fact: ${fact}"]`);}from=externalIds.get(fact);}graph.push(`  ${from} -->|"${fact}"| ${n.id}`);}
 text+=fence(graph.join('\n'),'mermaid');
 text+='\n| Node | Kind | Requires | Produces | Context or operation / effects |\n| --- | --- | --- | --- | --- |\n';
 for(const n of flow.nodes)text+=`| ${n.id} | ${n.kind} | ${n.requires.join(', ')} | ${n.produces.join(', ')} | ${esc(n.context?.join('; ')??`${n.model}.${n.method}; ${(n.effects??[]).join('; ')}`)} |\n`;
}
text+='\n## 19. Concrete decision, action and branch reference\n\nEach module lists the exact call expression, source line and enclosing function. For local `ask(node, context, questions)` wrappers, combine the call with the wrapper in the implementation recipe: the wrapper adds company, documents, policies and supporting evidence. For `jev.ask(packet, {node})`, the recipe contains the packet builder. Dynamic nodes such as hierarchy depth represent a bounded family of runtime decisions, not a single fixed call.\n';
let decisions=0,rpcs=0,guards=0;
for(const {path,source} of snapshots){
 const ast=parse(source,{ecmaVersion:'latest',sourceType:'module',locations:true});
 const calls=[],conditions=[];
 const snippet=n=>source.slice(n.start,n.end);
 const nameOf=n=>n?.type==='Identifier'?n.name:n?.type==='MemberExpression'?nameOf(n.object)+'.'+(n.computed?snippet(n.property):n.property.name):n?.type==='Literal'?String(n.value):n?snippet(n):'';
 function visit(n,owner='module'){
  if(!n||typeof n!=='object')return;
  if(['FunctionDeclaration','FunctionExpression','ArrowFunctionExpression'].includes(n.type))owner=n.id?.name||owner;
  if(n.type==='VariableDeclarator'&&['ArrowFunctionExpression','FunctionExpression'].includes(n.init?.type))owner=nameOf(n.id);
  if(n.type==='MethodDefinition')owner=nameOf(n.key);
  if(n.type==='CallExpression'){
   const name=nameOf(n.callee);
   if(/(^|\.)(ask|evaluate|choose)$/.test(name)){calls.push({kind:'Decision / dispatch helper',node:n,owner});decisions++;}
   if(/(^|\.)rpc$/.test(name)){calls.push({kind:'Odoo RPC',node:n,owner});rpcs++;}
  }
  if(n.type==='IfStatement'||n.type==='ConditionalExpression'){conditions.push({line:n.loc.start.line,condition:snippet(n.test),outcome:snippet(n.consequent)});guards++;}
  for(const [k,v] of Object.entries(n)){if(['loc','start','end'].includes(k))continue;if(Array.isArray(v))v.forEach(x=>visit(x,owner));else if(v&&typeof v==='object')visit(v,owner);}
 }
 visit(ast);
 const file=path.split('/').at(-1),recipe=descriptions[file];
 if(!calls.length&&!recipe)continue;
 text+=`\n### Implementation: ${path.replace('experiments/jev/','')}\n\n${recipe||'Runner or supporting adapter. Its calls below show orchestration; see the concrete handler recipes for business semantics.'}\n\nSource: \`${path}\`; SHA-256: \`${hash(source)}\`.\n`;
 if(calls.length){text+='\n#### Decision and Odoo call sites\n';for(const c of calls)text+=`\n**${c.kind} · line ${c.node.loc.start.line} · ${c.owner}**\n`+fence(snippet(c.node));}
 if(conditions.length){text+='\n<details>\n<summary>All conditional branches and their immediate outcomes</summary>\n\nConditions may be validation, routing, coverage limits, duplicate guards or verification. Large block outcomes are abbreviated here; the complete business-handler recipe below preserves their bodies.\n\n| Line | Condition | Immediate outcome |\n| --- | --- | --- |\n';for(const c of conditions)text+=`| ${c.line} | <code>${esc(c.condition).replaceAll('<','&lt;').replaceAll('>','&gt;')}</code> | <code>${esc(c.outcome.slice(0,240)).replaceAll('<','&lt;').replaceAll('>','&gt;')}${c.outcome.length>240?'…':''}</code> |\n`;text+='\n</details>\n';}
 if(recipe){text+='\n<details>\n<summary>Exact context, question, action and verification recipe</summary>\n\nThis is the complete business/helper source for this snapshot. It resolves the local variables and helper construction used in the call-site entries above.\n'+fence(source.trim())+'\n</details>\n';}
}
text+='\n## 20. Snapshot manifest and supporting contracts\n\n';
text+=`The syntax inventory found **${decisions} decision/helper call sites**, **${rpcs} direct Odoo RPC call sites**, and **${guards} conditional expressions/statements** across ${files.length} JavaScript modules. These counts include helpers/runners and are not counts of independent business cases or runtime calls.\n\n`;
text+='| Source | SHA-256 |\n| --- | --- |\n';for(const s of snapshots)text+=`| ${s.path} | ${hash(s.source)} |\n`;
for(const path of ['experiments/jev/mapping/contract.mjs','experiments/jev/mapping/packet.mjs','experiments/jev/workflows/ocr_source.py']){
 const source=readFileSync(root+path,'utf8');text+=`\n### Supporting source: ${path.split('/').at(-1)}\n\nSource: \`${path}\`; SHA-256: \`${hash(source)}\`. This supplies source-field definitions, occurrence construction or local OCR used by the branch builders.\n\n<details>\n<summary>Exact supporting contract</summary>\n`+fence(source.trim(),path.endsWith('.py')?'python':'javascript')+'\n</details>\n';
}
// Fail if the underlying working tree changed during extraction.
for(const s of snapshots)if(readFileSync(root+s.path,'utf8')!==s.source)throw Error('Source changed during inventory: '+s.path);
writeFileSync(doc,prefix+text);
console.log(JSON.stringify({modules:files.length,decisions,rpcs,guards,bytes:Buffer.byteLength(prefix+text)}));
