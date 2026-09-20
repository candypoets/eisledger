// Workflow definitions are reviewed interpretations of Odoo, not inferred legal rules.
// A method's presence is discovery evidence, not permission or proof of coverage.
const step=(id,kind,requires,produces,details={})=>({id,kind,requires,produces,...details});
const decide=(id,requires,produces,context)=>step(id,'decision',requires,produces,{context,alternatives:['supported','missing','ambiguous','not_applicable']});
const operation=(id,requires,produces,model,method,effects)=>step(id,'write',requires,produces,{model,method,effects,verificationRequired:true});
const inspect=(id,requires,produces,model,method='read')=>step(id,'read',requires,produces,{model,method});

export const workflows=[
 {id:'invoice',documents:['invoice','credit_note'],topics:['bookkeeping','vat'],nodes:[
  decide('company_role',['document','tenant.identity'],['invoice.role'],['source parties and identifiers','tenant legal/trading names and identifiers; buyer/seller/unrelated/ambiguous']),
  decide('counterparty',['document','invoice.role'],['invoice.partner'],['complete scoped partner candidates','exact source identity; new-record option']),
  inspect('duplicates',['document','invoice.role','invoice.partner'],['invoice.duplicates'],'account.move','search_read'),
  decide('duplicate_resolution',['document','invoice.duplicates'],['invoice.identity'],['hash/source identity','partner + invoice reference + company + move type','resend/correction/suspected duplicate/new']),
  decide('invoice_inputs',['document','invoice.identity'],['invoice.inputs'],['required installed fields','reference, dates, currency and every source line; exact spans']),
  decide('line_treatment',['invoice.inputs','invoice.partner'],['invoice.treatment'],['company accounts and hierarchy','tax meanings, fiscal-position mappings and effective-period references','goods/services, countries, business purpose, deductibility, exemption/reverse-charge basis','per-line decisions; no arithmetic']),
  operation('draft_invoice',['invoice.identity','invoice.inputs','invoice.treatment'],['invoice.draft'],'account.move','create',['draft invoice and lines; Odoo computes amounts']),
  inspect('verify_invoice',['invoice.draft'],['invoice.checked'],'account.move'),
  // Posting requires an independently established verification fact; the writer cannot self-certify it.
  operation('post_invoice',['invoice.checked','invoice.posting_supported'],['invoice.posted'],'account.move','action_post',['ledger posting']),
  inspect('verify_posted_invoice',['invoice.posted'],['invoice.complete'],'account.move'),
 ]},
 {id:'bank',documents:['bank_statement','payment_notice'],topics:['bookkeeping'],nodes:[
  decide('bank_identity',['document','tenant.identity'],['bank.identity'],['account/IBAN, currency, company and bank/cash journals']),
  inspect('bank_duplicates',['document','bank.identity'],['bank.existing'],'account.bank.statement.line','search_read'),
  decide('bank_inputs',['document','bank.identity','bank.existing'],['bank.inputs'],['transaction IDs, dates, original signed source amounts, references; no inferred balancing line']),
  operation('bank_import',['bank.inputs'],['bank.records'],'account.bank.statement.line','create',['statement lines and native accounting effects']),
  decide('bank_matching',['bank.records','bank.open_items'],['bank.match'],['source payment evidence','scoped posted open items','partial/multiple/unmatched/ambiguous']),
  operation('bank_reconcile',['bank.match','bank.structural_check'],['bank.reconciled'],'account.move.line','reconcile',['Odoo reconciliation and any native exchange/cash-basis effects']),
  inspect('bank_verify',['bank.reconciled'],['bank.complete'],'account.move.line'),
 ]},
 {id:'payroll',documents:['employment_contract','payroll_inputs','tax_card','employer_notice'],topics:['payroll-context','payroll','payroll-coverage'],nodes:[
  decide('payroll_inputs',['documents','tenant.identity'],['payroll.inputs'],['employee/company/contract/effective tax-card evidence','period inputs, history and Odoo evidence contracts']),
  operation('period_cases',['payroll.inputs','payroll.configuration','payroll.evidence_verified'],['payroll.cases'],'eisledger.lu.payroll.case','ensure_period_cases',['idempotent payroll batch/cases; no calculation or posting']),
  inspect('period_inspect',['payroll.cases'],['payroll.before'],'eisledger.lu.payroll.case','inspect'),
  operation('prepare_payroll',['payroll.before','payroll.period_inputs_applied'],['payroll.attempt'],'eisledger.lu.payroll.case','prepare_maximally',['Odoo calculation; may finalize, post ledger and generate declaration artifacts; immutable attempts']),
  inspect('verify_payroll',['payroll.attempt'],['payroll.inspected'],'eisledger.lu.payroll.case','inspect'),
  operation('review_package',['payroll.inspected','payroll.artifacts_verified'],['payroll.package'],'eisledger.lu.payroll.case','build_review_package',['immutable internal review package; does not assert human review']),
  inspect('verify_package',['payroll.package'],['payroll.complete'],'eisledger.lu.payroll.case','inspect'),
 ]},
 {id:'payroll_documents',documents:['payroll_document_request'],topics:['payroll-documents'],nodes:[
  inspect('generator_contract',['request'],['generator.contract'],'eisledger.lu.payroll.export','describe_document_generator'),
  decide('document_inputs',['request','generator.contract','payroll.inspected'],['generator.inputs'],['actual generator requirements, periods and employee records']),
  operation('generate_documents',['generator.inputs'],['generator.outputs'],'eisledger.lu.payroll.export','prepare_document_package',['internal payroll artifacts only']),
  inspect('verify_documents',['generator.outputs'],['generator.complete'],'eisledger.lu.payroll.export'),
 ]},
 {id:'authority_evidence',documents:['authority_notice','authority_receipt','tax_card'],topics:['vat-regime','payroll-context'],nodes:[
  decide('authority_facts',['document','tenant.identity'],['authority.inputs'],['authority, document kind, effective period, company/employee identity, exact identifiers','receipt status only from genuine supplied receipt']),
  inspect('application_contract',['authority.inputs'],['authority.contract'],'eisledger.authority.document','describe_application'),
  operation('record_evidence',['authority.inputs','authority.contract','authority.source_archived'],['authority.record'],'eisledger.authority.document','ingest_document',['retained authority evidence; inspect returned contract before projection']),
  operation('apply_evidence',['authority.record','authority.projection'],['authority.applied'],'eisledger.authority.document','record_and_apply',['typed projection to supported destination fields']),
  inspect('verify_evidence',['authority.applied'],['authority.complete'],'eisledger.authority.document'),
 ]},
 {id:'periodic_vat',documents:['vat_preparation_request'],topics:['vat','vat-regime'],nodes:[
  decide('vat_inputs',['request','tenant.identity','ledger.completeness'],['vat.inputs'],['evidenced regime and dates','posted tagged entries, drafts, late documents, reconciliation exceptions','actual form/version coverage']),
  operation('vat_record',['vat.inputs'],['vat.record'],'lu.vat.declaration','create',['preparation record']),
  operation('vat_compute',['vat.record'],['vat.computed'],'lu.vat.declaration','action_compute',['Odoo ledger-to-grid calculation']),
  operation('vat_xml',['vat.computed','vat.inputs_verified'],['vat.xml'],'lu.vat.declaration','action_generate_xml',['local XML generation']),
  operation('vat_validate',['vat.xml'],['vat.validated'],'lu.vat.declaration','action_validate_xml',['local validation status; no authority acceptance']),
  operation('vat_pdf',['vat.validated'],['vat.pdf'],'lu.vat.declaration','action_generate_pdf',['internal review PDF']),
  inspect('vat_verify',['vat.pdf'],['vat.complete'],'lu.vat.declaration'),
 ]},
 {id:'annual_vat',documents:['annual_vat_request'],topics:['annual-vat','vat-regime'],nodes:[
  decide('annual_vat_inputs',['request','tenant.identity','ledger.completeness'],['annual_vat.inputs'],['supported year/form/regime','supplementary inputs and evidence','cash-accounting workpaper where applicable; Odoo-owned calculation']),
  operation('annual_vat_record',['annual_vat.inputs'],['annual_vat.record'],'lu.annual.vat.declaration','create',['annual preparation record']),
  operation('annual_vat_prepare',['annual_vat.record'],['annual_vat.prepared'],'lu.annual.vat.declaration','action_prepare',['immutable local XML version and validation metadata']),
  operation('annual_vat_pdf',['annual_vat.prepared'],['annual_vat.pdf'],'lu.annual.vat.declaration','action_generate_pdf',['internal PDF']),
  inspect('annual_vat_verify',['annual_vat.pdf'],['annual_vat.complete'],'lu.annual.vat.declaration'),
 ]},
 {id:'annual_accounts',documents:['annual_accounts_request','opening_balances','closing_evidence'],topics:['annual-accounts','profit-allocation'],nodes:[
  decide('annual_inputs',['request','tenant.identity','ledger.completeness'],['annual.inputs'],['current/comparative periods and ledger or evidenced audited snapshots','PCN mappings, closing moves, staff and entity facts','earnings allocation evidence; no invented approvals']),
  operation('annual_record',['annual.inputs'],['annual.record'],'lu.annual.accounts','create',['annual preparation record']),
  operation('annual_xml',['annual.record'],['annual.xml'],'lu.annual.accounts','action_prepare_xml_package',['Odoo calculations and immutable local XML package']),
  operation('annual_pdfs',['annual.xml'],['annual.pdfs'],'lu.annual.accounts','action_generate_pdfs',['internal review PDFs']),
  inspect('annual_verify',['annual.pdfs'],['annual.complete'],'lu.annual.accounts'),
 ]},
 {id:'journal_evidence',documents:['loan_agreement','asset_document','opening_balance','closing_adjustment','profit_allocation'],topics:['bookkeeping','profit-allocation'],nodes:[
  decide('journal_treatment',['document','tenant.identity'],['journal.inputs'],['supported source amounts and dates, chart and prior treatment','actual installed calculation capability for interest/depreciation/allocations','missing calculation capability stays unresolved; never calculate outside Odoo']),
  inspect('journal_duplicates',['journal.inputs'],['journal.identity'],'account.move','search_read'),
  operation('journal_draft',['journal.inputs','journal.identity'],['journal.draft'],'account.move','create',['source-backed draft entry']),
  inspect('journal_verify',['journal.draft'],['journal.checked'],'account.move'),
  operation('journal_post',['journal.checked','journal.posting_supported'],['journal.posted'],'account.move','action_post',['internal ledger posting']),
  inspect('journal_final',['journal.posted'],['journal.complete'],'account.move'),
 ]},
 {id:'correspondence',documents:['correspondence','unreadable','unknown','unrelated'],topics:[],nodes:[
  decide('correspondence_route',['document','tenant.identity'],['correspondence.disposition'],['source/company relationship','informational/duplicate/unrelated/missing attachment/malformed/needs semantic review','preserve evidence and precise question; no forced ledger mutation']),
 ]},
];

