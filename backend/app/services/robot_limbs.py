"""Find a robot's limbs in its compiled model (services/robot_profile.py).

A limb is a run of joints that could be an arm, a leg, a finger or a torso. Walk down from the world: a single
moving child continues the limb; a small side branch (a head, a gripper's fingers) belongs to it; where it forks into
two or more branches of MIN_JOINTS joints each, the limb ends and every branch starts a limb of its own that it
carries (a torso's arms, a hand's fingers). A limb lists only its own joints, so a torso's joints are not counted
again in each arm. One large branch that is not clearly larger than its neighbours is a thumb among fingers, or a
short arm beside a head: the limb ends there too and carries that branch. Unlike services/uploads.arm_ends, which picks the one arm Nimbotics can run, nothing is dropped for
being long.
"""

from __future__ import annotations

from dataclasses import dataclass

import mujoco

from app.models.robot_profile import LimbInfo
from app.services import uploads
from app.services.robot_wheels import MOVING_TYPES

MIN_JOINTS = uploads.MIN_DOF
# A lone large branch carries the limb on only if it holds this many times the joints of any branch beside it:
# an arm beside a head does (7 to 2), a thumb beside fingers does not (3 to 2).
CLEARLY_LARGER = 2


@dataclass(frozen=True)
class Limb:
    end_body: int
    info: LimbInfo

    @property
    def joints(self) -> int:
        return len(self.info.joints)


def _name(model: mujoco.MjModel, body: int) -> str:
    return model.body(body).name or f"body_{body}"


def _own_joints(model: mujoco.MjModel, skip: frozenset[int]) -> list[list[int]]:
    own: list[list[int]] = [[] for _ in range(model.nbody)]
    for j in range(model.njnt):
        if int(model.jnt_type[j]) in MOVING_TYPES and j not in skip:
            own[int(model.jnt_bodyid[j])].append(j)
    return own


def _holds_any(model: mujoco.MjModel, body: int, bodies: frozenset[int]) -> bool:
    """Whether any of `bodies` sits on `body` or below it."""
    for other in bodies:
        while other != 0:
            if other == body:
                return True
            other = int(model.body_parentid[other])
    return False


def find_limbs(model: mujoco.MjModel, skip_joints: frozenset[int] = frozenset(),
               wheel_bodies: frozenset[int] = frozenset()) -> list[Limb]:
    """Every limb, a carrying limb before the limbs it carries.

    skip_joints are not part of any limb: wheels, their rollers and the joints a base drives or floats on. A limb
    that carries no other limb and ends in a wheel is a suspension, not a limb.
    """
    own = _own_joints(model, skip_joints)
    below = [len(joints) for joints in own]
    for b in range(model.nbody - 1, 0, -1):
        below[int(model.body_parentid[b])] += below[b]
    moving: dict[int, list[int]] = {}
    for b in range(1, model.nbody):
        if below[b] > 0:
            moving.setdefault(int(model.body_parentid[b]), []).append(b)

    limbs: list[Limb] = []
    todo: list[tuple[int, tuple[int, ...], str | None]] = [(0, (), None)]
    while todo:
        body, above, carrier = todo.pop(0)
        joints = (*above, *own[body])
        branches = moving.get(body, [])
        large = [c for c in branches if below[c] >= MIN_JOINTS]
        is_limb = len(joints) >= MIN_JOINTS
        if len(branches) == 1:
            todo.insert(0, (branches[0], joints, carrier))
            continue
        if len(large) == 1:
            beside = max(below[c] for c in branches if c != large[0])
            # With too few joints of its own to be a limb, the run carries on into its one large branch.
            if below[large[0]] >= CLEARLY_LARGER * beside or not is_limb:
                todo.insert(0, (large[0], joints, carrier))
                continue
        forks = bool(large)  # two or more large branches, or one that is no larger than what sits beside it
        if is_limb and (forks or not _holds_any(model, body, wheel_bodies)):
            limbs.append(Limb(end_body=body, info=LimbInfo(
                tool_body=_name(model, body), carried_by=carrier,
                joints=[model.joint(j).name or f"joint_{j}" for j in joints])))
        if forks:
            todo[:0] = [(c, (), _name(model, body) if is_limb else carrier) for c in large]
    return limbs
