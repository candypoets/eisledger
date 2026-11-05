"""Validate the staged pipeline's prompt templates in agent_context/pipeline/."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path


# Templates the pipeline loads (src/eisledger/pipeline/prompt.py, runner.py).
TEMPLATES = ("PROMPT.md", "preamble.md", "company.md", "documents.md", "reply.md")
SESSION_SCHEMA = "session-final.schema.json"
FIELD = re.compile(r"\{([a-z_]+)\}")
MARKDOWN_LINK = re.compile(r"(?<!!)\[[^\]]+\]\(([^)]+)\)")


def _validate_templates(context: Path) -> None:
    for name in TEMPLATES:
        path = context / name
        if not path.is_file():
            raise ValueError(f"{path}: required pipeline template is missing")
        text = path.read_text(encoding="utf-8")
        if not text.strip():
            raise ValueError(f"{path}: template is empty")
        for raw_target in MARKDOWN_LINK.findall(text):
            target = raw_target.strip().strip("<>").split("#", 1)[0]
            if not target or target.startswith(("/", "http://", "https://", "mailto:")):
                continue
            if not (path.parent / target).resolve().exists():
                raise ValueError(f"{path}: broken relative link {raw_target!r}")
    prompt = (context / "PROMPT.md").read_text(encoding="utf-8")
    for field in ("preamble", "story_id", "story", "progress", "reference"):
        if field not in FIELD.findall(prompt):
            raise ValueError(f"{context / 'PROMPT.md'}: missing {{{field}}} placeholder")


def _validate_session_schema(context: Path) -> None:
    path = context / SESSION_SCHEMA
    try:
        schema = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"{path}: unreadable session schema: {exc}") from exc
    status = schema.get("properties", {}).get("status", {})
    if (schema.get("type") != "object" or schema.get("additionalProperties") is not False
            or set(status.get("enum", ())) != {"done", "cannot"}
            or not {"status", "reason"}.issubset(schema.get("required", ()))):
        raise ValueError(f"{path}: must be a closed object with status done|cannot and reason")


def validate(root: Path) -> None:
    context = root / "agent_context" / "pipeline"
    if not context.is_dir():
        raise ValueError(f"{context}: pipeline prompt directory is missing")
    _validate_templates(context)
    _validate_session_schema(context)


def main() -> int:
    root = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
    try:
        validate(root)
    except (OSError, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 1
    print(f"validated {root / 'agent_context' / 'pipeline'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
