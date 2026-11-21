"""Shapes the robot reader got wrong on real manufacturer models (tests/test_model_zoo.py), rebuilt small.

Each fixture keeps only the part that was misread: a torso that carries arms, an arm that ends in a hand, a base
that floats on six of its own joints, wheels that carry rollers, and wheels driven through a tendon.
"""

from __future__ import annotations

import math
import time

import mujoco
import pytest

from app.services import robot_profile

from tests.test_robot_kinds import _robot
from tests.test_robot_profile import _limb, _profile, _wheel

ROLLERS = 8
HUB_RADIUS, ROLLER_RADIUS = 0.05, 0.008


def _chain(name: str, joints: int, carries: str = "", step: float = 0.2, pos: str = "0 0 0") -> str:
    """`joints` hinged links stacked upward from pos; the last link holds `carries`."""
    inner = carries
    for i in reversed(range(joints)):
        inner = (f'<body name="{name}_{i}" pos="{pos if i == 0 else f"0 0 {step}"}">'
                 f'<joint name="{name}_j{i}" axis="{"0 0 1" if i % 2 == 0 else "0 1 0"}" range="-90 90"/>'
                 f'<geom type="capsule" fromto="0 0 0 0 0 {step}" size="0.02"/>{inner}</body>')
    return inner


def _finger(name: str, y: float, joints: int) -> str:
    return _limb(name, f"0 {y} 0.2", joints=joints, length=0.03)


# Rainbow Robotics RB-Y1: two drive wheels under a six-joint torso that carries two seven-joint arms.
WHEELED_HUMANOID = _robot("wheeled_humanoid", f"""
    <body name="base" pos="0 0 0.1"><freejoint/><geom type="box" size="0.2 0.15 0.04" pos="0 0 0.05"/>
      {_wheel("left_wheel", "0 0.2 0")}{_wheel("right_wheel", "0 -0.2 0")}
      {_chain("torso", 4, _limb("left_arm", "0 0.2 0.2", joints=7, length=0.08)
              + _limb("right_arm", "0 -0.2 0.2", joints=7, length=0.08), pos="0 0 0.1")}
    </body>""", """<actuator><velocity name="left" joint="left_wheel" kv="5"/>
      <velocity name="right" joint="right_wheel" kv="5"/></actuator>""")
# Unitree G1 with hands: a thumb of three joints beside two fingers of two.
ARM_WITH_HAND = _robot("arm_with_hand", _chain(
    "arm", 6, _finger("thumb", 0.03, 3) + _finger("index", 0.0, 2) + _finger("middle", -0.03, 2)))
ARM_WITH_DEXTEROUS_HAND = _robot("arm_with_dexterous_hand", _chain(
    "arm", 6, "".join(_finger(f"finger_{i}", 0.03 * (i - 1.5), 3) for i in range(4))))
# A head beside an arm is not a hand: the limb carries on into the arm.
ARM_WITH_HEAD = _robot("arm_with_head", _chain(
    "lift", 1, _limb("head", "0 0 0.3", joints=2, length=0.05) + _limb("arm", "0.1 0 0.2", joints=6, length=0.1)))

SIX_JOINTS = "".join(f'<joint name="root_t{a}" type="slide" axis="{axis}"/>' for a, axis in zip("xyz", ("1 0 0", "0 1 0", "0 0 1"))) \
    + "".join(f'<joint name="root_r{a}" axis="{axis}"/>' for a, axis in zip("xyz", ("1 0 0", "0 1 0", "0 0 1")))
# MS-Human-700: the pelvis moves on three slides and three hinges instead of a free joint.
JOINT_FLOATING_BIPED = _robot("joint_floating_biped", f"""
    <body name="pelvis" pos="0 0 0.92">{SIX_JOINTS}<geom type="box" size="0.08 0.12 0.05"/>
      {_limb("left_leg", "0 0.1 0", length=0.3)}{_limb("right_leg", "0 -0.1 0", length=0.3)}</body>""")
# The classic planar walker: forward, up and pitch only.
PLANAR_WALKER = _robot("planar_walker", f"""
    <body name="torso" pos="0 0 0.92"><joint name="rootx" type="slide" axis="1 0 0"/>
      <joint name="rootz" type="slide" axis="0 0 1"/><joint name="rooty" axis="0 1 0"/>
      <geom type="box" size="0.08 0.12 0.05"/>
      {_limb("left_leg", "0 0.1 0", length=0.3)}{_limb("right_leg", "0 -0.1 0", length=0.3)}</body>""")
