"""Codex prose adapter invoked only by the JS final correspondence handler.

It does not register results, alter buckets, or send mail. The JS handler owns
reply validation/publication and its durable disposition.
"""
from __future__ import annotations
import json
from pathlib import Path
import sys
from .tenant_workflow import run_correspondence


def main() -> None:
    config = json.loads(Path(sys.argv[1]).read_text())
    reply = run_correspondence(config["job"], Path(config["jobPath"]),
                               Path(config["workspace"]), config["snapshot"], session=config.get("session"))
    Path(config["outputPath"]).write_text(json.dumps(reply) + "\n")
    Path(config["outputPath"]).chmod(0o600)


if __name__ == "__main__":
    main()
