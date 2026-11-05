"""What the verifier found when it re-ran a skill from an engine (DECISIONS.md D108)."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Verdict = Literal["verified", "refuted"]
REASON_MAX = 1000


class Verification(BaseModel):
    """Only the Library writes this, on a verdict from its verifier; whatever an upload says about it is dropped."""

    model_config = ConfigDict(frozen=True)
    status: Verdict
    reason: str
    checked_at: datetime
    simulator: str
    # Numbers measured by the re-run, not copied from the skill.
    measured: dict[str, float] = Field(default_factory=dict)


class VerdictRequest(BaseModel):
    model_config = ConfigDict(frozen=True)
    skill_id: str = Field(min_length=1, max_length=96)
    status: Verdict
    reason: Annotated[str, StringConstraints(min_length=1, max_length=REASON_MAX)]
    simulator: Annotated[str, StringConstraints(min_length=1, max_length=60)]
    measured: dict[str, float] = Field(default_factory=dict, max_length=20)
