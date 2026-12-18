"""Group a robot's sensors into instruments (services/robot_profile.py).

Two sources, kept apart:
  model        - sensors and cameras in the compiled MuJoCo model: these are simulated and can be recorded.
  urdf_gazebo  - <gazebo><sensor> tags in an uploaded URDF. MuJoCo ignores them, so they are listed as declared by
                 the uploader's file and marked not simulated; nothing about them is measured.
Sensors are grouped the way a person would name the device: an accelerometer and a gyro on one site are one IMU,
the range beams on one body are one range sensor, every joint reading is one joint-state group.
"""

from __future__ import annotations

import logging
import math
import xml.etree.ElementTree as ET
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import mujoco

from app.models.robot_profile import Instrument, InstrumentKind

MAX_LISTED_CHANNELS = 32
MAX_DECLARED = 64
MAX_NAME = 64
MAX_DECLARED_COUNT = 10_000_000  # beams or pixels along one side; anything larger is not a real sensor
UNSET_RESOLUTION = 1  # MuJoCo's default camera resolution is 1 x 1: the model did not set one

log = logging.getLogger(__name__)

_KIND_BY_SENSOR: dict[str, InstrumentKind] = {
    "accelerometer": "imu", "gyro": "imu", "magnetometer": "imu",
    "rangefinder": "range",
    "force": "force_torque", "torque": "force_torque",
    "touch": "contact",
    "velocimeter": "pose",
}
_KIND_BY_PREFIX: tuple[tuple[str, InstrumentKind], ...] = (
    ("joint", "joint_state"), ("actuator", "joint_state"), ("tendon", "joint_state"),
    ("frame", "pose"), ("subtree", "pose"),
)
_KIND_BY_GAZEBO: dict[str, InstrumentKind] = {
    **dict.fromkeys(("camera", "depth", "depth_camera", "rgbd_camera", "multicamera", "wideanglecamera",
                     "thermal", "thermal_camera", "segmentation", "boundingbox_camera"), "camera"),
    **dict.fromkeys(("ray", "gpu_ray", "lidar", "gpu_lidar", "sonar"), "range"),
    **dict.fromkeys(("imu", "magnetometer"), "imu"),
    **dict.fromkeys(("gps", "navsat"), "gps"),
    **dict.fromkeys(("contact", "bumper"), "contact"),
    "force_torque": "force_torque",
}
_CAMERA_MODES = {int(value): name.removeprefix("mjCAMLIGHT_").lower()
                 for name, value in mujoco.mjtCamLight.__members__.items()}


def _sensor_type(model: mujoco.MjModel, sensor: int) -> str:
    return mujoco.mjtSensor(int(model.sensor_type[sensor])).name.removeprefix("mjSENS_").lower()


def _kind(sensor_type: str) -> InstrumentKind:
    if sensor_type in _KIND_BY_SENSOR:
        return _KIND_BY_SENSOR[sensor_type]
    return next((kind for prefix, kind in _KIND_BY_PREFIX if sensor_type.startswith(prefix)), "other")


def body_name(model: mujoco.MjModel, body: int) -> str:
    return "world" if body == 0 else model.body(body).name or f"body_{body}"


def _target(model: mujoco.MjModel, sensor: int) -> tuple[str, str]:
    """(name of what the sensor measures, body that carries it); empty strings when the model does not say."""
    obj, idx = int(model.sensor_objtype[sensor]), int(model.sensor_objid[sensor])
    if idx < 0:
        return "", ""
    if obj == mujoco.mjtObj.mjOBJ_SITE:
        return model.site(idx).name or f"site_{idx}", body_name(model, int(model.site_bodyid[idx]))
    if obj == mujoco.mjtObj.mjOBJ_JOINT:
        return model.joint(idx).name or f"joint_{idx}", body_name(model, int(model.jnt_bodyid[idx]))
    if obj in (mujoco.mjtObj.mjOBJ_BODY, mujoco.mjtObj.mjOBJ_XBODY):
        return body_name(model, idx), body_name(model, idx)
    if obj == mujoco.mjtObj.mjOBJ_GEOM:
        return model.geom(idx).name or f"geom_{idx}", body_name(model, int(model.geom_bodyid[idx]))
    if obj == mujoco.mjtObj.mjOBJ_CAMERA:
        return model.camera(idx).name or f"camera_{idx}", body_name(model, int(model.cam_bodyid[idx]))
    if obj == mujoco.mjtObj.mjOBJ_ACTUATOR:
        return model.actuator(idx).name or f"actuator_{idx}", ""
    if obj == mujoco.mjtObj.mjOBJ_TENDON:
        return model.tendon(idx).name or f"tendon_{idx}", ""
    return "", ""


