"""Run records: every simulated job, its typed progress events, and its results."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models.sharing import ComputedOn, Visibility
from app.models.verification import Verification

RunStatus = Literal[
    "queued",
    "profiling",
    "retrieving",
    "checking",
    "proposing",
    "planning",
    "simulating",
    "selecting",
    "executing",
    "verifying",
    "publishing",
    "succeeded",
    "failed",
]
TERMINAL_STATUSES: frozenset[str] = frozenset({"succeeded", "failed"})

RunType = Literal["motion_check", "discover", "transfer", "benchmark", "real_replay"]


class RunEvent(BaseModel):
    model_config = ConfigDict(frozen=True)
    at: datetime
    status: RunStatus
    message: str
    data: dict = Field(default_factory=dict)


class RunRecord(BaseModel):
    model_config = ConfigDict(frozen=True)
    run_id: str
    run_type: RunType
    status: RunStatus
    source_robot_id: str | None = None
    target_robot_id: str | None = None
    skill_id: str | None = None
    task_seed: int
    planner: str
    model_used: str | None = None
    simulator: str
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None
    wall_clock_seconds: float | None = None
    simulated_seconds: float | None = None
    collision_count: int | None = None
    endpoint_error_m: float | None = None
    candidate_summaries: list[dict] = Field(default_factory=list)
    results: dict = Field(default_factory=dict)
    artifacts: dict[str, str] = Field(default_factory=dict)
    events: list[RunEvent] = Field(default_factory=list)
    error: str | None = None
    # Display name of the signed-in user who started the run; None when sign-in is off.
    started_by: str | None = None
    # Private workspaces (models/sharing.py). owner_id lives in the registry column, never in payloads or responses;
    # `mine` is filled per viewer by the API. Records saved before accounts read as public.
    visibility: Visibility = "public"
    owner_id: str | None = Field(default=None, exclude=True)
    mine: bool = False
    # Who made it public (their public display name) and when; None while private or for work from before accounts.
    published_by: str | None = None
    published_at: datetime | None = None
    computed_on: ComputedOn = "this_server"
    verification: Verification | None = None


class MotionCheckRequest(BaseModel):
    model_config = ConfigDict(frozen=True)
    target: tuple[float, float, float] | None = Field(
        default=None, description="EE target in the robot base frame (m)"
    )
    seed: int = Field(default=7, ge=0, le=2**31 - 1)

    def validated_target(self, default: tuple[float, float, float]) -> tuple[float, float, float]:
        target = self.target or default
        x, y, z = target
        if not (-1.2 <= x <= 1.2 and -1.2 <= y <= 1.2 and 0.02 <= z <= 1.4):
            raise ValueError("target must lie within |x|,|y| <= 1.2 m and 0.02 <= z <= 1.4 m")
        return target


class DiscoverRequest(BaseModel):
    model_config = ConfigDict(frozen=True)
    robot_id: str = "panda_01"
    scene_seed: int = Field(default=42, ge=0, le=2**31 - 1)
    # A key of task_families.TASK_TYPES (built in or designed); checked by the endpoint so the error names the choices.
    task_family: str = Field(default="wall_reach_v1", max_length=64)
    # Save the verified skill with the run (the Lab's direct-learning case); otherwise POST /api/skills saves it.
    publish: bool = False


class TransferRequest(BaseModel):
    model_config = ConfigDict(frozen=True)
    source_skill_id: str
    target_robot_id: str = "ur5e_01"
    scene_seed: int | None = Field(
        default=None, ge=0, le=2**31 - 1,
        description="None = the capsule's own scene; otherwise a new scene from this seed",
    )
    reasoning_mode: Literal["offline", "meta"] = Field(
        default="offline",
        description="offline = deterministic source-experience prior; meta = Meta Muse Spark (needs MODEL_API_KEY)",
    )
    execute_on: Literal["none", "ursim"] = Field(
        default="none",
        description="ursim = after MuJoCo verification, also stream the path to the URSim controller (not physical)",
    )
    publish: bool = Field(default=False, description="Save the adapted skill with the run when it is verified")


class BenchmarkRequest(BaseModel):
    model_config = ConfigDict(frozen=True)
    families: list[Literal["wall_reach_v1", "wall_roof_v1"]] = Field(
        default_factory=lambda: ["wall_reach_v1", "wall_roof_v1"], min_length=1
    )
    dev_seeds: list[int] = Field(default_factory=lambda: list(range(0, 10)), min_length=1, max_length=50)
    eval_seeds: list[int] = Field(default_factory=lambda: list(range(100, 110)), min_length=1, max_length=50)
    source_robot_id: str = "panda_01"
    target_robot_id: str = "ur5e_01"
