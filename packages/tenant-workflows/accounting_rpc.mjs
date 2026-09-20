import {odooTransport} from './accounting/branching/transport.mjs';

export function tenantRpc({identity, audit, python=process.env.EISLEDGER_PYTHON??'python3'}) {
  const secret=process.env.EISLEDGER_ODOO_SECRET;
  const tenant=process.env.EISLEDGER_TENANT_ID;
  const database=process.env.EISLEDGER_ODOO_DATABASE;
  if(!secret||tenant!==identity.tenantId||!database)throw Error('Verified tenant Odoo connection unavailable');
  return odooTransport({python,secret,tenant,database,companyId:identity.companyId,audit}).rpc;
}