# A hand-held gripper carried through space on six joints that nothing drives.
JOINT_FLOATING_GRIPPER = _robot("joint_floating_gripper", f"""
    <body name="palm" pos="0 0 0.5">{SIX_JOINTS}<geom type="box" size="0.03 0.05 0.02"/>
      <body name="left"><joint name="left_slide" type="slide" axis="0 1 0" range="0 0.04"/><geom size="0.01" pos="0 0.02 0.06"/></body>
      <body name="right"><joint name="right_slide" type="slide" axis="0 -1 0" range="0 0.04"/><geom size="0.01" pos="0 -0.02 0.06"/></body>
    </body>""")
# A lift column: one upright slide and a turn is not a body that moves freely.
LIFT_COLUMN = _robot("lift_column", f"""
    <body name="carriage" pos="0 0 0.5"><joint name="lift" type="slide" axis="0 0 1" range="0 1"/>
      <joint name="turn" axis="0 0 1"/><geom type="box" size="0.05 0.05 0.05"/>
      {_limb("arm", "0.1 0 0", joints=4, length=0.1)}</body>""")


def _omni_wheel(i: int, count: int = 3, reach_m: float = 0.15) -> str:
    """A hub turning about the line from the robot's centre, with free rollers round its rim."""
    angle = 360.0 * i / count
    x, y = reach_m * math.cos(math.radians(angle)), reach_m * math.sin(math.radians(angle))
    rollers = ""
    for r in range(ROLLERS):
        b = 2 * math.pi * r / ROLLERS
        rollers += (f'<body name="hub_{i}_roller_{r}" pos="0 {HUB_RADIUS * math.cos(b):.5f} {HUB_RADIUS * math.sin(b):.5f}">'
                    f'<joint name="hub_{i}_roller_{r}" axis="0 {-math.sin(b):.5f} {math.cos(b):.5f}"/>'
                    f'<geom size="{ROLLER_RADIUS}"/></body>')
    return (f'<body name="hub_{i}" pos="{x:.5f} {y:.5f} 0" euler="0 0 {angle}"><joint name="hub_{i}" axis="1 0 0"/>'
            f'<geom type="cylinder" fromto="-0.01 0 0 0.01 0 0" size="{HUB_RADIUS}"/>{rollers}</body>')


# Robot Soccer Kit: three driven hubs at 120 degrees, each rimmed with passive rollers.
OMNI = _robot("omni", f"""
    <body name="base" pos="0 0 {HUB_RADIUS + ROLLER_RADIUS}"><freejoint/><geom type="cylinder" size="0.12 0.02" pos="0 0 0.02"/>
      {"".join(_omni_wheel(i) for i in range(3))}</body>""",
              "<actuator>" + "".join(f'<velocity name="spin_{i}" joint="hub_{i}" kv="2"/>' for i in range(3)) + "</actuator>")
# Hello Robot Stretch 2: two motors, "forward" and "turn", each pull both wheels through a tendon.
TENDON_DRIVE = _robot("tendon_drive", f"""
    <body name="base" pos="0 0 0.1"><freejoint/><geom type="box" size="0.15 0.12 0.04" pos="0 0 0.05"/>
      {_wheel("wheel_l", "0 0.15 0")}{_wheel("wheel_r", "0 -0.15 0")}</body>""", """
  <tendon><fixed name="forward"><joint joint="wheel_l" coef="0.5"/><joint joint="wheel_r" coef="0.5"/></fixed>
    <fixed name="turn"><joint joint="wheel_l" coef="-0.5"/><joint joint="wheel_r" coef="0.5"/></fixed></tendon>
  <actuator><motor name="forward" tendon="forward"/><motor name="turn" tendon="turn"/></actuator>""")


# A machine's axes are driven by motors; a free body's root joints are not. Same joints as the planar walker.
DRIVEN_GANTRY = _robot("driven_gantry", f"""
    <body name="carriage" pos="0 0 0.5"><joint name="travel" type="slide" axis="1 0 0" range="-1 1"/>
      <joint name="lift" type="slide" axis="0 0 1" range="0 0.5"/><joint name="spin" axis="0 1 0"/>
      <geom type="box" size="0.05 0.05 0.05"/>{_limb("wrist", "0 0 0", joints=3, length=0.1)}</body>""",
                       """<actuator><position name="travel" joint="travel" kp="100"/>
      <position name="lift" joint="lift" kp="100"/><position name="spin" joint="spin" kp="100"/></actuator>""")
