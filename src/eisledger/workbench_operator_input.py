"""Retain exact operator stdin bytes for the existing file-based CLI boundary."""
from __future__ import annotations

import os
from pathlib import Path
import tempfile

from .odoo_evidence import MAX_JSON_BYTES, read_json_bytes
from .workbench_artifacts import private_path


STDIN_ARGUMENTS = {
    'inspect': 'query_file', 'apply': 'plan', 'intake': 'decisions',
    'source-audit': 'plan', 'result-compose': 'decisions',
    'match-bank': 'selection', 'reconcile-items': 'selection',
}


def retain_stdin(workspace: Path, destination: Path, stream) -> Path:
    """Publish validated bytes atomically, privately, durably and without reuse.

    No classification, source substitution or accounting operation occurs here.
    The existing command subsequently loads this exact ordinary file.
    """
    target = private_path(workspace, destination)
    if target.exists():
        raise FileExistsError('Operator input destination exists; choose a new immutable path')
    raw = stream.read(MAX_JSON_BYTES + 1)
    if isinstance(raw, str):
        # Normal CLI stdin is binary. Embedded/text-only callers have no source
        # byte encoding; UTF-8 explicitly defines their retained evidence bytes.
        try:
            raw = raw.encode('utf-8')
        except UnicodeError:
            raise ValueError('Operator stdin must provide UTF-8 JSON; contents suppressed') from None
    if not isinstance(raw, (bytes, bytearray)):
        raise ValueError('Operator stdin must provide JSON bytes or UTF-8 text; contents suppressed')
    read_json_bytes(raw, dict)
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    # Recheck after directory creation; never replace any existing destination.
    target = private_path(workspace, destination)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=target.parent, prefix='.operator-input-', delete=False) as output:
            temporary = Path(output.name)
            os.fchmod(output.fileno(), 0o600)
            output.write(raw)
            output.flush()
            os.fsync(output.fileno())
        os.link(temporary, target)  # Atomic no-overwrite publication on this filesystem.
        temporary.unlink()
        temporary = None
        directory = os.open(target.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return target


def route_stdin(args, parser, workspace: Path, stream) -> None:
    """Check argument routing before reading input or opening a native client."""
    name = STDIN_ARGUMENTS.get(args.command)
    if name is None:
        return
    selected = getattr(args, name, None) == Path('-')
    destination = args.input_save
    if selected != bool(destination):
        parser.error("JSON stdin '-' requires --input-save; --input-save requires '-'")
    if not selected:
        return
    if args.command == 'intake' and args.prepare:
        parser.error('Intake preparation has no decisions input')
    if args.command == 'source-audit' and args.template:
        parser.error('Template generation has no plan input')
    setattr(args, name, retain_stdin(workspace, destination, stream))