def _group_key(kind: InstrumentKind, sensor_type: str, target: str, body: str) -> tuple[str, str]:
    """Sensors with the same key are one instrument; the second part is its name."""
    if kind == "range":
        return kind, body or target
    if kind == "joint_state":
        return kind, "joint sensors"
    if kind == "other":
        return kind, sensor_type
    return kind, target or sensor_type


def _unique(values: list[str]) -> list[str]:
    return list(dict.fromkeys(v for v in values if v))


@dataclass(frozen=True)
class SensorReading:
    """One MuJoCo sensor: where its numbers sit in MjData.sensordata and what they measure."""

    index: int
    name: str
    sensor_type: str
    target: str
    body: str
    address: int
    width: int


@dataclass(frozen=True)
class SensorGroup:
    """The sensors that make up one instrument, in model order."""

    kind: InstrumentKind
    name: str
    sensors: tuple[SensorReading, ...]


def sensor_groups(model: mujoco.MjModel) -> list[SensorGroup]:
    """Every sensor in the model, grouped into instruments (also what a run recording stores per instrument)."""
    groups: dict[tuple[InstrumentKind, str], list[SensorReading]] = {}
    for s in range(model.nsensor):
        sensor_type = _sensor_type(model, s)
        target, body = _target(model, s)
        reading = SensorReading(
            index=s, name=model.sensor(s).name or f"{sensor_type}_{s}", sensor_type=sensor_type, target=target,
            body=body, address=int(model.sensor_adr[s]), width=int(model.sensor_dim[s]))
        groups.setdefault(_group_key(_kind(sensor_type), sensor_type, target, body), []).append(reading)
    return [SensorGroup(kind=kind, name=name, sensors=tuple(found)) for (kind, name), found in groups.items()]


def _sensor_instruments(model: mujoco.MjModel) -> list[Instrument]:
    instruments = []
    for group in sensor_groups(model):
        bodies = _unique([r.body for r in group.sensors])
        instruments.append(Instrument(
            kind=group.kind, name=group.name, mounted_on=bodies[0] if len(bodies) == 1 else "",
            channels=[r.name for r in group.sensors[:MAX_LISTED_CHANNELS]], channel_count=len(group.sensors),
            measures=_unique([r.sensor_type for r in group.sensors]),
            targets=_unique([r.target for r in group.sensors])[:MAX_LISTED_CHANNELS],
            readings=sum(r.width for r in group.sensors), source="model", simulated=True,
            details={"beams": len(group.sensors)} if group.kind == "range" else {}))
    return instruments


def _camera_instruments(model: mujoco.MjModel) -> list[Instrument]:
    cameras = []
    for c in range(model.ncam):
        width, height = (int(v) for v in model.cam_resolution[c])
        details: dict[str, float | int | str] = {
            "fovy_deg": float(model.cam_fovy[c]), "mode": _CAMERA_MODES.get(int(model.cam_mode[c]), "unknown")}
        if width > UNSET_RESOLUTION and height > UNSET_RESOLUTION:
            details = {**details, "width": width, "height": height}
        name = model.camera(c).name or f"camera_{c}"
        cameras.append(Instrument(
            kind="camera", name=name, mounted_on=body_name(model, int(model.cam_bodyid[c])), channels=[name],
            channel_count=1, measures=["camera"], targets=[], readings=0, source="model", simulated=True,
            details=details))
    return cameras


def model_instruments(model: mujoco.MjModel) -> list[Instrument]:
    """Every sensor and camera in the compiled model, grouped."""
    return [*_sensor_instruments(model), *_camera_instruments(model)]


PERCEPTION_KINDS = frozenset({"camera", "range"})
CONTACT_KINDS = frozenset({"force_torque", "contact"})


def observation_summary(instruments: Sequence[Instrument]) -> dict:
    """What an arm can observe on its own during a run, derived solely from its instruments.

    Simulation always records joint state, motor commands, end-effector position and the observer camera. A closed-loop
    policy running on varying layouts still needs perception (a camera or range sensor); this reports what the model
    actually carries, without guessing.
    """
    simulated = [i for i in instruments if i.simulated]
    declared_only = [i for i in instruments if not i.simulated]
    sim_kinds = sorted({i.kind for i in simulated})
    dec_kinds = sorted({i.kind for i in declared_only})
    return {
        "simulated_kinds": sim_kinds,
        "declared_only_kinds": dec_kinds,
        "cameras": [i.name for i in simulated if i.kind == "camera"],
        "sensors": [f"{i.kind}:{i.name}" for i in simulated if i.kind != "camera"],
        "has_perception": bool(PERCEPTION_KINDS.intersection(sim_kinds)),
        "has_contact_sensing": bool(CONTACT_KINDS.intersection(sim_kinds)),
    }


