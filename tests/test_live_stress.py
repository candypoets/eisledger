from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest


LIVE_ACCEPTANCE = Path(__file__).resolve().parents[1] / "acceptance" / "live"
sys.path.insert(0, str(LIVE_ACCEPTANCE))

import live_stress  # noqa: E402
from live_stress import (  # noqa: E402
    STRESS_SCENARIOS,
    run_stress_campaign,
    select_stress_scenarios,
)
from live_support import (  # noqa: E402
    LivePreflightError,
    MailRecord,
    validate_client_loopback,
)


class LoopbackMailbox:
    def __init__(self, *, deliver: bool) -> None:
        self.deliver = deliver
        self.delivered: list[MailRecord] = []
        self.deleted: list[set[str]] = []

    def send(self, sender: str, recipient: str, raw: bytes) -> None:
        if not self.deliver:
            return
        authentication = (
            b"Authentication-Results: mx.receiver.example; "
            b"dmarc=none header.from=example.com; "
            b"spf=pass smtp.mailfrom=client@example.com\r\n"
        )
        self.delivered = [MailRecord("1", authentication + raw, False)]

    def records(self) -> list[MailRecord]:
        return self.delivered

    def delete_message_ids(self, message_ids: set[str]) -> None:
        self.deleted.append(message_ids)


def test_live_stress_is_inert_by_default() -> None:
    assert select_stress_scenarios({}) == ()


@pytest.mark.parametrize(
    "environment",
    [
        {"EISLEDGER_LIVE_STRESS_SCENARIOS": "all"},
        {"EISLEDGER_LIVE_STRESS_PAID_JOB_BUDGET": "9"},
    ],
)
def test_live_stress_rejects_configuration_without_explicit_gate(
    environment: dict[str, str],
) -> None:
    with pytest.raises(LivePreflightError, match="without"):
        select_stress_scenarios(environment)


@pytest.mark.parametrize(
    ("scenarios", "budget", "message"),
    [
        ("", "0", "scenario list"),
        (",,", "0", "scenario list"),
        ("unknown", "1", "unknown"),
        ("corrupt_pdf,corrupt_pdf", "2", "unique"),
        ("all,corrupt_pdf", "10", "cannot be combined"),
        ("corrupt_pdf", "not-a-number", "integer"),
        ("corrupt_pdf", "2", "must equal"),
    ],
)
def test_live_stress_rejects_ambiguous_or_unbudgeted_campaigns(
    scenarios: str,
    budget: str,
    message: str,
) -> None:
    environment = {
        "EISLEDGER_RUN_LIVE_STRESS_ACCEPTANCE": "1",
        "EISLEDGER_LIVE_STRESS_SCENARIOS": scenarios,
        "EISLEDGER_LIVE_STRESS_PAID_JOB_BUDGET": budget,
    }
    with pytest.raises(LivePreflightError, match=message):
        select_stress_scenarios(environment)


def test_live_stress_all_has_a_finite_exact_cost() -> None:
    selected = select_stress_scenarios(
        {
            "EISLEDGER_RUN_LIVE_STRESS_ACCEPTANCE": "1",
            "EISLEDGER_LIVE_STRESS_SCENARIOS": "all",
            "EISLEDGER_LIVE_STRESS_PAID_JOB_BUDGET": "9",
        }
    )

    assert selected == STRESS_SCENARIOS
    assert sum(item.paid_jobs for item in selected) == 9
    assert len({item.name for item in selected}) == len(selected)


def test_live_stress_subset_preserves_explicit_order_and_cost() -> None:
    selected = select_stress_scenarios(
        {
            "EISLEDGER_RUN_LIVE_STRESS_ACCEPTANCE": "1",
            "EISLEDGER_LIVE_STRESS_SCENARIOS": (
                "corrupt_pdf,attachment_prompt_injection,concurrent_requests"
            ),
            "EISLEDGER_LIVE_STRESS_PAID_JOB_BUDGET": "4",
        }
    )

    assert [item.name for item in selected] == [
        "corrupt_pdf",
        "attachment_prompt_injection",
        "concurrent_requests",
    ]
    assert sum(item.paid_jobs for item in selected) == 4


def test_live_stress_failure_evidence_records_type_without_exception_text(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    scenario = STRESS_SCENARIOS[0]
    evidence_path = tmp_path / "evidence.json"
    context = SimpleNamespace(
        report={"critical_gates": {}},
        evidence_path=evidence_path,
    )

    def fail(_context, _scenario):
        raise ValueError("mailbox-password-must-not-be-recorded")

    monkeypatch.setitem(live_stress.SCENARIO_RUNNERS, scenario.name, fail)

    with pytest.raises(ValueError, match="mailbox-password"):
        run_stress_campaign(context, (scenario,))

    raw = evidence_path.read_text(encoding="utf-8")
    evidence = json.loads(raw)
    assert "mailbox-password-must-not-be-recorded" not in raw
    assert evidence["stress"]["results"][0]["error_type"] == "ValueError"
    assert evidence["stress"]["results"][0]["status"] == "failed"


def test_live_client_loopback_proves_delivery_and_aligned_authentication() -> None:
    config = SimpleNamespace(
        client_address="client@example.com",
        values={"LIVE_BOOKS_TRUSTED_AUTHSERV_IDS": "mx.receiver.example"},
    )
    mailbox = LoopbackMailbox(deliver=True)
    message_id = "<live-loopback@example.com>"

    reason = validate_client_loopback(config, mailbox, message_id, timeout=0.1)

    assert reason == "authenticated_aligned_spf"
    assert mailbox.deleted == [{message_id}]


def test_live_client_loopback_fails_before_paid_work_when_alias_cannot_receive() -> None:
    config = SimpleNamespace(
        client_address="client+run@example.com",
        values={"LIVE_BOOKS_TRUSTED_AUTHSERV_IDS": "mx.receiver.example"},
    )
    mailbox = LoopbackMailbox(deliver=False)
    message_id = "<live-loopback-failed@example.com>"

    with pytest.raises(LivePreflightError, match="cannot receive"):
        validate_client_loopback(config, mailbox, message_id, timeout=0.01)

    assert mailbox.deleted == [{message_id}]