export function validateWorkflow(flow){
 const producers=new Map(),ids=new Set();
 for(const node of flow.nodes){
  if(ids.has(node.id))throw Error('Duplicate node');ids.add(node.id);
  for(const fact of node.produces){if(producers.has(fact))throw Error('Duplicate fact');producers.set(fact,node.id);}
  if(node.kind==='write'&&(!node.effects?.length||!node.verificationRequired))throw Error('Unspecified effects/verification');
 }
 const visiting=new Set(),done=new Set(),byId=new Map(flow.nodes.map(n=>[n.id,n]));
 function visit(id){if(visiting.has(id))throw Error('Cycle');if(done.has(id))return;visiting.add(id);for(const fact of byId.get(id).requires){if(producers.has(fact))visit(producers.get(fact));}visiting.delete(id);done.add(id);}
 flow.nodes.forEach(n=>visit(n.id));
 return {externalFacts:[...new Set(flow.nodes.flatMap(n=>n.requires).filter(f=>!producers.has(f)))].sort()};
}

// Existing scheduler remains the effect executor. Missing adapters stay explicit;
// discovering a model never auto-generates an unreviewed mutation implementation.
export function bindWorkflow(flow,adapters){
 validateWorkflow(flow);
 return flow.nodes.map(node=>{
  const adapter=adapters[node.id];
  if(typeof adapter?.run!=='function'||(node.kind==='write'&&typeof adapter.verify!=='function'))throw Error(`Missing adapter: ${flow.id}/${node.id}`);
  return {...node,run:adapter.run,verify:adapter.verify};
 });
}
