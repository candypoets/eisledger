import { defineWorkflow } from "../index.mjs";

// A migration example, not an Odoo driver. The accounting adapter owns native
// inputs, calculations, posting and exact-pair reconciliation verification.
// Stable case ID is the deposit's economic identity, NOT a document hash/row.
export const workflow = defineWorkflow({
  name: "cash-deposit",
  version: "1",
  nodes: [
    {
      id: "eligibility",
      branch: "deposit.configuration",
      buildContext: async (ctx) => ({
        deposit: ctx.case.data,
        evidence: ctx.evidence,
        configuration: await ctx.read(
          { source: "odoo", operation: "depositConfiguration" },
          () => ctx.services.ledger.configuration(),
        ),
      }),
      run: async (ctx, context) => {
        if (!context.configuration.transferAccount)
          ctx.block("missing_transfer_account");
        if (!context.evidence.some((e) => e.role === "bank_document"))
          ctx.block("missing_bank_document");
        return { transferAccount: context.configuration.transferAccount };
      },
    },
    {
      id: "cash-leg",
      branch: "deposit.cash_posting",
      requires: ["eligibility"],
      run: async (ctx) =>
        ctx.effect("deposit.cash", {
          plan: {
            kind: "cash",
            deposit: ctx.case.data,
            transferAccount: ctx.inputs.eligibility.transferAccount,
          },
          recover: (op) => ctx.services.ledger.recover(op),
          dispatch: (op) => ctx.services.ledger.post(op),
          verify: (op) => ctx.services.ledger.verify(op),
        }),
    },
    {
      id: "bank-leg",
      branch: "deposit.bank_posting",
      requires: ["cash-leg"],
      run: async (ctx) =>
        ctx.effect("deposit.bank", {
          plan: {
            kind: "bank",
            deposit: ctx.case.data,
            cash: ctx.inputs["cash-leg"],
          },
          recover: (op) => ctx.services.ledger.recover(op),
          dispatch: (op) => ctx.services.ledger.post(op),
          verify: (op) => ctx.services.ledger.verify(op),
        }),
    },
    {
      id: "reconcile",
      branch: "deposit.reconciliation",
      requires: ["cash-leg", "bank-leg"],
      run: async (ctx) =>
        ctx.effect("deposit.reconcile", {
          plan: {
            kind: "reconcile",
            cash: ctx.inputs["cash-leg"],
            bank: ctx.inputs["bank-leg"],
          },
          recover: (op) => ctx.services.ledger.recover(op),
          dispatch: (op) => ctx.services.ledger.reconcile(op),
          verify: (op) => ctx.services.ledger.verify(op),
        }),
    },
  ],
});
