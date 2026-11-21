"""Build a Robot Profile from a compiled MuJoCo model: its base, wheels, limbs, motors and instruments.

This works on any robot, with or without an arm, and never changes the model. The kind is named from the parts
found, with the reasons listed; a robot that fits no name is "other" and is still described part by part.
Kinematics run once at the home pose (the "home" keyframe, else the model's zero pose); physics is never stepped.
Call it on the simulation worker thread like everything else that touches MuJoCo.
"""

from __future__ import annotations

from pathlib import Path

import mujoco
import numpy as np

from app.models.robot_profile import (
    ActuatorKind,
    ActuatorSummary,
    BaseInfo,
    LimbInfo,
    ProfileSource,
    RobotKind,
    RobotProfile,
)
from app.services.robot_instruments import declared_instruments, model_instruments
from app.services.robot_limbs import MIN_JOINTS, Limb, find_limbs
from app.services.robot_wheels import (
    FLAT_AXIS_MAX_Z,
    GROUND_TOLERANCE_M,
    MOVING_TYPES,
    UP,
    UPRIGHT_AXIS_MIN_Z,
    Wheels,
    body_geoms,
    find_wheels,
    joint_actuator,
    in_subtree,
    lowest_point,
    reach,
)

SLIDE = int(mujoco.mjtJoint.mjJNT_SLIDE)
FREE = int(mujoco.mjtJoint.mjJNT_FREE)
PLANAR_SLIDES = 2
MIN_THRUSTERS = 3  # motors that push the body directly; fewer cannot hold a free body up and steer it
# A motor on a site pushes the body there (a rotor, a jet). Body transmission is adhesion, which is not thrust.
THRUST_TRANSMISSION = int(mujoco.mjtTrn.mjTRN_SITE)
HINGE = int(mujoco.mjtJoint.mjJNT_HINGE)
GROUND_TOLERANCE_HEIGHTS = 0.05  # a limb reaches the ground if it ends within this fraction of the robot's height of it
MAX_LISTED = 128  # wheels, limbs, motors or instruments stored per robot; a note says how many there were
FIXED_WHEELED_NOTE = ("The base is fixed to the world in this model, so it cannot drive in simulation as it is; "
                      "it needs a free joint on its base.")
NO_SINGLE_BASE_NOTE = ("Several moving parts hang directly off the world, so the model has no single base body "
                       "(a URDF's base link is merged into the world when it loads).")

__all__ = ["declared_instruments", "describe", "stands_on_all"]


def _home_data(model: mujoco.MjModel) -> mujoco.MjData:
    data = mujoco.MjData(model)
    key = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_KEY, "home")
    if key >= 0:
        mujoco.mj_resetDataKeyframe(model, data, key)
    mujoco.mj_kinematics(model, data)
    return data


def _body_name(model: mujoco.MjModel, body: int) -> str:
    return model.body(body).name or f"body_{body}"


def _joints_under(model: mujoco.MjModel, root: int) -> int:
    return sum(1 for j in range(model.njnt) if in_subtree(model, int(model.jnt_bodyid[j]), root))


def _mobility(model: mujoco.MjModel, data: mujoco.MjData, body: int) -> BaseInfo:
    start = int(model.body_jntadr[body])
    joints = range(start, start + int(model.body_jntnum[body]))
    name = _body_name(model, body)
    if any(int(model.jnt_type[j]) == FREE for j in joints):
        return BaseInfo(body=name, mobility="floating", note=f"{name!r} has a free joint: it moves freely.")
    slides = [j for j in joints if int(model.jnt_type[j]) == SLIDE]
    hinges = [j for j in joints if int(model.jnt_type[j]) == HINGE]
    flat_slides = [j for j in slides if abs(float(data.xaxis[j][2])) <= FLAT_AXIS_MAX_Z]
    rises = any(abs(float(data.xaxis[j][2])) >= UPRIGHT_AXIS_MIN_Z for j in slides)
    # A lift column only rises and a gantry has no hinge; a body that rises, travels and turns on joints of its own
    # is a free body written without a free joint (a human model's pelvis, a walker held to a plane). Nothing drives
    # a free body's root joints: with motors on them they are a machine's axes (a gantry with a spindle).
    passive = not any(joint_actuator(model, j) for j in joints)
    if rises and flat_slides and hinges and passive:
        return BaseInfo(body=name, mobility="floating",
                        note=f"{name!r} rises, travels and turns on its own joints ({len(slides)} slides, "
                             f"{len(hinges)} hinges): it moves freely.")
    upright = [j for j in hinges if abs(float(data.xaxis[j][2])) >= UPRIGHT_AXIS_MIN_Z]
    # A base on the floor turns about an upright axis only; one that can also tilt is not held to the floor.
    turns = bool(upright) and len(upright) == len(hinges)
    # Two slides alone are a gantry bolted to its frame; a base that drives can also turn on the spot.
    if len(flat_slides) >= PLANAR_SLIDES and turns:
        return BaseInfo(body=name, mobility="planar",
                        note=f"{name!r} slides across the floor and turns on its own joints.")
    return BaseInfo(body=name, mobility="fixed", note=f"{name!r} is fixed to the world.")


