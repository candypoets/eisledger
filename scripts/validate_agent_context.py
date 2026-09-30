"""Validate repository-owned agent instructions and skill resources."""

from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path


FRONTMATTER = re.compile(r"\A---\n(.*?)\n---\n", re.DOTALL)
MARKDOWN_LINK = re.compile(r"(?<!!)\[[^\]]+\]\(([^)]+)\)")


def _frontmatter(path: Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8")
    match = FRONTMATTER.match(text)
    if not match:
        raise ValueError(f"{path}: missing YAML frontmatter")

    values: dict[str, str] = {}
    for line in match.group(1).splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if ":" not in line:
            raise ValueError(f"{path}: malformed frontmatter line: {line!r}")
        key, value = line.split(":", 1)
        key = key.strip()
        value = value.strip()
        if not key or not value or key in values:
            raise ValueError(f"{path}: invalid frontmatter key: {key!r}")
        values[key] = value
    return values


def _validate_skill(skill_dir: Path) -> None:
    skill_file = skill_dir / "SKILL.md"
    if not skill_file.is_file():
        raise ValueError(f"{skill_dir}: missing SKILL.md")
    values = _frontmatter(skill_file)
    if set(values) != {"name", "description"}:
        raise ValueError(f"{skill_file}: frontmatter must contain only name and description")
    if values["name"] != skill_dir.name:
        raise ValueError(
            f"{skill_file}: skill name {values['name']!r} does not match directory"
        )
    if not re.fullmatch(r"[a-z0-9-]{1,63}", values["name"]):
        raise ValueError(f"{skill_file}: invalid skill name {values['name']!r}")


def _validate_links(root: Path) -> None:
    markdown_files = sorted((root / "skills").rglob("*.md"))
    markdown_files.extend(sorted((root / "agent_context").rglob("*.md")))
    markdown_files.extend(sorted((root / "odoo_addons").glob("*/knowledge/*.md")))
    for source in markdown_files:
        text = source.read_text(encoding="utf-8")
        for raw_target in MARKDOWN_LINK.findall(text):
            target = raw_target.strip().strip("<>").split("#", 1)[0]
            if not target or target.startswith(("/", "http://", "https://", "mailto:")):
                continue
            resolved = (source.parent / target).resolve()
            if not resolved.exists():
                raise ValueError(f"{source}: broken relative link {raw_target!r}")


def _validate_resource_manifest(root: Path) -> None:
    manifest = root / "skills" / "luxembourg-accounting" / "resources" / "index.yaml"
    if not manifest.is_file():
        raise ValueError(f"{manifest}: required resource manifest is missing")
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"{manifest}: must be JSON-compatible YAML: {exc}") from exc
    if data.get("manifest_version") != 1:
        raise ValueError(f"{manifest}: manifest_version must be 1")
    resources = data.get("resources")
    if not isinstance(resources, list):
        raise ValueError(f"{manifest}: resources list is missing")

    required = {"id", "path", "kind", "sha256", "scope", "status"}
    seen_ids: set[str] = set()
    for index, resource in enumerate(resources):
        if not isinstance(resource, dict) or not required.issubset(resource):
            raise ValueError(
                f"{manifest}: resource {index} must contain {sorted(required)}"
            )
        resource_id = resource["id"]
        if not isinstance(resource_id, str) or not resource_id or resource_id in seen_ids:
            raise ValueError(f"{manifest}: invalid or duplicate resource id {resource_id!r}")
        seen_ids.add(resource_id)

        target = (manifest.parent / resource["path"]).resolve()
        try:
            target.relative_to(root)
        except ValueError as exc:
            raise ValueError(f"{manifest}: resource escapes repository: {target}") from exc
        if not target.is_file():
            raise ValueError(f"{manifest}: resource does not exist: {target}")

        digest = hashlib.sha256(target.read_bytes()).hexdigest()
        if not re.fullmatch(r"[a-f0-9]{64}", str(resource["sha256"])):
            raise ValueError(f"{manifest}: invalid SHA-256 for {resource_id}")
        if digest != resource["sha256"]:
            raise ValueError(
                f"{manifest}: checksum mismatch for {resource_id}: {digest}"
            )


def _validate_runtime_operating_model(root: Path) -> None:
    runtime = root / "agent_context" / "AGENTS.md"
    normalized = " ".join(runtime.read_text(encoding="utf-8").split())
    required = {
        "client correspondent for exactly one tenant",
        "event-driven workflow engine performs accounting work",
        "Do not perform accounting operations",
        "Address the listed clientRequests",
        "in clarification_requests with the blocked event ID",
        "An abstention alone does not establish a missing fact",
        "Odoo owns all accounting calculations",
        "/workspace/archive/<category>/<fiscal-year>/",
        "/workspace/reports/<category>/<fiscal-year>/",
    }
    missing = sorted(snippet for snippet in required if snippet not in normalized)
    if missing:
        raise ValueError(
            f"{runtime}: missing tenant-agent operating model requirements: {missing}"
        )


def _validate_knowledge_catalogs(root: Path) -> None:
    seen = set()
    catalogs = sorted((root / "odoo_addons").glob("*/knowledge/index.json"))
    if not catalogs:
        raise ValueError("Missing localization knowledge catalogs")
    for path in catalogs:
        module = path.parent.parent.resolve()
        catalog = json.loads(path.read_text(encoding="utf-8"))
        if catalog.get("schema_version") != 1 or not isinstance(catalog.get("topics"), list):
            raise ValueError(f"{path}: invalid catalog schema")
        for topic in catalog["topics"]:
            name = topic.get("id", "")
            if not re.fullmatch(r"[a-z0-9-]+", name) or name in seen:
                raise ValueError(f"{path}: invalid or duplicate knowledge topic {name!r}")
            seen.add(name)
            if not topic.get("title") or not topic.get("scope") or not topic.get("documents"):
                raise ValueError(f"{path}: topic {name} needs title, scope and documents")
            for resource in topic["documents"]:
                target = (module / resource).resolve()
                if not target.is_relative_to(module) or not target.is_file():
                    raise ValueError(f"{path}: missing or escaping document {resource!r}")
                target.read_text(encoding="utf-8")
            for model, spec in topic.get("models", {}).items():
                if not re.fullmatch(r"[a-z0-9_.]+", model):
                    raise ValueError(f"{path}: invalid model {model!r}")
                for member in spec.get("fields", []) + spec.get("methods", []):
                    if not re.fullmatch(r"[a-z][a-z0-9_]*", member):
                        raise ValueError(f"{path}: invalid public member {member!r}")


def validate(root: Path) -> None:
    skills_dir = root / "skills"
    skill_dirs = sorted(path for path in skills_dir.iterdir() if path.is_dir())
    if not skill_dirs:
        raise ValueError(f"{skills_dir}: no repository skills found")
    for skill_dir in skill_dirs:
        _validate_skill(skill_dir)
    _validate_links(root)
    _validate_resource_manifest(root)
    _validate_runtime_operating_model(root)
    _validate_knowledge_catalogs(root)


def main() -> int:
    root = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
    try:
        validate(root)
    except (OSError, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 1
    print(f"validated {root / 'agent_context'} and {root / 'skills'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
