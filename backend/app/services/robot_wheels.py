"""Find a robot's wheels in its compiled model (services/robot_profile.py).

A wheel is a free-turning hinge whose axis lies flat, on a body that carries no further joints (other than
free rollers round its rim: an omni or mecanum wheel), whose shape is round about that axis and reaches the lowest
point of the robot. A motor drives a wheel through its joint or through a tendon that pulls it. An arm's spinning last joint fails the last two
checks; a leg's knee or a square foot fails the round one. A wheel the model gives no shape (a URDF with visuals
only) is taken on its name instead, and says so. An upright joint above a wheel is steering only if it has a motor;
without one it is a caster swivel, whether or not the model limits it. Everything is read at the home pose; nothing
here steps physics.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import mujoco
import numpy as np

from app.models.robot_profile import DriveKind, WheelInfo

HINGE = int(mujoco.mjtJoint.mjJNT_HINGE)
JOINT_TRANSMISSIONS = (int(mujoco.mjtTrn.mjTRN_JOINT), int(mujoco.mjtTrn.mjTRN_JOINTINPARENT))
TENDON_TRANSMISSION = int(mujoco.mjtTrn.mjTRN_TENDON)
WRAP_JOINT = int(mujoco.mjtWrap.mjWRAP_JOINT)
MOVING_TYPES = (HINGE, int(mujoco.mjtJoint.mjJNT_SLIDE))
FLAT_AXIS_MAX_Z = 0.2  # |z| of a wheel axis: within about 12 degrees of level
UPRIGHT_AXIS_MIN_Z = 0.8  # |z| of a swivel or steering axis
# Reaches about the axis may differ from their mean by this fraction: an octagon passes (4%), a square does not (17%).
ROUND_TOLERANCE = 0.12
ROUND_DIRECTIONS = 8
MIN_RADIUS_M = 1e-3
GROUND_TOLERANCE_M = 0.02
GROUND_TOLERANCE_RADII = 0.25
SAME_AXLE_TOLERANCE = 0.05  # sine of the angle allowed between an axle and the line joining its two wheels
# Sine of the angle between two driven axles above which the base can move sideways (about 17 degrees): a kiwi
# drive's axles are 120 degrees apart, a rover's toe-in or camber is a few degrees.
OMNI_AXLE_SINE = 0.3
# A whole word in a snake_case name: "left_wheel_joint" and "wheels" match, "wheelchair_footrest" and "steering_wheel" do not.
WHEEL_NAME = re.compile(r"(?<![a-z])(?<!steering_)(?:wheel|caster|castor|tire|tyre)s?(?![a-z])")
CAMEL_BOUNDARY = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")
UP = np.array([0.0, 0.0, 1.0])
_SHAPELESS = (int(mujoco.mjtGeom.mjGEOM_PLANE), int(mujoco.mjtGeom.mjGEOM_HFIELD))


@dataclass(frozen=True)
class Wheels:
    wheels: tuple[WheelInfo, ...]
    drive: DriveKind | None
    notes: tuple[str, ...]
    joint_ids: frozenset[int] = frozenset()  # wheel joints and their rollers' joints
    bodies: frozenset[int] = frozenset()  # the wheels' own bodies


def reach(model: mujoco.MjModel, data: mujoco.MjData, geom: int, direction: np.ndarray) -> float:
    """World coordinate of the farthest point of a geom along a unit direction (the largest p . direction)."""
    rot = data.geom_xmat[geom].reshape(3, 3)
    local = rot.T @ direction
    size = model.geom_size[geom]
    kind = int(model.geom_type[geom])
    if kind == mujoco.mjtGeom.mjGEOM_SPHERE:
        extent = float(size[0])
    elif kind == mujoco.mjtGeom.mjGEOM_CAPSULE:
        extent = float(size[0] + size[1] * abs(local[2]))
    elif kind == mujoco.mjtGeom.mjGEOM_CYLINDER:
        extent = float(size[0] * np.hypot(local[0], local[1]) + size[1] * abs(local[2]))
    elif kind == mujoco.mjtGeom.mjGEOM_ELLIPSOID:
        extent = float(np.linalg.norm(size * local))
    elif kind == mujoco.mjtGeom.mjGEOM_BOX:
        extent = float(np.sum(size * np.abs(local)))
    elif (kind == mujoco.mjtGeom.mjGEOM_MESH and model.geom_dataid[geom] >= 0
          and model.mesh_vertnum[int(model.geom_dataid[geom])] > 0):
        mesh = int(model.geom_dataid[geom])
        start = int(model.mesh_vertadr[mesh])
        extent = float(np.max(model.mesh_vert[start:start + int(model.mesh_vertnum[mesh])] @ local))
    else:  # any other shape: its bounding box in the geom frame
        centre, half = model.geom_aabb[geom][:3], model.geom_aabb[geom][3:]
        extent = float(centre @ local + np.sum(half * np.abs(local)))
    return float(data.geom_xpos[geom] @ direction) + extent


def in_subtree(model: mujoco.MjModel, body: int, root: int) -> bool:
    while body != 0:
        if body == root:
            return True
        body = int(model.body_parentid[body])
    return False


def body_geoms(model: mujoco.MjModel, root: int) -> list[int]:
    return [g for g in range(model.ngeom) if int(model.geom_type[g]) not in _SHAPELESS
            and in_subtree(model, int(model.geom_bodyid[g]), root)]


@dataclass(frozen=True)
class _Tree:
    """The model's moving joints by body, read once: a scan per wheel candidate is quadratic in the joint count."""

    own: tuple[tuple[int, ...], ...]  # moving joints on each body
    below: tuple[int, ...]  # moving joints on each body and everything under it
    children: tuple[tuple[int, ...], ...]
    driven: dict[int, str]  # joint -> the first motor that drives it
    shapes: tuple[tuple[int, ...], ...]  # geoms with a shape on each body

    def joints_under(self, body: int) -> list[int]:
        found, todo = [], [body]
        while todo:
            b = todo.pop()
            found.extend(self.own[b])
            todo.extend(c for c in self.children[b] if self.below[c])
        return found

    def shapes_under(self, body: int) -> list[int]:
        found, todo = [], [body]
        while todo:
            b = todo.pop()
            found.extend(self.shapes[b])
            todo.extend(self.children[b])
        return sorted(found)


