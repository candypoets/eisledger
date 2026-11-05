"""The Odoo page of the architecture document: how PCN codes meet Odoo accounts, and every
addon under odoo_addons/ with measured facts.

Repository facts are anchored like the rest of the document. Standard Odoo facts are read from
the Odoo image (docker) at build time and cached in the build directory; their sources are paths
inside the image. Assessments are labelled as such and kept apart from facts.
"""
import ast, json, re, subprocess
from pathlib import Path

ODOO_IMAGES = ("eisledger-odoo:local", "eisledger-jeff-odoo:local", "eisledger-odoo:integration-check")
CORE = re.compile(r"_inherit\s*=\s*['\"]((?:account|res|hr|ir|mail)\.[a-z_.]+)['\"]")

PROBE = r'''
import json, os, odoo.addons.l10n_lu as m, odoo.release as r
d = os.path.dirname(m.__file__)
acc = os.path.join(d, "data/template/account.account-lu.csv")
grp = os.path.join(d, "data/template/account.group-lu.csv")
tpl = os.path.join(d, "models/template_lu.py")
rows = open(acc).read().splitlines()
sample = next(i for i, l in enumerate(rows, 1) if '"61348"' in l)
digits = next(i for i, l in enumerate(open(tpl).read().splitlines(), 1) if "code_digits" in l)
print(json.dumps({"version": r.version, "dir": d, "accounts": len(rows) - 1, "groups": len(open(grp).read().splitlines()) - 1,
                  "sample_line": sample, "sample": rows[sample - 1], "digits_line": digits,
                  "digits": open(tpl).read().splitlines()[digits - 1].strip()}))
'''


def odoo_image_facts(cache: Path):
    if cache.exists():
        return json.loads(cache.read_text())
    for image in ODOO_IMAGES:
        r = subprocess.run(["docker", "run", "--rm", "--entrypoint", "python3", image, "-c", PROBE],
                           capture_output=True, text=True, timeout=120)
        if r.returncode == 0 and r.stdout.strip():
            facts = dict(json.loads(r.stdout.strip().splitlines()[-1]), image=image)
            cache.write_text(json.dumps(facts))
            return facts
    raise SystemExit("could not read l10n_lu from any Odoo image: " + ", ".join(ODOO_IMAGES))


def modules(repo: Path):
    """Every addon under odoo_addons/, with manifest facts and measured code facts."""
    out = []
    root_tests = list((repo / "tests").glob("*.py"))
    for manifest in sorted((repo / "odoo_addons").glob("*/__manifest__.py")):
        addon = manifest.parent
        m = ast.literal_eval(manifest.read_text())
        author = str(m.get("author") or "")
        origin = "OCA" if "Odoo Community" in author or "OCA" in author else "Eisledger"
        code_files = [p for p in addon.rglob("*.py") if "tests" not in p.parts]
        code = sum(len(p.read_text().splitlines()) for p in code_files)
        tests = sum(len(p.read_text().splitlines()) for p in addon.glob("tests/*.py"))
        if origin == "Eisledger":  # root tests are Eisledger's; count those that name this module exactly
            ref = re.compile(rf"(?<![\w]){re.escape(addon.name)}(?![\w])")
            tests += sum(len(p.read_text().splitlines()) for p in root_tests if ref.search(p.read_text()))
        text = "\n".join(p.read_text() for p in code_files)
        core = sorted(set(CORE.findall(text)))
        purpose = (str(m.get("summary") or "").strip() or str(m.get("name") or addon.name)).split("\n")[0]
        out.append({"name": addon.name, "origin": origin, "purpose": purpose, "depends": m.get("depends", []),
                    "code": code, "tests": tests, "core": core,
                    "sql": len(re.findall(r"cr\.execute\(", text)), "sudo": text.count("sudo()"),
                    "manifest": str(manifest.relative_to(repo))})
    return out


