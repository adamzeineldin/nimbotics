"""Run Recording schema: the manifest of one recorded episode.

A recording is what the robot sensed and was told to do at every video frame of a run's execution: its joint state,
the commands sent to its motors, its end-effector position, every sensor in its model and a clip from each of its
cameras. The numbers sit in a NumPy .npz file beside the manifest, one array per stream, one row per sample. All of
it is read from the simulated state, so a recording is simulation data and says so. A failed execution is recorded
too and labelled as failed.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models.robot_profile import InstrumentKind

RECORDING_SCHEMA_VERSION = "1.0"

StreamKind = Literal[
    "time", "joint_position", "joint_velocity", "joint_target", "command", "end_effector_position", "sensor",
]
# observer: the run's own video, from a camera placed by Nimbotics. robot_camera: a camera in the robot's model.
CameraRole = Literal["observer", "robot_camera"]


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True)


class RecordedStream(_Frozen):
    key: str = Field(description="Name of this stream's array in the .npz file: shape (samples, len(labels))")
    kind: StreamKind
    name: str
    labels: list[str] = Field(description="One per column: a joint, a motor, an axis or a sensor value")
    units: list[str] = Field(description="One per column; an empty string where the model does not fix a unit")
    # Set on sensor streams: the instrument the sensors form (models/robot_profile.py).
    instrument_kind: InstrumentKind | None = None


class RecordedCamera(_Frozen):
    name: str
    role: CameraRole
    mounted_on: str
    width: int
    height: int
    frames: int
    fps: int = Field(description="Rate the clip is encoded at; match frames to samples by index")
    url: str


class RunRecording(_Frozen):
    schema_version: str = RECORDING_SCHEMA_VERSION
    run_id: str
    robot_id: str
    # Whether the run's checks passed for this execution. A failed episode is kept, never relabelled.
    success: bool
    source: Literal["simulation"] = "simulation"
    simulator: str
    timestep_s: float
    samples: int
    duration_s: float
    rate_hz: float = Field(description="Measured from the sample times")
    streams: list[RecordedStream]
    cameras: list[RecordedCamera]
    data_url: str
    notes: list[str] = Field(default_factory=list)

    def summary(self) -> dict:
        """The part a run record carries, so its page needs no second request."""
        return {
            "samples": self.samples, "rate_hz": self.rate_hz, "duration_s": self.duration_s, "success": self.success,
            "streams": [{"name": s.name, "kind": s.kind, "width": len(s.labels),
                         "instrument_kind": s.instrument_kind} for s in self.streams],
            "cameras": [c.model_dump() for c in self.cameras],
            "notes": list(self.notes),
        }