def _driven(model: mujoco.MjModel) -> dict[int, str]:
    """Each driven joint's first motor, directly or through a tendon that pulls it."""
    driven: dict[int, str] = {}
    for a in range(model.nu):
        kind, target = int(model.actuator_trntype[a]), int(model.actuator_trnid[a][0])
        joints = ([target] if kind in JOINT_TRANSMISSIONS
                  else _tendon_joints(model, target) if kind == TENDON_TRANSMISSION and target >= 0 else [])
        for j in joints:
            driven.setdefault(j, model.actuator(a).name or f"actuator_{a}")
    return driven


def _tree(model: mujoco.MjModel) -> _Tree:
    own: list[list[int]] = [[] for _ in range(model.nbody)]
    for j in range(model.njnt):
        if int(model.jnt_type[j]) in MOVING_TYPES:
            own[int(model.jnt_bodyid[j])].append(j)
    below = [len(joints) for joints in own]
    children: list[list[int]] = [[] for _ in range(model.nbody)]
    for b in range(model.nbody - 1, 0, -1):  # a body's id is always above its parent's
        parent = int(model.body_parentid[b])
        below[parent] += below[b]
        children[parent].append(b)
    shapes: list[list[int]] = [[] for _ in range(model.nbody)]
    for g in range(model.ngeom):
        if int(model.geom_type[g]) not in _SHAPELESS:
            shapes[int(model.geom_bodyid[g])].append(g)
    return _Tree(own=tuple(map(tuple, own)), below=tuple(below), children=tuple(map(tuple, children)),
                 driven=_driven(model), shapes=tuple(map(tuple, shapes)))


