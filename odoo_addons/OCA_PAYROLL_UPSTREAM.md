# Vendored OCA payroll modules

`payroll/` and `payroll_account/` are vendored from the OCA
[`payroll`](https://github.com/OCA/payroll) repository, branch `17.0`, commit:

```text
7971c8cd711e5dff8ebade472a186134d39d86ad
```

The source was retrieved on 2026-09-03. Both module manifests declare
`LGPL-3`. The upstream repository license is retained in
`OCA_PAYROLL_LICENSE`.

The exact commit is intentional: tenant database bootstrapping must not depend
on a moving branch or download code during deployment.

Local Odoo 17 compatibility patch: `hr.payslip.line` monetary fields omit the
unsupported `digits` constructor argument and use the line currency's decimal
places. This removes registry warnings without changing EUR payroll precision.
