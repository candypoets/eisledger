"""Operator CLI for professional review: staff reviewers, cases and assignment.

Run inside the orchestrator container, e.g.
  docker compose exec orchestrator python -m eisledger.review_admin reviewer-add --email a@eisledger.com --name "A. B."
Passwords are read from the terminal (or --password-stdin); the TOTP enrolment URI is
printed once to the operator's terminal and is never stored in logs.
"""
from __future__ import annotations

import argparse
import getpass
import json
import sys

from .config import Settings
from .odoo import OdooProvisioner
from .review_auth import totp_uri
from .review_service import ReviewError, ReviewService
from .store import Store
from .workspace import WorkspaceManager


def _service(settings: Settings) -> ReviewService:
    store = Store(settings.database_path)
    workspaces = WorkspaceManager(settings.data_root, settings.host_data_root, settings.workspace_uid,
                                  settings.workspace_gid, settings.vault_reader_gid)
    return ReviewService(settings, store, workspaces, OdooProvisioner(settings))


def _password(args) -> str:
    if args.password_stdin:
        return sys.stdin.readline().rstrip("\n")
    first = getpass.getpass("Reviewer password (12+ characters): ")
    if first != getpass.getpass("Repeat password: "):
        raise SystemExit("Passwords do not match")
    return first


def _print(value) -> None:
    print(json.dumps(value, indent=2, ensure_ascii=False, default=str))


def main(argv: list[str] | None = None, settings: Settings | None = None) -> int:
    parser = argparse.ArgumentParser(prog="eisledger-review-admin", description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    add = commands.add_parser("reviewer-add", help="Create a staff reviewer and print the TOTP enrolment URI once")
    add.add_argument("--email", required=True)
    add.add_argument("--name", required=True)
    add.add_argument("--title", default="Reviewing accountant")
    add.add_argument("--password-stdin", action="store_true")
    commands.add_parser("reviewers", help="List reviewers")
    for name, text in (("reviewer-disable", "Disable a reviewer and revoke their tokens"),
                       ("reviewer-enable", "Re-enable a reviewer"),
                       ("reviewer-reset-totp", "Issue a new TOTP secret (revokes tokens)"),
                       ("reviewer-password", "Set a new password")):
        command = commands.add_parser(name, help=text)
        command.add_argument("--email", required=True)
        if name == "reviewer-password":
            command.add_argument("--password-stdin", action="store_true")
    cases = commands.add_parser("cases", help="Sync paid orders into cases and list them")
    cases.add_argument("--state")
    open_case = commands.add_parser("case-open", help="Open an operator (courtesy/beta) case without a paid order")
    open_case.add_argument("--tenant", required=True)
    open_case.add_argument("--service", required=True, choices=["tva_annual", "year_end", "payroll_employee_month"])
    open_case.add_argument("--period", required=True, help="YYYY, or YYYY-MM for payroll")
    open_case.add_argument("--quantity", type=int, default=1)
    assign = commands.add_parser("assign", help="Assign a case to a reviewer (omit --reviewer to unassign)")
    assign.add_argument("--case", required=True)
    assign.add_argument("--reviewer")
    close = commands.add_parser("case-close", help="Close a case and release held client replies to the agent")
    close.add_argument("--case", required=True)
    commands.add_parser("sessions", help="List open edit sessions")
    end = commands.add_parser("session-end", help="Force-close an edit session (regenerates drafts, resumes jobs)")
    end.add_argument("--case", required=True)
    args = parser.parse_args(argv)
    review = _service(settings or Settings.from_env())
    try:
        if args.command == "reviewer-add":
            reviewer, secret = review.add_reviewer(args.email, args.name, args.title, _password(args))
            _print(reviewer)
            print("\nEnrol this in the reviewer's authenticator app now (shown once):")
            print(totp_uri(secret, reviewer["email"]))
        elif args.command == "reviewers":
            _print(review.list_reviewers())
        elif args.command in {"reviewer-disable", "reviewer-enable"}:
            review.update_reviewer(args.email, state="disabled" if args.command == "reviewer-disable" else "active")
            _print(review.reviewer_by_email(args.email))
        elif args.command == "reviewer-reset-totp":
            secret = review.update_reviewer(args.email, reset_totp=True)
            print("Enrol this in the reviewer's authenticator app now (shown once):")
            print(totp_uri(secret, args.email.strip().lower()))
        elif args.command == "reviewer-password":
            review.update_reviewer(args.email, password=_password(args))
            print("Password updated; failed-login lock cleared.")
        elif args.command == "cases":
            _print(review.admin_cases(args.state))
        elif args.command == "case-open":
            _print(review.open_case(args.tenant, args.service, args.period, args.quantity))
        elif args.command == "assign":
            _print(review.assign(args.case, args.reviewer))
        elif args.command == "case-close":
            _print(review.close_case(args.case))
        elif args.command == "sessions":
            with review.store.connect() as db:
                _print([dict(row) for row in db.execute("SELECT * FROM review_sessions WHERE state='open'")])
        elif args.command == "session-end":
            with review.store.connect() as db:
                session = db.execute("SELECT * FROM review_sessions WHERE case_id=? AND state='open'", (args.case,)).fetchone()
                case = db.execute("SELECT * FROM review_cases WHERE id=?", (args.case,)).fetchone()
            if not session:
                raise ReviewError("no_open_session")
            _print(review._close_session(dict(session), dict(case), None, "ended_by_operator", None))
    except (ReviewError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
