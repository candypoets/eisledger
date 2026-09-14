"""Read-only discovery of guidance shipped by the installed localization.

Catalogs are module files, never tenant-authored records. Tenant facts remain
ordinary Odoo records and are deliberately separate from this documentation.
"""
import hashlib
import json
from pathlib import Path

from odoo import api, models
from odoo.exceptions import UserError
from odoo.modules.module import get_module_path


def read_resource(module_path, relative_path):
    root = Path(module_path).resolve()
    path = (root / relative_path).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError("Knowledge resource must be a file inside its module")
    return path.read_bytes()


class AccountingKnowledge(models.AbstractModel):
    _name = "eisledger.accounting.knowledge"
    _description = "Installed accounting guidance and capability discovery"

    @api.model
    def describe(self, topic=None):
        """List topics, or read one topic with actual registry capabilities.

        No setup, calculation, posting, or other mutation is performed. A topic
        documents capabilities; its presence does not prove their applicability
        to a particular transaction, period, or employee.
        """
        topics = {}
        errors = []
        modules = self.env["ir.module.module"].search_read(
            [("state", "in", ["installed", "to upgrade", "to remove"])],
            ["name", "state", "latest_version", "installed_version"],
            order="name",
        )
        for module in modules:
            module_path = get_module_path(module["name"], display_warning=False)
            if not module_path or not (Path(module_path) / "knowledge/index.json").is_file():
                continue
            try:
                catalog = json.loads(read_resource(module_path, "knowledge/index.json"))
                if catalog["schema_version"] != 1:
                    raise ValueError("Unsupported knowledge catalog schema")
                for item in catalog["topics"]:
                    if item["id"] in topics:
                        raise ValueError("Duplicate knowledge topic: " + item["id"])
                    topics[item["id"]] = (module, module_path, item)
            except (OSError, ValueError, KeyError, TypeError) as exc:
                errors.append({"module": module["name"], "error": str(exc)})
        if errors:
            raise UserError("Invalid installed knowledge catalogs: " + json.dumps(errors))
        if topic is not None and topic not in topics:
            raise UserError("Unknown or unavailable knowledge topic. Run knowledge without a topic.")
        selected = [topic] if topic is not None else sorted(topics)
        result = {"schema_version": 1, "company_id": self.env.company.id, "topics": []}
        for key in selected:
            module, module_path, item = topics[key]
            # Odoo 17's field names are reversed: latest_version is the DB
            # version, installed_version is the manifest version on disk.
            entry = {
                "id": key, "title": item["title"], "module": module["name"],
                "module_state": module["state"],
                "database_version": module["latest_version"],
                "code_version": module["installed_version"],
                "upgrade_pending": module["state"] != "installed" or
                    module["latest_version"] != module["installed_version"],
                "scope": item["scope"],
            }
            if topic is not None:
                entry["documents"] = []
                for resource in item["documents"]:
                    try:
                        content = read_resource(module_path, resource)
                        entry["documents"].append({
                            "resource": module["name"] + "/" + resource,
                            "sha256": hashlib.sha256(content).hexdigest(),
                            "text": content.decode("utf-8"),
                        })
                    except (OSError, ValueError, UnicodeError) as exc:
                        raise UserError("Unavailable knowledge document: " + resource) from exc
                entry["models"] = {}
                for name, spec in item.get("models", {}).items():
                    if name not in self.env:
                        entry["models"][name] = {"available": False}
                        continue
                    model = self.env[name]
                    requested = spec.get("fields", [])
                    available = [field for field in requested if field in model._fields]
                    entry["models"][name] = {
                        "available": True,
                        "fields": model.fields_get(available, attributes=[
                            "string", "help", "type", "selection", "relation", "required",
                        ]) if available else {},
                        "missing_fields": sorted(set(requested) - set(available)),
                        "methods": {method: callable(getattr(model, method, None))
                                    for method in spec.get("methods", [])},
                    }
            result["topics"].append(entry)
        return result
