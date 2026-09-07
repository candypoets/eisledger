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
        "primary accounting operator",
        "administrator-equivalent access",
        "Payroll is an ordinary accounting workflow",
        "Do not wait for a pre-certified or independently validated payroll ruleset",
        "Human review occurs after",
        "A blocker for one employee does not block supported payroll work for the others",
        "/workspace/archive/<category>/<fiscal-year>/",
        "/workspace/reports/<category>/<fiscal-year>/",
        "use `undated` in place of the year",
        "The vault will surface these items under **Needs dating**",
        "/workspace/archive/payroll_social/<fiscal-year>/<period>/",
        "/workspace/reports/payroll_social/<fiscal-year>/<period>/",
        "Only the preserved AGM minutes may establish dividend and withholding amounts",
        "financial year whose result the AGM allocates",
    }
    missing = sorted(snippet for snippet in required if snippet not in normalized)
    if missing:
        raise ValueError(
            f"{runtime}: missing tenant-agent operating model requirements: {missing}"
        )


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