def sensor_compatibility(source_instruments: Sequence[Instrument], target_instruments: Sequence[Instrument]) -> dict:
    """Advisory check comparing source and target onboard sensors for transfer (never blocks simulation)."""
    src = observation_summary(source_instruments)
    tgt = observation_summary(target_instruments)
    src_kinds, tgt_kinds = set(src["simulated_kinds"]), set(tgt["simulated_kinds"])
    missing = sorted(src_kinds - tgt_kinds)
    tgt_list = ", ".join(tgt["simulated_kinds"]) or "none"
    if missing:
        return {
            "check": "sensors",
            "status": "warn",
            "detail": (f"source carries {', '.join(src['simulated_kinds'])}; target carries {tgt_list} "
                       f"(missing {', '.join(missing)}) — simulation runs from task geometry, but a policy trained on "
                       "source sensor streams will lack those observations on this arm"),
        }
    if not tgt["has_perception"]:
        return {
            "check": "sensors",
            "status": "info",
            "detail": (f"target carries {tgt_list} (no onboard camera or range sensor); recordings capture joint "
                       "state, commands and the observer camera, not onboard perception"),
        }
    return {
        "check": "sensors",
        "status": "pass",
        "detail": f"target carries simulated onboard sensors: {tgt_list}",
    }


# ---------------------------------------------------------------- declared in a URDF's Gazebo tags
def _number(element: ET.Element | None, path: str) -> float | None:
    """A finite number from the uploader's file, else None ("nan", "inf" and "1e999" are left out)."""
    text = element.findtext(path) if element is not None else None
    try:
        value = float(text) if text is not None else None
    except ValueError:
        return None
    return value if value is not None and math.isfinite(value) else None


def _whole(element: ET.Element | None, path: str) -> int | None:
    """A count between 1 and MAX_DECLARED_COUNT, else None."""
    value = _number(element, path)
    return int(value) if value is not None and 1 <= value <= MAX_DECLARED_COUNT else None


def _declared_details(sensor: ET.Element, declared_type: str) -> dict[str, float | int | str]:
    details: dict[str, float | int | str] = {"declared_type": declared_type[:MAX_NAME]}
    rate = _number(sensor, "update_rate")
    if rate is not None:
        details["update_rate_hz"] = rate
    beam = sensor.find("lidar") if sensor.find("lidar") is not None else sensor.find("ray")
    if beam is not None:
        across, down = _whole(beam, "scan/horizontal/samples"), _whole(beam, "scan/vertical/samples")
        if across is not None:
            details["beams"] = across * (down or 1)
        for key, path in (("range_min_m", "range/min"), ("range_max_m", "range/max")):
            value = _number(beam, path)
            if value is not None:
                details[key] = value
    width, height = _whole(sensor.find("camera"), "image/width"), _whole(sensor.find("camera"), "image/height")
    if width is not None and height is not None:
        details = {**details, "width": width, "height": height}
    return details


def declared_instruments(model_file: Path) -> list[Instrument]:
    """Instruments a URDF declares in <gazebo><sensor> tags. An .xml model, a missing file, or one that is not plain
    UTF-8 XML without a DOCTYPE declares none (the last is logged)."""
    if model_file.suffix.lower() != ".urdf" or not model_file.is_file():
        return []
    raw = model_file.read_bytes()
    try:
        raw.decode("utf-8")  # the DOCTYPE check below reads bytes, which another encoding would slip past
    except UnicodeDecodeError:
        log.warning("Declared sensors not read from %s: it is not UTF-8 text", model_file.name)
        return []
    if b"<!DOCTYPE" in raw or b"<!ENTITY" in raw:
        log.warning("Declared sensors not read from %s: it holds a DOCTYPE or entity", model_file.name)
        return []
    try:
        root = ET.fromstring(raw)
    except ET.ParseError:
        log.warning("Declared sensors not read from %s: it is not valid XML", model_file.name, exc_info=True)
        return []
    found = []
    for block in root.iter("gazebo"):
        link = (block.get("reference") or "")[:MAX_NAME]
        for index, sensor in enumerate(block.iter("sensor")):
            declared_type = (sensor.get("type") or "unknown").strip().lower()
            name = (sensor.get("name") or f"{declared_type}_{index}")[:MAX_NAME]
            found.append(Instrument(
                kind=_KIND_BY_GAZEBO.get(declared_type, "other"), name=name, mounted_on=link, channels=[],
                channel_count=0, measures=[declared_type[:MAX_NAME]], targets=[], readings=0,
                source="urdf_gazebo", simulated=False, details=_declared_details(sensor, declared_type)))
    if len(found) > MAX_DECLARED:
        log.warning("%s declares %d sensors; kept the first %d", model_file.name, len(found), MAX_DECLARED)
    return found[:MAX_DECLARED]
