"""Inventory contracts without importing Odoo or executing addon code.

AST references are discovery evidence, not automatically certified semantics.
The optional installed snapshot is collected only from a manifest-owned lab DB.
"""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]


def expression(node):
    try:
        return ast.literal_eval(node)
    except (ValueError, TypeError):
        return {"expression": ast.unparse(node)}


def source_inventory(root=ROOT):
    models = {}
    files = {}
    for path in sorted((root / "odoo_addons").glob("*/**/*.py")):
        if any(part in {"tests", "migrations", "__pycache__"} for part in path.parts):
            continue
        raw = path.read_bytes()
        tree = ast.parse(raw)
        rel = str(path.relative_to(root))
        files[rel] = hashlib.sha256(raw).hexdigest()
        for cls in (n for n in tree.body if isinstance(n, ast.ClassDef)):
            attrs = {t.id: n.value for n in cls.body if isinstance(n, ast.Assign)
                     for t in n.targets if isinstance(t, ast.Name)}
            names = expression(attrs.get("_name", attrs.get("_inherit", ast.Constant(None))))
            if isinstance(names, str):
                names = [names]
            if not isinstance(names, list):
                continue
            for name in names:
                model = models.setdefault(name, {"extensions": [], "fields": {}, "methods": {}})
                model["extensions"].append({"path": rel, "line": cls.lineno,
                    "constraints": expression(attrs["_sql_constraints"]) if "_sql_constraints" in attrs else []})
                for field, value in attrs.items():
                    if isinstance(value, ast.Call) and isinstance(value.func, ast.Attribute) and isinstance(value.func.value, ast.Name) and value.func.value.id == "fields":
                        model["fields"].setdefault(field, []).append({"type": value.func.attr,
                            "args": [expression(x) for x in value.args],
                            "options": {x.arg: expression(x.value) for x in value.keywords if x.arg},
                            "path": rel, "line": value.lineno})
                for method in (n for n in cls.body if isinstance(n, ast.FunctionDef)):
                    model["methods"].setdefault(method.name, []).append({
                        "path": rel, "line": method.lineno, "end_line": method.end_lineno,
                        "signature": ast.unparse(method.args), "doc": ast.get_docstring(method),
                        "decorators": [ast.unparse(x) for x in method.decorator_list],
                        "calls": sorted({ast.unparse(x.func) for x in ast.walk(method) if isinstance(x, ast.Call)}),
                        "rpc_candidate": not method.name.startswith("_")})
    topics = []
    for path in sorted((root / "odoo_addons").glob("*/knowledge/index.json")):
        for topic in json.loads(path.read_text())["topics"]:
            topics.append({**topic, "module": path.parent.parent.name,
                "documents": [{"path": str((path.parent.parent / doc).relative_to(root)),
                    "sha256": hashlib.sha256((path.parent.parent / doc).read_bytes()).hexdigest()}
                    for doc in topic["documents"]]})
    return {"schema_version": 1, "source_commit": subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=root, text=True).strip(),
        "models": models, "files": files, "topics": topics,
        "limitations": ["Source is this worktree, not proof of installed implementation parity.",
            "Call graphs are syntactic; prerequisites and effects need semantic review.",
            "Inherited core Odoo behavior is not completely defined by these addon sources."]}


def installed_inventory(manifest, source):
    m = json.loads(manifest.read_text())
    if m.get("phase") != "ready" or m.get("createdBy") != "jev-branching-lab":
        raise ValueError("Ready disposable lab manifest required")
    root = Path(m["root"]).resolve()
    if root.parent != Path("/srv") or not root.name.startswith("eisledger-jev-disposable-") or not Path(m["secret"]).resolve().is_relative_to(root):
        raise ValueError("Lab ownership mismatch")
    sys.path.insert(0, str(ROOT / "src"))
    from eisledger.odoo import OdooClient, OdooCredentials
    client = OdooClient(OdooCredentials.from_file(Path(m["secret"]),
        expected_tenant_id=m["tenant"], expected_database=m["database"]))
    def read(model, method, args, kwargs=None):
        return client.execute_kw(model, method, args, {
            **(kwargs or {}), "context": {"allowed_company_ids": [m["companyId"]]}})
    modules = read("ir.module.module", "search_read", [[["state", "=", "installed"]]],
        {"fields": ["name", "installed_version"], "order": "name"})
    registry = read("ir.model", "search_read", [[]], {"fields": ["model", "name", "transient"], "order": "model"})
    names = {r["model"] for r in registry}
    # Capture the full installed registry, including core models with no local
    # extension. Workflow relevance is selected later, never assumed from addons.
    relevant = names
    fields = {name: read(name, "fields_get", [], {"attributes": ["type", "string", "help",
        "required", "readonly", "relation", "selection", "domain", "store"]})
        for name in sorted(relevant & names)}
    # Configuration only, from a fresh synthetic DB. No client records or secrets.
    config = {}
    for name, columns in {
        "account.tax": ["name", "description", "type_tax_use", "amount_type", "amount", "company_id", "tax_group_id"],
        "account.fiscal.position": ["name", "company_id", "country_id", "country_group_id", "vat_required"],
        "account.journal": ["name", "code", "type", "company_id"],
    }.items():
        if name in fields:
            columns = [c for c in columns if c in fields[name]]
            domain = [["company_id", "=", m["companyId"]]] if "company_id" in fields[name] else []
            config[name] = read(name, "search_read", [domain], {"fields": columns, "order": "id"})
    return {"tenant": m["tenant"], "database": m["database"], "modules": modules,
        "registry": registry, "fields": fields, "configuration": config,
        "source_models_not_installed": sorted(set(source["models"]) - names),
        "method_availability": "Not inferred from fields_get; source/deployment parity still requires validation."}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--manifest", type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    source = source_inventory()
    (args.out / "source.json").write_text(json.dumps(source, indent=2) + "\n")
    if args.manifest:
        installed = installed_inventory(args.manifest, source)
        (args.out / "installed.json").write_text(json.dumps(installed, indent=2) + "\n")
    print(json.dumps({"source_models": len(source["models"]), "topics": len(source["topics"])}))


if __name__ == "__main__":
    main()
