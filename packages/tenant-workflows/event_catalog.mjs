import {recoveryCatalog} from './accounting_recovery.mjs';
import {operatorUpdateRequested,respectOperatorResolution} from './operator_tool.mjs';
import {invoiceStructureCatalog} from './invoice_structure_events.mjs';
import {invoicePaymentDifference} from './invoice_payment_difference.mjs';
import {openingCatalog} from './opening_events.mjs';
import {documentRelationship} from './document_relationship.mjs';
import {workforceCatalog} from './workforce_events.mjs';
import {currencyRatesCatalog} from './currency_rates.mjs';
import {administrativeCorrespondenceCatalog} from './administrative_correspondence.mjs';
import {defineEventCatalog} from '../workflow-runtime/index.mjs';
import {emailReceived,accountingRequested,evidenceImport} from './mail_events.mjs';
import {mailHintCatalog} from './mail_hint_events.mjs';
import {documentReceived,documentClassified,documentReview,documentPeriod} from './document_events.mjs';
import {handlers} from './accounting_events.mjs';
import {payrollCatalog} from './payroll_events.mjs';
import {posCatalog} from './pos_events.mjs';
import {posAccountCorrectionCatalog} from './pos_account_correction.mjs';
import {comparativeCatalog} from './comparative_events.mjs';
import {bankCatalog} from './bank_events.mjs';
import {vaultCatalog} from './vault_events.mjs';
import {correspondenceCatalog} from './correspondence_events.mjs';
import {correctionCatalog} from './correction_events.mjs';
const stageChain=prefix=>({
 [`${prefix}.received`]:{version:'6',handler:handlers.invoiceReceived},
 [`${prefix}.extracted`]:{version:'6',handler:handlers.invoiceCounterpartyStage},
 [`${prefix}.counterparty_resolved`]:{version:'17',handler:handlers.invoiceTreatmentStage},
 [`${prefix}.treatment_selected`]:{version:'7',handler:handlers.invoiceRecordStage},
 [`${prefix}.recorded`]:{version:'6',handler:handlers.invoicePostStage},
 [`${prefix}.posted`]:{terminal:true},[`${prefix}.source_verified`]:{terminal:true},
 ...(prefix==='pos_receipt'?{}:{[`${prefix}.reconciliation`]:{handler:handlers.invoiceReconciliation,version:'7'},[`${prefix}.payment_difference`]:{handler:invoicePaymentDifference,version:'4'},[`${prefix}.reconciled`]:{terminal:true}}),
});
const specifications={
 'email.received':{handler:emailReceived,version:'5'},'email.routed':{terminal:true},'email.spam':{terminal:true},
 'email.accounting_requested':{handler:accountingRequested,version:'5'},'email.evidence_import':{handler:evidenceImport,version:'2'},
 ...recoveryCatalog,...mailHintCatalog,...invoiceStructureCatalog,
 'invoice.company_identity_rejected':{terminal:true},
 'invoice.company_updated':{terminal:true},
 'accounting.operator_recorded':{terminal:true},
 'accounting.operator_update_requested':{handler:operatorUpdateRequested,version:'1'},
 'document.received':{handler:documentReceived,version:'19'},'document.classified':{handler:documentClassified,version:'6'},
 'document.relationship_required':{handler:documentRelationship,version:'1',description:'Establish supporting-source ownership from identifiable companion evidence across account runs; no ledger import.'},
 'document.archived':{terminal:true},'document.review_required':{handler:documentReview,version:'1'},
 'document.period_required':{handler:documentPeriod,version:'2'},'document.period_resolved':{terminal:true},
 'tenant.context_verified':{terminal:true},
 ...stageChain('invoice'),...stageChain('credit_note'),...stageChain('pos_receipt'),
 ...openingCatalog,...comparativeCatalog,...workforceCatalog,...currencyRatesCatalog,...administrativeCorrespondenceCatalog,...posCatalog,...posAccountCorrectionCatalog,...bankCatalog,...payrollCatalog,...correctionCatalog,...vaultCatalog,...correspondenceCatalog,
};
export const eventCatalog=defineEventCatalog(Object.fromEntries(Object.entries(specifications).map(([kind,spec])=>
 [kind,spec.handler&&!kind.startsWith('accounting.operator_')?{...spec,handler:respectOperatorResolution(spec.handler)}:spec])));