# UMI gripper: the same six root joints, each with a motor. Not a free body, and not a base on the floor (it tilts).
DRIVEN_SIX_AXES = _robot("driven_six_axes", JOINT_FLOATING_GRIPPER.decode().split("<worldbody>")[1].split("</worldbody>")[0],
                         "<actuator>" + "".join(f'<position name="m_{j}" joint="root_{j}" kp="100"/>'
                                                for j in ("tx", "ty", "tz", "rx", "ry", "rz")) + "</actuator>")
PLANAR_BASE_WITH_LIFT = _robot("planar_lift", f"""
    <body name="platform" pos="0 0 0.5"><joint name="base_x" type="slide" axis="1 0 0"/>
      <joint name="base_y" type="slide" axis="0 1 0"/><joint name="base_turn" axis="0 0 1"/>
      <joint name="lift" type="slide" axis="0 0 1" range="0 0.5"/>
      <geom type="cylinder" size="0.25 0.1"/></body>""",
                               "<actuator>" + "".join(f'<position name="{j}" joint="{j}" kp="100"/>'
                                                      for j in ("base_x", "base_y", "base_turn", "lift")) + "</actuator>")
TORSO_ARM_HEAD = _robot("torso_arm_head", _chain(
    "torso", 4, _limb("arm", "0.1 0 0.2", joints=3, length=0.1) + _limb("head", "0 0 0.3", joints=2, length=0.05)))
# A rover whose four driven wheels toe in by five degrees is not an omni base.
ROVER = _robot("rover", """
    <body name="chassis" pos="0 0 0.1"><freejoint/><geom type="box" size="0.25 0.1 0.03" pos="0 0 0.05"/>"""
               + "".join(f'<body name="w{i}" pos="{x} {y} 0" euler="0 0 {toe}"><joint name="w{i}" axis="0 1 0"/>'
                         '<geom type="cylinder" size="0.1 0.02" euler="90 0 0"/></body>'
                         for i, (x, y, toe) in enumerate(((.2, .15, 5), (.2, -.15, -5), (-.2, .15, -5), (-.2, -.15, 5))))
               + "</body>", "<actuator>" + "".join(f'<velocity name="m{i}" joint="w{i}" kv="5"/>' for i in range(4)) + "</actuator>")
MANY_JOINTS, CHAIN_LINKS, MANY_JOINTS_SECONDS = 2000, 25, 3.0


def _rope(name: str, y: float) -> str:
    inner = ""
    for i in reversed(range(CHAIN_LINKS)):
        inner = (f'<body name="{name}_{i}" pos="{"0 " + str(y) + " 0" if i == 0 else "0.02 0 0"}">'
                 f'<joint name="{name}_j{i}" axis="0 1 0"/><geom size="0.008"/>{inner}</body>')
    return inner


def _top(profile) -> list:
    return [limb for limb in profile.limbs if limb.carried_by is None]


def test_a_torso_that_carries_two_arms_is_a_limb_and_so_are_its_arms():
    p = _profile(WHEELED_HUMANOID)
    assert (p.kind, p.drive, len(p.wheels)) == ("mobile_manipulator", "differential", 2)
    by_end = {limb.tool_body: limb for limb in p.limbs}
    assert sorted(len(limb.joints) for limb in p.limbs) == [4, 7, 7]
    torso = by_end["torso_3"]
    assert torso.carried_by is None and torso.joints == [f"torso_j{i}" for i in range(4)]
    arms = [limb for limb in p.limbs if limb.carried_by == "torso_3"]
    assert len(arms) == 2 and all(limb.joints[0].endswith("_arm_j0") for limb in arms)


def test_an_arm_ends_where_its_hand_begins_and_the_thumb_is_not_lost():
    p = _profile(ARM_WITH_HAND)
    arm, thumb = p.limbs
    assert (p.kind, arm.tool_body, len(arm.joints), arm.carried_by) == ("arm", "arm_5", 6, None)
    assert (thumb.joints, thumb.carried_by) == ([f"thumb_j{i}" for i in range(3)], "arm_5")


