"""Generate or check the worker JSON Schema from the canonical typed contracts."""
import argparse
import json
from pathlib import Path

from eisledger.contracts import result_schema
from eisledger.result_handoff import handoff_schema


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1] / 'agent_context'
    for name, schema in [('result.schema.json',result_schema()),('result-handoff.schema.json',handoff_schema())]:
        path = root/name
        content = json.dumps(schema, indent=2) + "\n"
        if args.check:
            if path.read_text() != content:
                raise SystemExit("Agent schema is stale; run scripts/generate_result_schema.py")
        else:
            path.write_text(content)


if __name__ == "__main__":
    main()
