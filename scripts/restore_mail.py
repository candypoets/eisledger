#!/usr/bin/env python3
"""Restore the production mailbox interactively without exposing its password."""

import getpass
import imaplib
import json
import os
from pathlib import Path
import smtplib
import ssl
import subprocess
import tempfile
import time
import urllib.request


ROOT = Path(__file__).resolve().parents[1]


def main():
    os.chdir(ROOT)
    if not os.isatty(0):
        raise SystemExit("Run this command in your terminal for a hidden password prompt.")
    target = ROOT / ".env"
    if target.exists():
        raise SystemExit("A .env already exists; review it before restoring mail.")
    container = json.loads(subprocess.check_output(
        ["docker", "inspect", "eisledger-orchestrator-1"]
    ))[0]
    values = dict(item.split("=", 1) for item in container["Config"]["Env"]
                  if item.startswith("EISLEDGER_"))
    values["EISLEDGER_PORT"] = container["HostConfig"]["PortBindings"]["8080/tcp"][0]["HostPort"]
    values.update({
        "EISLEDGER_MAIL_MODE": "imap_smtp",
        "EISLEDGER_IMAP_HOST": "mail.privateemail.com",
        "EISLEDGER_IMAP_PORT": "993",
        "EISLEDGER_IMAP_TLS_MODE": "implicit",
        "EISLEDGER_SMTP_HOST": "mail.privateemail.com",
        "EISLEDGER_SMTP_PORT": "465",
        "EISLEDGER_SMTP_TLS_MODE": "implicit",
        "EISLEDGER_MAIL_USERNAME": "eisledger@eisledger.example",
        "EISLEDGER_MAIL_SENDER": "eisledger@eisledger.example",
        "EISLEDGER_IMAP_MAILBOX": "INBOX",
        "EISLEDGER_MAIL_AUTHENTICATION_MODE": "authentication_results",
        "EISLEDGER_MAIL_TRUSTED_AUTHSERV_IDS": "asp-relay-pe.jellyfish.systems",
        # Existing receiver configuration verified in acceptance/live/.env.
        "EISLEDGER_MAIL_AUTH_RESULTS_RECEIVER_GUARANTEE": "receiver_strips_forged",
    })
    password = getpass.getpass("Password for eisledger@eisledger.example (hidden): ")
    if not password or "\n" in password or "\r" in password:
        raise SystemExit("A nonempty, single-line password is required.")
    print("Checking IMAP and SMTP authentication; no test message will be sent...")
    try:
        with imaplib.IMAP4_SSL("mail.privateemail.com", 993, timeout=20) as client:
            client.login(values["EISLEDGER_MAIL_USERNAME"], password)
            status, _ = client.select("INBOX", readonly=True)
            if status != "OK":
                raise RuntimeError("INBOX unavailable")
        with smtplib.SMTP_SSL("mail.privateemail.com", 465,
                              context=ssl.create_default_context(), timeout=20) as client:
            client.login(values["EISLEDGER_MAIL_USERNAME"], password)
    except Exception:
        raise SystemExit("Mailbox authentication failed. Configuration was not changed.") from None
    values["EISLEDGER_MAIL_PASSWORD"] = password
    # Single-quoted dotenv values prevent interpolation of password characters.
    def quote(value):
        return "'" + value.replace("\\", "\\\\").replace("'", "\\'") + "'"
    descriptor, name = tempfile.mkstemp(prefix=".mail-restore-", dir=ROOT)
    temporary = Path(name)
    try:
        with os.fdopen(descriptor, "w") as output:
            output.write("# Production settings. Contains credentials; keep private.\n")
            for key, value in sorted(values.items()):
                output.write(f"{key}={quote(value)}\n")
        environment = {key: value for key, value in os.environ.items()
                       if not key.startswith("EISLEDGER_")}
        command = ["docker", "compose", "--env-file", str(temporary)]
        result = subprocess.run(command + ["config", "--format", "json"],
                                env=environment, capture_output=True)
        if result.returncode:
            raise SystemExit("Compose validation failed; configuration was not changed.")
        rendered = json.loads(result.stdout)["services"]["orchestrator"]["environment"]
        if any(str(rendered.get(key)) != value for key, value in values.items()
               if key in rendered):
            raise SystemExit("Configuration round-trip failed; nothing was deployed.")
        # Do not overwrite configuration created concurrently.
        os.link(temporary, target)
        print("Saved private .env (mode 0600). Restoring the existing orchestrator image...")
        subprocess.run(["docker", "compose", "--env-file", str(target),
                        "up", "-d", "--no-deps", "--no-build", "orchestrator"],
                       env=environment, check=True)
    finally:
        temporary.unlink(missing_ok=True)
    for _ in range(45):
        try:
            with urllib.request.urlopen(
                f"http://127.0.0.1:{values['EISLEDGER_PORT']}/health", timeout=3
            ) as response:
                mail = json.load(response)["mail"]
            if mail["mode"] == "imap_smtp" and mail["running"] and mail["last_success_at"]:
                print("Mailbox polling restored. Last successful poll:", mail["last_success_at"])
                return
        except (OSError, ValueError, KeyError):
            pass
        time.sleep(2)
    raise SystemExit("Configuration saved, but successful polling is not yet confirmed. Check /health.")


if __name__ == "__main__":
    main()
