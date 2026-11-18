"""Reasoning calls kept as training examples for a self-hosted model that will replace Muse (DECISIONS.md D119)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models.sharing import Visibility

# "muse": a real call to the Meta Model API was made. "offline": the deterministic planner answered; no model call.
ExampleSource = Literal["muse", "offline"]
# What the outcome join found. "no_stored_outcome": nothing in the registry says how this call turned out.
OutcomeStatus = Literal["no_stored_outcome", "pending", "stored"]


class TrainingExample(BaseModel):
    model_config = ConfigDict(frozen=True)
    example_id: str
    created_at: datetime
    feature: str  # transfer_planner, scout, task_design, librarian
    kind: str  # the call's own label: propose, revise, scout, design, organize
    source: ExampleSource
    # True when the offline planner answered because the requested Muse call failed.
    fallback: bool = False
    model_id: str | None = None
    # The exact chat messages sent. For an offline example, the messages Muse would have been sent for the same input.
    messages: list[dict] = Field(default_factory=list)
    tools: list[dict] | None = None
    response_format: dict | None = None
    # The raw assistant message as returned (or the offline planner's answer); None when the call produced none.
    answer: dict | None = None
    latency_s: float | None = None
    calls: list[dict] = Field(default_factory=list)
    error: str | None = None
    run_id: str | None = None
    owner_id: str | None = None
    visibility: Visibility = "private"


class RunOutcome(BaseModel):
    model_config = ConfigDict(frozen=True)
    run_id: str
    run_type: str
    status: str
    succeeded: bool
    endpoint_error_m: float | None = None
    collision_count: int | None = None
    error: str | None = None
    visibility: Visibility


class SkillOutcome(BaseModel):
    model_config = ConfigDict(frozen=True)
    skill_id: str
    validated_in_sim: bool
    # The verifier's later verdict on a re-run; None while it has not checked the skill.
    verifier_status: Literal["verified", "refuted"] | None = None
    verifier_reason: str | None = None
    visibility: Visibility


class ExampleOutcome(BaseModel):
    """Only what the registry stores; nothing is inferred when a record is missing."""

    model_config = ConfigDict(frozen=True)
    status: OutcomeStatus
    run: RunOutcome | None = None
    skill: SkillOutcome | None = None
    # The run succeeded, saved a skill that passed simulation, and the verifier has not refuted it.
    simulation_verified: bool = False
