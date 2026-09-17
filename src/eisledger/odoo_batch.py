"""Sequential tenant RPCs with explicit results, no retries and no rollback claim."""
from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any, Callable


def _references(value: Any):
    if isinstance(value, dict):
        if "$ref" in value:
            if (set(value) - {"$ref", "path"} or not isinstance(value["$ref"], str)
                    or not isinstance(value.get("path", []), list)
                    or any(not isinstance(part, str) and not (type(part) is int and part >= 0)
                           for part in value.get("path", []))):
                raise ValueError("A result reference needs $ref and an optional key/index path")
            yield value["$ref"]
        else:
            for child in value.values():
                yield from _references(child)
    elif isinstance(value, list):
        for child in value:
            yield from _references(child)


def validate_plan(plan: Any, validate_call: Callable) -> list[dict]:
    """Validate the entire envelope before connecting or executing any step."""
    if not isinstance(plan, dict) or set(plan) != {"steps"}:
        raise ValueError('Batch plan must be an object containing only "steps"')
    steps = plan["steps"]
    if not isinstance(steps, list) or not steps:
        raise ValueError("Batch steps must be a nonempty array")
    seen = set()
    normalized = []
    for step in steps:
        if (not isinstance(step, dict) or set(step) - {"id", "model", "method", "args", "kwargs"}
                or not all(isinstance(step.get(key), str) for key in ("id", "model", "method"))):
            raise ValueError("Each step needs id, model, method and optional args/kwargs")
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,63}", step["id"]) or step["id"] in seen:
            raise ValueError("Step IDs must be distinct short identifiers")
        if not re.fullmatch(r"[A-Za-z_][\w.]*", step["model"]) or not re.fullmatch(r"[A-Za-z_]\w*", step["method"]):
            raise ValueError("Invalid model or method identifier")
        args, kwargs = step.get("args", []), step.get("kwargs", {})
        if not isinstance(args, list) or not isinstance(kwargs, dict):
            raise ValueError("Step args must be an array and kwargs an object")
        references = list(_references([args, kwargs]))
        if any(reference not in seen for reference in references):
            raise ValueError("References must name an earlier step, never a future or current step")
        if not references:
            validate_call(step["method"], args, kwargs)
        normalized.append({**step, "args": args, "kwargs": kwargs})
        seen.add(step["id"])
    return normalized


def load_plan(path: Path, validate_call: Callable) -> list[dict]:
    def reject_constant(_):
        raise ValueError("Non-finite JSON number")
    try:
        plan = json.loads(path.read_text(encoding="utf-8"), parse_constant=reject_constant)
        json.dumps(plan, allow_nan=False)  # Also catches exponent overflow such as 1e400.
    except (ValueError, UnicodeError):
        raise ValueError("Batch plan must be valid finite JSON; input contents suppressed") from None
    return validate_plan(plan, validate_call)


def _resolve(value: Any, results: dict):
    if isinstance(value, dict):
        if "$ref" in value:
            result = results[value["$ref"]]
            for part in value.get("path", []):
                if not ((isinstance(result, list) and type(part) is int)
                        or (isinstance(result, dict) and isinstance(part, str))):
                    raise ValueError("Result reference path does not match its returned value")
                try:
                    result = result[part]
                except (KeyError, IndexError):
                    raise ValueError("Result reference path was not returned; no dependent call made") from None
            return result
        return {key: _resolve(child, results) for key, child in value.items()}
    if isinstance(value, list):
        return [_resolve(child, results) for child in value]
    return value


def _diagnostic(exc: Exception, client) -> str:
    message = str(exc)
    credentials = getattr(client, "credentials", None)
    password = getattr(credentials, "password", None)
    if isinstance(password, str) and password:
        message = message.replace(password, "[redacted]")
    # Connection failures can contain URLs. No transport credentials in receipts.
    message = re.sub(r"https?://\S+", "[endpoint]", message)
    return message[:1500]


def run_batch(steps: list[dict], receipt: Path, client_factory: Callable,
              validate_call: Callable, emit: Callable = print,
              *, atomic_operation: bool = False) -> bool:
    """One-use receipt persists every result before a dependent operation starts.

    Odoo commits each RPC independently. A failed/unfinished RPC has an unknown
    outcome until read-back; earlier successes are not undone. Never auto-retry.
    """
    # The typed evidence command invokes one known atomic server operation.
    # This flag describes it; it never combines separate RPCs into a transaction.
    if atomic_operation and len(steps) != 1:
        raise ValueError("An atomic operation must be a single server call")
    digest = hashlib.sha256(json.dumps(steps, sort_keys=True, allow_nan=False).encode()).hexdigest()
    fd = os.open(receipt, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        directory_fd = os.open(receipt.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory_fd)  # Persist the one-use name before any RPC.
        finally:
            os.close(directory_fd)

        def record(event):
            line = json.dumps(event, ensure_ascii=False, allow_nan=False)
            stream.write(line + "\n")
            stream.flush()
            os.fsync(stream.fileno())
            emit(line)

        record({"status": "started", "plan_sha256": digest, "step_count": len(steps),
                "atomic": atomic_operation, "automatic_retry": False})
        client = None
        try:
            client = client_factory()
        except Exception as exc:
            record({"status": "failed", "outcome": "not_called",
                    "error_type": type(exc).__name__, "message": "Tenant client could not be initialized"})
            return False
        results = {}
        for step in steps:
            identity = {key: step[key] for key in ("id", "model", "method")}
            try:
                args = _resolve(step["args"], results)
                kwargs = _resolve(step["kwargs"], results)
                if not isinstance(args, list) or not isinstance(kwargs, dict):
                    raise ValueError("Resolved args must be an array and kwargs an object")
                validate_call(step["method"], args, kwargs)
            except ValueError as exc:
                record({**identity, "status": "failed", "outcome": "not_called",
                        "message": str(exc), "completed_steps": list(results)})
                return False
            record({**identity, "status": "running", "outcome": "unknown_until_result"})
            try:
                result = client.execute_kw(step["model"], step["method"], args, kwargs)
            except Exception as exc:
                record({**identity, "status": "failed", "outcome": "unknown_read_back_before_retry",
                        "error_type": type(exc).__name__, "message": _diagnostic(exc, client),
                        "completed_steps": list(results)})
                return False
            record({**identity, "status": "succeeded", "result": result})
            results[step["id"]] = result
        record({"status": "completed", "completed_steps": list(results)})
        return True