def test_a_small_arm_beside_a_head_on_a_torso_is_carried_by_the_torso():
    """Three joints is not clearly more than a head's two, so the torso ends there; the arm must still be listed."""
    torso, arm = _profile(TORSO_ARM_HEAD).limbs
    assert (torso.tool_body, len(torso.joints), torso.carried_by) == ("torso_3", 4, None)
    assert (arm.joints, arm.carried_by) == ([f"arm_j{i}" for i in range(3)], "torso_3")


def test_an_arm_with_a_many_jointed_hand_is_still_one_arm():
    p = _profile(ARM_WITH_DEXTEROUS_HAND)
    assert p.kind == "arm" and [limb.tool_body for limb in _top(p)] == ["arm_5"]
    fingers = [limb for limb in p.limbs if limb.carried_by == "arm_5"]
    assert len(fingers) == 4 and all(len(f.joints) == 3 for f in fingers)
    assert any("4 of them hang from another limb" in reason for reason in p.kind_reasons)


def test_a_head_beside_an_arm_does_not_end_the_limb():
    (arm,) = _profile(ARM_WITH_HEAD).limbs
    assert arm.tool_body == "arm_5" and arm.joints == ["lift_j0", *(f"arm_j{i}" for i in range(6))]


@pytest.mark.parametrize(("name", "xml", "kind", "mobility", "limbs"), [
    ("a biped on six root joints", JOINT_FLOATING_BIPED, "legged", "floating", 2),
    ("a planar walker", PLANAR_WALKER, "legged", "floating", 2),
    ("a hand-held gripper on six joints", JOINT_FLOATING_GRIPPER, "other", "floating", 0),
    ("a gantry that lifts, travels and spins on motors", DRIVEN_GANTRY, "arm", "fixed", 1),
    ("a gripper on six motor-driven axes", DRIVEN_SIX_AXES, "arm", "fixed", 1),
    ("a base that drives on joints and has a lift on the same body", PLANAR_BASE_WITH_LIFT, "mobile_base", "planar", 0),
    ("an arm on a lift column", LIFT_COLUMN, "arm", "fixed", 1),
])
def test_a_base_that_moves_freely_on_its_own_joints(name, xml, kind, mobility, limbs):
    p = _profile(xml)
    assert (p.kind, p.base.mobility, len(p.limbs)) == (kind, mobility, limbs), name


def test_the_joints_a_base_floats_on_are_not_part_of_its_legs():
    p = _profile(JOINT_FLOATING_BIPED)
    assert all(len(limb.joints) == 3 and not any(j.startswith("root_") for j in limb.joints) for limb in p.limbs)
    assert "its own joints" in p.base.note


def test_wheels_that_carry_rollers_are_wheels_and_their_rollers_are_not():
    p = _profile(OMNI)
    assert (p.kind, p.drive) == ("mobile_base", "omni")
    assert sorted(w.joint for w in p.wheels) == ["hub_0", "hub_1", "hub_2"]
    assert all(w.driven and w.rollers == ROLLERS for w in p.wheels)
    assert all(w.radius_m == pytest.approx(HUB_RADIUS + ROLLER_RADIUS, abs=0.003) for w in p.wheels)


def test_a_motor_that_pulls_a_wheel_through_a_tendon_drives_it():
    p = _profile(TENDON_DRIVE)
    assert p.drive == "differential"
    assert {w.joint: (w.driven, w.actuator) for w in p.wheels} == {
        "wheel_l": (True, "forward"), "wheel_r": (True, "forward")}


def test_wheels_that_toe_in_a_little_are_not_an_omni_base():
    p = _profile(ROVER)
    assert (len(p.wheels), p.drive) == (4, "multi_wheel")


def test_a_model_with_thousands_of_free_hinges_is_read_in_seconds():
    """Ropes and cables are chains of unlimited flat hinges: every one is a wheel candidate. The reader runs on the
    simulation worker during an upload, so it must not take quadratic time in the joint count (it took 12 s)."""
    ropes = "".join(_rope(f"rope{r}", 0.02 * r) for r in range(MANY_JOINTS // CHAIN_LINKS))
    model = mujoco.MjModel.from_xml_string(_robot("ropes", f'<body name="hub" pos="0 0 1"><freejoint/><geom size="0.05"/>{ropes}</body>').decode())
    start = time.perf_counter()
    profile = robot_profile.describe(model)
    assert time.perf_counter() - start < MANY_JOINTS_SECONDS
    assert profile.moving_joints == MANY_JOINTS and profile.wheels == []
