"""Robot Profile schema: what kind of robot a model is and what it carries.

Read from the compiled MuJoCo model of any robot (an arm, a wheelchair, a quadruped), so it never depends on the
robot having an arm. The kind and the drive layout are inferred from the parts found, and say why; nothing else is
guessed. Sensors are grouped into instruments (an IMU, a ring of range beams, a camera). Instruments that a URDF only
declares in Gazebo tags are listed too, marked as not simulated.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

PROFILE_SCHEMA_VERSION = "1.1"

Vec3 = tuple[float, float, float]
# multi_limb: several limbs on a fixed base (a two-armed torso, a hand). mobile_base: it drives, on wheels or on
# its own floor joints. aerial: a free body pushed by thrusters. other: none of these; its parts are still listed.
RobotKind = Literal["arm", "multi_limb", "mobile_base", "mobile_manipulator", "legged", "aerial", "other"]
# floating: a free joint, or slides and hinges of its own that let it rise, travel and turn.
BaseMobility = Literal["fixed", "floating", "planar"]
# multi_wheel: three or more driven wheels and no steering joint (skid-steer or omni; the model does not say which).
# omni: three or more driven wheels that carry rollers or whose axles point different ways, so it can move sideways.
DriveKind = Literal["differential", "multi_wheel", "omni", "steered", "unknown"]
ActuatorKind = Literal["position", "velocity", "torque", "other"]
InstrumentKind = Literal["imu", "range", "camera", "joint_state", "force_torque", "contact", "pose", "gps", "other"]
InstrumentSource = Literal["model", "urdf_gazebo"]
# original_model: the model as uploaded (or the catalog's). prepared_model: the simplified copy Nimbotics runs, used
# only for arms uploaded before profiles existed (their held-still parts are no longer in it).
ProfileSource = Literal["original_model", "prepared_model"]


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True)


class BaseInfo(_Frozen):
    body: str
    mobility: BaseMobility
    note: str


class WheelInfo(_Frozen):
    joint: str
    body: str
    # None: the wheel was recognised by its name only (the model gives it no shape).
    radius_m: float | None
    position: Vec3 = Field(description="Wheel centre in the world frame at the home pose")
    evidence: Literal["shape", "name"]
    driven: bool
    actuator: str | None = None
    # An upright joint above the wheel: with a motor it steers, without one it is a caster swivel.
    swivel_joint: str | None = None
    steer_joint: str | None = None
    # Free-turning rollers round the rim (an omni or mecanum wheel); they are not wheels of their own.
    rollers: int = 0


class LimbInfo(_Frozen):
    tool_body: str = Field(description="The body the limb ends at")
    joints: list[str] = Field(description="Its own joints, from where it leaves the base or the limb that carries it")
    # The tool_body of the limb this one hangs from (a torso's arms, a hand's fingers); None for a limb on the base.
    carried_by: str | None = None


class ActuatorSummary(_Frozen):
    name: str
    kind: ActuatorKind
    drives: str = Field(description="Name of the joint, tendon or site it acts on")
    transmission: str
    # None: the model sets no limit.
    ctrl_range: tuple[float, float] | None


class Instrument(_Frozen):
    kind: InstrumentKind
    name: str
    mounted_on: str = Field(description="Body (or URDF link) that carries it")
    channels: list[str] = Field(description="Sensor names, at most the first few of a large group")
    channel_count: int
    measures: list[str] = Field(description="MuJoCo sensor types (or the declared Gazebo type)")
    targets: list[str] = Field(description="What is measured: joints, sites or bodies")
    readings: int = Field(description="Numbers per simulation step; 0 for cameras and declared instruments")
    source: InstrumentSource
    simulated: bool
    details: dict[str, float | int | str] = Field(default_factory=dict)


class RobotProfile(_Frozen):
    schema_version: str = PROFILE_SCHEMA_VERSION
    kind: RobotKind
    kind_reasons: list[str]
    read_from: ProfileSource
    base: BaseInfo
    drive: DriveKind | None = None
    wheels: list[WheelInfo] = Field(default_factory=list)
    limbs: list[LimbInfo] = Field(default_factory=list)
    actuators: list[ActuatorSummary] = Field(default_factory=list)
    instruments: list[Instrument] = Field(default_factory=list)
    moving_joints: int
    mass_kg: float
    notes: list[str] = Field(default_factory=list)