def _base(model: mujoco.MjModel, data: mujoco.MjData) -> tuple[BaseInfo, int | None]:
    """The base and its body id (None when the model has no single base body)."""
    roots = [b for b in range(1, model.nbody) if int(model.body_parentid[b]) == 0]
    if not roots:
        return BaseInfo(body="world", mobility="fixed", note="The model has no bodies."), None
    counts = {b: _joints_under(model, b) for b in roots}
    jointed = sorted((b for b in roots if counts[b] > 0), key=lambda b: -counts[b])
    # Several moving roots: the one with clearly the most joints is the robot (the rest are loose objects in the
    # scene); when none stands out, the model has no single base.
    if len(jointed) > 1 and counts[jointed[0]] == counts[jointed[1]]:
        return BaseInfo(body="world", mobility="fixed", note=NO_SINGLE_BASE_NOTE), None
    body = jointed[0] if jointed else roots[0]
    return _mobility(model, data, body), body


def _own_joints(model: mujoco.MjModel, body: int) -> frozenset[int]:
    start = int(model.body_jntadr[body])
    return frozenset(range(start, start + int(model.body_jntnum[body])))


def _grounded(model: mujoco.MjModel, data: mujoco.MjData, limbs: list[Limb]) -> int:
    """How many limbs end at the robot's lowest point: those are what it stands on.

    A limb that carries others (a torso) is left out: the shapes below it are its limbs', which are counted
    themselves.
    """
    carriers = {limb.info.carried_by for limb in limbs}
    return sum(_reaches_ground(model, data, [limb.end_body for limb in limbs if limb.info.tool_body not in carriers]))


def _reaches_ground(model: mujoco.MjModel, data: mujoco.MjData, bodies: list[int]) -> list[bool]:
    """For each body, whether it (with everything below it) reaches the robot's lowest point."""
    floor = lowest_point(model, data)
    shapes = [g for g in range(model.ngeom) if int(model.geom_bodyid[g]) != 0]
    if floor is None or not shapes:
        return [False] * len(bodies)
    height = max(reach(model, data, g, UP) for g in shapes) - floor
    tolerance = max(GROUND_TOLERANCE_M, GROUND_TOLERANCE_HEIGHTS * height)
    ends = [min((-reach(model, data, g, -UP) for g in body_geoms(model, b)), default=None) for b in bodies]
    return [bottom is not None and bottom <= floor + tolerance for bottom in ends]


def stands_on_all(model: mujoco.MjModel, profile: RobotProfile, bodies: list[int]) -> bool:
    """Whether every one of `bodies` is a leg: the robot is legged and each reaches the ground at the home pose.

    Used when an upload looks for its arm: a limb the robot stands on is not offered as one.
    """
    return (profile.kind == "legged" and bool(bodies)
            and all(_reaches_ground(model, _home_data(model), bodies)))


def _thrusters(model: mujoco.MjModel) -> int:
    """Motors that push the body at a site instead of turning a joint (rotors, jets)."""
    return sum(1 for a in range(model.nu) if int(model.actuator_trntype[a]) == THRUST_TRANSMISSION)


def _actuator_kind(model: mujoco.MjModel, a: int) -> ActuatorKind:
    gain, bias = float(model.actuator_gainprm[a][0]), model.actuator_biasprm[a]
    if int(model.actuator_gaintype[a]) != int(mujoco.mjtGain.mjGAIN_FIXED):
        return "other"
    bias_type = int(model.actuator_biastype[a])
    if bias_type == int(mujoco.mjtBias.mjBIAS_NONE):
        return "torque"
    if bias_type != int(mujoco.mjtBias.mjBIAS_AFFINE) or np.isclose(gain, 0.0):
        return "other"
    if np.isclose(bias[1], -gain) and np.isclose(bias[0], 0.0):
        return "position"
    if np.isclose(bias[1], 0.0) and np.isclose(bias[2], -gain):
        return "velocity"
    return "other"


def _drives(model: mujoco.MjModel, a: int) -> str:
    kind, target = int(model.actuator_trntype[a]), int(model.actuator_trnid[a][0])
    if target < 0:
        return ""
    if kind in (int(mujoco.mjtTrn.mjTRN_JOINT), int(mujoco.mjtTrn.mjTRN_JOINTINPARENT)):
        return model.joint(target).name or f"joint_{target}"
    if kind == int(mujoco.mjtTrn.mjTRN_TENDON):
        return model.tendon(target).name or f"tendon_{target}"
    if kind == int(mujoco.mjtTrn.mjTRN_SITE):
        return model.site(target).name or f"site_{target}"
    if kind == int(mujoco.mjtTrn.mjTRN_BODY):
        return _body_name(model, target)
    return ""