MAPPING = {
    "lede": "The PCN (Plan Comptable Normalisé) is Luxembourg's official chart: a hierarchy of codes. Odoo names every "
            "account by an internal id; an invoice line posts to that id. Standard Odoo links the two through the "
            "account code. Eisledger adds a layer used by its reports and its inspect tool.",
    "eisledger": [
        ("Override", "lu_pcn_code: an explicit PCN leaf for an account whose code does not follow the PCN.",
         ("odoo_addons/l10n_lu_ecdf_base/models/account_reporting.py", "lu_pcn_code = fields.Char")),
        ("Bank and cash default", "lu_default_pcn_code: computed for Odoo's generated bank (5130xx → 5131) and cash "
         "(5160xx → 516) accounts, from account type, company country and journals.",
         ("odoo_addons/l10n_lu_ecdf_base/models/account_reporting.py", "account.lu_default_pcn_code = '5131'")),
        ("Precedence", "An account's PCN code is its override, else its bank/cash default, else its own code.",
         ("odoo_addons/l10n_lu_ecdf_annual_accounts/models/account_context.py",
          "account.lu_pcn_code or account.lu_default_pcn_code or account.code")),
        ("Leaf match", "The code matches a PCN leaf if equal to it or the leaf followed only by zeros. Otherwise "
         "unmapped_code, or leaf_allocation_or_unclosed_balance_required for headings, 106* and 142.",
         ("odoo_addons/l10n_lu_ecdf_annual_accounts/services/annual_xml.py", "def _pcn_leaf")),
        ("Year profile", "Leaves come from the official annual-accounts field list for the year (CA_PLANCOMPTA-YEAR).",
         ("odoo_addons/l10n_lu_ecdf_annual_accounts/services/annual_xml.py", "load_profile('CA_PLANCOMPTA', year)")),
        ("At finish", "An account with no placement is flagged pcn_mapping_missing.",
         ("odoo_addons/l10n_lu_ecdf_annual_accounts/models/completion.py", "pcn_mapping_missing")),
    ],
    "assessment": [
        "Override: nothing in the product sets it; finish only suggests it. It is a second source of truth for one "
        "fact, and the agent once guessed a field that does not exist (l10n_lu_pcn_code). Renumbering custom accounts "
        "at onboarding would remove it.",
        "Bank and cash default: a real need (5130xx sits under the PCN heading 513, not a leaf), solved by a stored "
        "computed field that recomputes from journals. Correct codes set once at company setup would be simpler.",
        "Year profile: necessary for the annual-accounts filing, and only there; classification does not need it.",
    ],
}

PATCH = {
    "title": "OCA bank reconciliation: one local patch",
    "facts": [
        ("On import, OCA's account_reconcile_oca applies suggested matches without checking auto_reconcile eligibility, "
         "and references self instead of each record in its creation loop.",
         ("odoo_addons/OCA_RECONCILE_UPSTREAM.md", "There is one two-line local change")),
        ("The vendored OCA file is patched: its create hook returns early when eisledger_defer_oca_import_rules is set. "
         "All other vendored files are unmodified.",
         ("odoo_addons/account_reconcile_oca/models/account_bank_statement_line.py", "eisledger_defer_oca_import_rules")),
        ("eisledger_bank_reconcile sets that flag and runs its own guarded matching: locks, exact references, no "
         "ambiguous or cross-party match, same currency, OCA's own accounting methods.",
         ("odoo_addons/eisledger_bank_reconcile/models/bank_statement_line.py", "eisledger_defer_oca_import_rules=True")),
        ("Its tests cover import identity and rollback, not the matching rules or the patch.",
         ("odoo_addons/eisledger_bank_reconcile/tests/test_import_identity.py", "def test_native_import_identity_is_unique_per_journal")),
    ],
    "assessment": "Fragile on OCA updates: if the vendored code is refreshed without the two lines, OCA silently goes "
                  "back to auto-applying matches and Eisledger's matching runs on top. A test that imports lines and "
                  "checks OCA's hook did not run would catch it; the upstream bugs could be fixed at OCA.",
}