def _rollers(model: mujoco.MjModel, tree: _Tree, joint: int) -> list[int] | None:
    """Joints of the free rollers a wheel carries; None if anything else moves under it (then it is no wheel)."""
    body = int(model.jnt_bodyid[joint])
    if len(tree.own[body]) != 1:
        return None
    rollers: list[int] = []
    todo = list(tree.children[body])
    while todo:
        b = todo.pop()
        if not tree.below[b]:
            continue
        # A roller is one free, undriven hinge with nothing moving below it; the first thing that is not ends the walk.
        if tree.below[b] != len(tree.own[b]):
            if tree.own[b]:
                return None
            todo.extend(tree.children[b])
            continue
        (j, *more) = tree.own[b]
        if more or int(model.jnt_type[j]) != HINGE or model.jnt_limited[j] or j in tree.driven:
            return None
        rollers.append(j)
    return rollers


def _named_like_a_wheel(*names: str) -> bool:
    return any(WHEEL_NAME.search(CAMEL_BOUNDARY.sub("_", name).lower()) for name in names)


def lowest_point(model: mujoco.MjModel, data: mujoco.MjData) -> float | None:
    """Lowest z of the robot's own shapes (everything not attached to the world body).

    Shapes that can touch something are used when the robot has any, so a visual-only part hanging below the
    wheels is not taken for the ground; a model with no such shapes falls back to all of them.
    """
    geoms = [g for g in range(model.ngeom)
             if int(model.geom_bodyid[g]) != 0 and int(model.geom_type[g]) not in _SHAPELESS]
    touching = [g for g in geoms if model.geom_contype[g] or model.geom_conaffinity[g]]
    return min((-reach(model, data, g, -UP) for g in touching or geoms), default=None)


def _round_radius(model: mujoco.MjModel, data: mujoco.MjData, joint: int, geoms: list[int]) -> float | None:
    """Radius of the shapes about the joint axis if they are round about it, else None."""
    anchor, axis = data.xanchor[joint], data.xaxis[joint]
    forward = np.cross(UP, axis)
    forward /= np.linalg.norm(forward)
    up = np.cross(axis, forward)
    angles = np.linspace(0.0, 2 * np.pi, ROUND_DIRECTIONS, endpoint=False)
    directions = [np.cos(a) * up + np.sin(a) * forward for a in angles]
    reaches = [max(reach(model, data, g, d) for g in geoms) - float(anchor @ d) for d in directions]
    radius = float(np.mean(reaches))
    if radius < MIN_RADIUS_M or any(abs(r - radius) > ROUND_TOLERANCE * radius for r in reaches):
        return None
    return radius


def _tendon_joints(model: mujoco.MjModel, tendon: int) -> list[int]:
    """Joints a fixed tendon pulls (a spatial tendon wraps sites and shapes instead, and pulls none directly)."""
    start = int(model.tendon_adr[tendon])
    return [int(model.wrap_objid[w]) for w in range(start, start + int(model.tendon_num[tendon]))
            if int(model.wrap_type[w]) == WRAP_JOINT]


def joint_actuator(model: mujoco.MjModel, joint: int) -> str | None:
    """The first motor that drives the joint, directly or through a tendon."""
    return _driven(model).get(joint)


def _upright_parent_joint(model: mujoco.MjModel, data: mujoco.MjData, tree: _Tree,
                          wheel_body: int) -> tuple[str | None, str | None]:
    """(swivel joint, steering joint) on the wheel's parent body: an upright hinge, steering only if it has a motor."""
    parent = int(model.body_parentid[wheel_body])
    if parent == 0:
        return None, None
    start = int(model.body_jntadr[parent])
    joints = [j for j in range(start, start + int(model.body_jntnum[parent])) if int(model.jnt_type[j]) == HINGE]
    if len(joints) != 1 or abs(float(data.xaxis[joints[0]][2])) < UPRIGHT_AXIS_MIN_Z:
        return None, None
    name = model.joint(joints[0]).name or f"joint_{joints[0]}"
    return (None, name) if joints[0] in tree.driven else (name, None)


