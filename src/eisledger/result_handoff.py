"""Compact model handoff of a complete, checksum-bound result file."""
import json
from pathlib import Path
from typing import Literal
from pydantic import Field, field_validator
from .contracts import StrictModel, Evidence
from .filing_preparation import verified_bytes


class ResultHandoff(StrictModel):
    schema_version: Literal[1]
    result_path: str = Field(min_length=1, max_length=500)
    sha256: str = Field(pattern=r'^[0-9a-f]{64}$')

    @field_validator('result_path')
    @classmethod
    def internal_file(cls, value):
        path = Evidence(path=value,sha256='0'*64).path
        if not path.startswith('internal/'):
            raise ValueError('Complete result must be retained in private internal evidence')
        return path


def handoff_schema():
    result = ResultHandoff.model_json_schema()
    result['$schema']='https://json-schema.org/draft/2020-12/schema'
    return result


def resolve_handoff(final: Path, workspace: Path):
    """Preserve the receipt, then let the unchanged full-result validator assess it."""
    if final.is_symlink():
        raise ValueError('Handoff must be a regular private job file')
    handoff = ResultHandoff.model_validate_json(final.read_bytes())
    payload = verified_bytes(workspace,Evidence(path=handoff.result_path,sha256=handoff.sha256))
    if len(payload)>4*1024*1024 or not isinstance(json.loads(payload),dict):
        raise ValueError('Complete result must be a bounded JSON object')
    receipt = final.with_name(final.stem+'.handoff.json')
    with receipt.open('xb') as output:
        output.write(final.read_bytes())
    final.write_bytes(payload)