def _actuators(model: mujoco.MjModel) -> list[ActuatorSummary]:
    return [ActuatorSummary(
        name=model.actuator(a).name or f"actuator_{a}", kind=_actuator_kind(model, a), drives=_drives(model, a),
        transmission=mujoco.mjtTrn(int(model.actuator_trntype[a])).name.removeprefix("mjTRN_").lower(),
        ctrl_range=tuple(float(v) for v in model.actuator_ctrlrange[a]) if model.actuator_ctrllimited[a] else None,
    ) for a in range(model.nu)]


def _kind(base: BaseInfo, wheels: Wheels, limbs: list[LimbInfo], thrusters: int,
          grounded: int) -> tuple[RobotKind, list[str]]:
    reasons = []
    if wheels.wheels:
        driven = sum(1 for w in wheels.wheels if w.driven)
        reasons.append(f"{len(wheels.wheels)} wheel(s) found, {driven} with a motor.")
    top = [limb for limb in limbs if limb.carried_by is None]
    if limbs:
        sizes = ", ".join(str(len(limb.joints)) for limb in limbs)
        carried = len(limbs) - len(top)
        reasons.append(f"{len(limbs)} limb(s) that could be an arm, a leg, a finger or a torso ({sizes} joints)"
                       + (f"; {carried} of them hang from another limb." if carried else "."))
    reasons.append(base.note)
    if wheels.wheels or base.mobility == "planar":
        return ("mobile_manipulator" if limbs else "mobile_base"), reasons
    if base.mobility == "floating" and thrusters >= MIN_THRUSTERS:
        return "aerial", [*reasons, f"{thrusters} thrusters push the free body directly: it flies (or swims)."]
    if base.mobility == "floating" and grounded:
        return "legged", [*reasons, f"{grounded} limb(s) of a free-moving body reach the ground: it stands on them."]
    if len(top) >= 2:
        return "multi_limb", reasons
    if len(top) == 1:
        return "arm", reasons
    return "other", [*reasons, "No wheels, no thrusters and no limb of "
                     f"{MIN_JOINTS} or more joints: it fits none of the named kinds."]


def _listed(items: list, what: str, notes: list[str]) -> tuple[list, list[str]]:
    """The first MAX_LISTED items, and the notes with a line added when some were left out."""
    if len(items) <= MAX_LISTED:
        return items, notes
    return items[:MAX_LISTED], [*notes, f"The model has {len(items)} {what}; the first {MAX_LISTED} are listed."]


def describe(model: mujoco.MjModel, source_file: Path | None = None,
             read_from: ProfileSource = "original_model") -> RobotProfile:
    """The profile of a compiled model. source_file (the uploaded .urdf) adds the instruments it only declares."""
    data = _home_data(model)
    wheels = find_wheels(model, data)
    base, base_body = _base(model, data)
    # The joints a base drives or floats on are the base's, not part of a limb it carries.
    driving = _own_joints(model, base_body) if base_body is not None and base.mobility != "fixed" else frozenset()
    found = find_limbs(model, skip_joints=wheels.joint_ids | driving, wheel_bodies=wheels.bodies)
    limbs = [limb.info for limb in found]
    kind, reasons = _kind(base, wheels, limbs, _thrusters(model), _grounded(model, data, found))
    notes = list(wheels.notes)
    if wheels.wheels and base.mobility == "fixed":
        notes.append(FIXED_WHEELED_NOTE)
    declared = declared_instruments(source_file) if source_file is not None else []
    if declared:
        notes.append(f"{len(declared)} instrument(s) are declared in the URDF's Gazebo tags; MuJoCo does not "
                     "simulate them, so they are listed but cannot be recorded yet.")
    listed_wheels, notes = _listed(list(wheels.wheels), "wheels", notes)
    listed_limbs, notes = _listed(limbs, "limbs", notes)
    actuators, notes = _listed(_actuators(model), "motors", notes)
    instruments, notes = _listed([*model_instruments(model), *declared], "instruments", notes)
    return RobotProfile(
        kind=kind, kind_reasons=reasons, read_from=read_from, base=base, drive=wheels.drive,
        wheels=listed_wheels, limbs=listed_limbs, actuators=actuators, instruments=instruments,
        moving_joints=sum(1 for j in range(model.njnt) if int(model.jnt_type[j]) in MOVING_TYPES),
        mass_kg=round(float(np.sum(model.body_mass[1:])), 4), notes=notes)
