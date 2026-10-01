"""Internal pass handoffs, never client-facing accounting results."""
from typing import Literal

from pydantic import BaseModel, ConfigDict

from .contracts import Evidence, OdooRecordReference


class WorkflowCheckpoint(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)

    phase: Literal['process', 'reconcile']
    completed: list[str]
    records: list[OdooRecordReference]
    evidence: list[Evidence]
    affected_periods: list[str]
    unresolved: list[str]
    preparation_handoff: list[str]


def validate_checkpoint(value, phase):
    checkpoint = WorkflowCheckpoint.model_validate(value)
    if checkpoint.phase != phase:
        raise ValueError('Workflow checkpoint phase mismatch')
    return checkpoint