def _wheel(model: mujoco.MjModel, data: mujoco.MjData, tree: _Tree, joint: int,
           floor_z: float | None) -> WheelInfo | None:
    body = int(model.jnt_bodyid[joint])
    if (int(model.jnt_type[joint]) != HINGE or model.jnt_limited[joint]
            or abs(float(data.xaxis[joint][2])) > FLAT_AXIS_MAX_Z):
        return None
    rollers = _rollers(model, tree, joint)
    if rollers is None:
        return None
    name = model.joint(joint).name or f"joint_{joint}"
    body_name = model.body(body).name or f"body_{body}"
    geoms = tree.shapes_under(body)
    if geoms and floor_z is not None:
        radius = _round_radius(model, data, joint, geoms)
        bottom = float(data.xanchor[joint][2]) - (radius or 0.0)
        if radius is None or bottom > floor_z + max(GROUND_TOLERANCE_M, GROUND_TOLERANCE_RADII * radius):
            return None
        evidence = "shape"
    elif not geoms and _named_like_a_wheel(name, body_name):
        radius, evidence = None, "name"
    else:
        return None
    actuator = tree.driven.get(joint)
    swivel, steer = _upright_parent_joint(model, data, tree, body)
    return WheelInfo(joint=name, body=body_name, radius_m=None if radius is None else round(radius, 4),
                     position=tuple(round(float(v), 4) for v in data.xanchor[joint]), evidence=evidence,
                     driven=actuator is not None, actuator=actuator, swivel_joint=swivel, steer_joint=steer,
                     rollers=len(rollers))


def _same_axle(data: mujoco.MjData, first: int, second: int) -> bool:
    axis = data.xaxis[first]
    between = data.xanchor[second] - data.xanchor[first]
    span = float(np.linalg.norm(between))
    parallel = float(np.linalg.norm(np.cross(axis, data.xaxis[second]))) < SAME_AXLE_TOLERANCE
    return parallel and span > 0 and float(np.linalg.norm(np.cross(axis, between / span))) < SAME_AXLE_TOLERANCE


def _drive(data: mujoco.MjData, wheels: dict[int, WheelInfo]) -> tuple[DriveKind | None, list[str]]:
    if not wheels:
        return None, []
    driven = [j for j, w in wheels.items() if w.driven]
    if any(w.steer_joint for w in wheels.values()):
        return "steered", ["At least one wheel sits under an upright joint with a motor: it is steered."]
    if not driven:
        return "unknown", ["No wheel has a motor in the model, so how it drives is not known."]
    if len(driven) == 2 and _same_axle(data, driven[0], driven[1]):
        return "differential", ["Two driven wheels share one axle: it steers by turning them at different speeds."]
    sideways = (any(wheels[j].rollers for j in driven)
                or any(float(np.linalg.norm(np.cross(data.xaxis[driven[0]], data.xaxis[j]))) > OMNI_AXLE_SINE
                       for j in driven[1:]))
    if len(driven) >= 3 and sideways:
        return "omni", [f"{len(driven)} driven wheels that carry rollers or point different ways: it can move "
                        "sideways as well as forward (omni or mecanum)."]
    if len(driven) >= 3:
        return "multi_wheel", [f"{len(driven)} driven wheels and no steering joint: skid-steer or omni "
                               "(the model does not say which)."]
    return "unknown", [f"{len(driven)} driven wheel(s) that do not share an axle: the drive layout is not known."]


def find_wheels(model: mujoco.MjModel, data: mujoco.MjData) -> Wheels:
    """Every wheel in the model at the pose held in data (kinematics must have run)."""
    floor_z = lowest_point(model, data)
    tree = _tree(model)
    candidates = {j: _wheel(model, data, tree, j, floor_z) for j in range(model.njnt)}
    hubs = {int(model.jnt_bodyid[j]) for j, w in candidates.items() if w is not None and w.rollers}
    # A roller at the bottom of a wheel passes every wheel check itself; it belongs to its wheel.
    found = {j: w for j, w in candidates.items()
             if w is not None and not any(in_subtree(model, int(model.body_parentid[int(model.jnt_bodyid[j])]), hub)
                                          for hub in hubs)}
    drive, notes = _drive(data, found)
    named = [w.joint for w in found.values() if w.evidence == "name"]
    if named:
        notes.append(f"{len(named)} wheel(s) have no shape in the model and were recognised by name "
                     f"({', '.join(named[:3])}); their radius is not known.")
    joint_ids = {j for wheel in found for j in tree.joints_under(int(model.jnt_bodyid[wheel]))}
    return Wheels(wheels=tuple(found.values()), drive=drive, notes=tuple(notes), joint_ids=frozenset(joint_ids),
                  bodies=frozenset(int(model.jnt_bodyid[j]) for j in found))
