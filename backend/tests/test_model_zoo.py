"""The robot reader against real manufacturer models: every robot in the pinned MuJoCo Menagerie commit.

The models are not in the repository (2.3 GB). Fetch them once with backend/scripts/fetch_test_models.sh; without
them these tests skip. Each row below says what the robot is, from the robot itself and not from what the reader
happened to print: a new misread shows up as a failure here, and gets a small fixture in
tests/test_robot_profile_shapes.py when it is fixed. Readings that are known to be wrong are listed in KNOWN_MISREADS
with the reason, and docs/KNOWN_LIMITATIONS.md says the same to users.
"""

from __future__ import annotations

import functools
import os
import time
from pathlib import Path
from typing import NamedTuple

import mujoco
import pytest

from app.services import robot_profile

ZOO = Path(os.environ.get("NIMBOTICS_TEST_MODELS_DIR") or Path(__file__).resolve().parents[1] / ".model_zoo" / "menagerie")
SLOWEST_READ_S = 1.0
pytestmark = pytest.mark.skipif(
    not ZOO.is_dir(), reason="real robot models not fetched: run backend/scripts/fetch_test_models.sh")


class Expected(NamedTuple):
    kind: str
    mobility: str
    wheels: int = 0
    driven: int = 0
    drive: str | None = None
    top_limbs: int | None = None  # limbs that hang from the base, not from another limb; None: not pinned


ARM = Expected("arm", "fixed", top_limbs=1)
QUADRUPED = Expected("legged", "floating", top_limbs=4)

ROBOTS: dict[str, Expected] = {
    # Arms on a fixed base, with or without a gripper.
    **{file: ARM for file in (
        "agilex_piper/piper.xml", "arx_l5/arx_l5.xml", "flexiv_rizon4/flexiv_rizon4.xml",
        "flexiv_rizon4s/flexiv_rizon4s.xml", "franka_emika_panda/panda.xml", "franka_emika_panda/panda_nohand.xml",
        "franka_fr3/fr3.xml", "franka_fr3_v2/fr3v2.xml", "google_robot/robot.xml", "i2rt_yam/yam.xml",
        "kinova_gen3/gen3.xml", "kuka_iiwa_14/iiwa14.xml", "low_cost_robot_arm/low_cost_robot_arm.xml",
        "rethink_robotics_sawyer/sawyer.xml", "robotis_omy_3m/omy_3m.xml", "robotstudio_so101/so101.xml",
        "seeed_rebot_devarm/seeed_rebot_devarm.xml", "trossen_vx300s/vx300s.xml", "trossen_wx250s/wx250s.xml",
        "trossen_wxai/wxai_follower.xml", "trs_so_arm100/so_arm100.xml", "ufactory_lite6/lite6.xml",
        "ufactory_lite6/lite6_gripper_wide.xml", "ufactory_xarm7/xarm7.xml", "unitree_z1/z1.xml",
        "unitree_z1/z1_gripper.xml", "universal_robots_ur10e/ur10e.xml", "universal_robots_ur5e/ur5e.xml")},
    # Two arms on one frame.
    "aloha/aloha.xml": Expected("multi_limb", "fixed", top_limbs=2),
    "trossen_wxai/wxai_follower_biarm.xml": Expected("multi_limb", "fixed", top_limbs=2),
    # Hands: the fingers are the limbs.
    "leap_hand/right_hand.xml": Expected("multi_limb", "fixed", top_limbs=4),
    "wonik_allegro/right_hand.xml": Expected("multi_limb", "fixed", top_limbs=4),
    "shadow_hand/right_hand.xml": Expected("multi_limb", "fixed", top_limbs=5),
    "shadow_hand/left_hand.xml": Expected("multi_limb", "fixed", top_limbs=5),
    "sharpa_wave/right_hand.xml": Expected("multi_limb", "fixed", top_limbs=5),
    "tetheria_aero_hand_open/right_hand.xml": Expected("multi_limb", "fixed", top_limbs=5),
    "shadow_dexee/shadow_dexee.xml": Expected("multi_limb", "fixed", top_limbs=3),
    # Quadrupeds.
    **{file: QUADRUPED for file in (
        "anybotics_anymal_b/anymal_b.xml", "anybotics_anymal_c/anymal_c.xml", "boston_dynamics_spot/spot.xml",
        "google_barkour_v0/barkour_v0.xml", "google_barkour_vb/barkour_vb.xml", "unitree_a1/a1.xml",
        "unitree_go1/go1.xml", "unitree_go2/go2.xml", "unitree_go2/go2_mjx.xml")},
    "boston_dynamics_spot/spot_arm.xml": Expected("legged", "floating", top_limbs=5),  # four legs and an arm
    # Bipeds and humanoids. A torso of three or more joints is a limb that carries the arms.
    "agility_cassie/cassie.xml": Expected("legged", "floating", top_limbs=2),
    "berkeley_humanoid/berkeley_humanoid.xml": Expected("legged", "floating", top_limbs=2),
    "apptronik_apollo/apptronik_apollo.xml": Expected("legged", "floating", top_limbs=3),
    "booster_t1/t1.xml": Expected("legged", "floating", top_limbs=4),
    "fourier_n1/n1.xml": Expected("legged", "floating", top_limbs=4),
    "pal_talos/talos_motor.xml": Expected("legged", "floating", top_limbs=4),
    "pndbotics_adam_lite/adam_lite.xml": Expected("legged", "floating", top_limbs=3),
    "robotis_op3/op3.xml": Expected("legged", "floating", top_limbs=4),
    "toddlerbot_2xc/toddlerbot_2xc.xml": Expected("legged", "floating"),
    "toddlerbot_2xm/toddlerbot_2xm.xml": Expected("legged", "floating"),
    "unitree_g1/g1.xml": Expected("legged", "floating", top_limbs=3),
    "unitree_g1/g1_with_hands.xml": Expected("legged", "floating", top_limbs=3),
    "unitree_h1/h1.xml": Expected("legged", "floating", top_limbs=4),
    # Living things modelled as robots: the pelvis of the human floats on six joints of its own.
    "ms_human_700/MS-Human-700.xml": Expected("legged", "floating"),
    "ms_human_700/MS-Human-700-Locomotion.xml": Expected("legged", "floating", top_limbs=2),
    "flybody/fruitfly.xml": Expected("legged", "floating"),
    # Drones.
    "bitcraze_crazyflie_2/cf2.xml": Expected("aerial", "floating", top_limbs=0),
    "skydio_x2/x2.xml": Expected("aerial", "floating", top_limbs=0),
    # Robots that drive.
    "hello_robot_stretch/stretch.xml": Expected("mobile_manipulator", "floating", 2, 2, "differential", 1),
    "hello_robot_stretch_3/stretch.xml": Expected("mobile_manipulator", "floating", 2, 2, "differential"),
    "pal_tiago/tiago_motor.xml": Expected("mobile_manipulator", "floating", 6, 2, "differential", 1),
    "pal_tiago/tiago.xml": Expected("mobile_manipulator", "floating", 6, 0, "unknown", 1),  # this file has no motors
    "pal_tiago_dual/tiago_dual_motor.xml": Expected("mobile_manipulator", "floating", 4, 4, "multi_wheel", 2),
    "rainbow_robotics_rby1/rby1a_1.2.xml": Expected("mobile_manipulator", "floating", 2, 2, "differential", 1),
    "rainbow_robotics_rby1/rby1m_1.2.xml": Expected("mobile_manipulator", "floating", 4, 4, "multi_wheel", 1),
    "rainbow_robotics_rby1/rby1m_1.3.xml": Expected("mobile_manipulator", "floating", 4, 4, "multi_wheel", 1),
    "robot_soccer_kit/robot_soccer_kit.xml": Expected("mobile_base", "floating", 3, 3, "omni", 0),
    "stanford_tidybot/base.xml": Expected("mobile_base", "planar", top_limbs=0),
    "stanford_tidybot/tidybot.xml": Expected("mobile_manipulator", "planar", top_limbs=1),
    # Parts, not robots: grippers, a camera.
    "franka_emika_panda/hand.xml": Expected("other", "fixed", top_limbs=0),
    "robotiq_2f85/2f85.xml": Expected("other", "fixed", top_limbs=0),
    "robotiq_2f85_v4/2f85.xml": Expected("other", "fixed", top_limbs=0),
    "ufactory_xarm7/hand.xml": Expected("other", "fixed", top_limbs=0),
    "realsense_d435i/d435i.xml": Expected("other", "fixed", top_limbs=0),
}

# What the reader says today where that is not what the robot is. Fixing one means moving its row to ROBOTS.
KNOWN_MISREADS: dict[str, tuple[Expected, str]] = {
    "umi_gripper/umi_gripper.xml": (
        Expected("arm", "fixed", top_limbs=1), "a hand-held gripper whose model moves it on six motor-driven axes: "
        "those axes read as a six-joint arm, since motors on a root's joints mark a machine and not a free body"),
    "dynamixel_2r/dynamixel_2r.xml": (
        Expected("other", "fixed", top_limbs=0), "a two-joint arm: a limb needs three joints, so it is not named an arm"),
    "iit_softfoot/softfoot.xml": (
        Expected("multi_limb", "fixed", top_limbs=5), "a passive foot of five flexible chains reads as five limbs"),
    "ms_human_700/MS-Human-700-Manipulation.xml": (
        Expected("multi_limb", "fixed"), "one human arm on a fixed pelvis; a second chain in the torso counts as a limb"),
}
# The mecanum bases (PAL TIAGo dual, RB-Y1 m) are "multi_wheel", not "omni": their models have plain wheels with no
# rollers and parallel axles, so nothing in the model says they can move sideways.

SENSORS: dict[str, set[str]] = {
    "unitree_go2/go2_mjx.xml": {"imu", "joint_state", "pose", "camera"},
    "agility_cassie/cassie.xml": {"imu", "joint_state", "pose", "camera"},
    "skydio_x2/x2.xml": {"imu", "pose", "camera"},
    "berkeley_humanoid/berkeley_humanoid.xml": {"imu", "pose", "force_torque", "camera"},
    "flexiv_rizon4s/flexiv_rizon4s.xml": {"force_torque"},
    "hello_robot_stretch_3/stretch.xml": {"imu", "camera"},
}


@functools.lru_cache(maxsize=None)
def _read(file: str):
    return robot_profile.describe(mujoco.MjModel.from_xml_path(str(ZOO / file)))


def _found(profile) -> Expected:
    return Expected(profile.kind, profile.base.mobility, len(profile.wheels), sum(w.driven for w in profile.wheels),
                    profile.drive, sum(1 for limb in profile.limbs if limb.carried_by is None))


def _check(file: str, expected: Expected) -> None:
    found = _found(_read(file))
    pinned = expected if expected.top_limbs is not None else expected._replace(top_limbs=found.top_limbs)
    assert found == pinned, file


@pytest.mark.parametrize("file", sorted(ROBOTS))
def test_a_real_robot_is_read_as_what_it_is(file):
    _check(file, ROBOTS[file])


@pytest.mark.parametrize("file", sorted(KNOWN_MISREADS))
def test_a_known_misread_still_reads_the_same_way(file):
    _check(file, KNOWN_MISREADS[file][0])


@pytest.mark.parametrize("file", sorted(SENSORS))
def test_a_real_robots_sensors_are_grouped_into_instruments(file):
    profile = _read(file)
    assert {i.kind for i in profile.instruments} == SENSORS[file]
    assert all(i.simulated and i.source == "model" for i in profile.instruments)


def test_every_robot_folder_has_a_pinned_reading():
    folders = {p.name for p in ZOO.iterdir() if p.is_dir() and not p.name.startswith(".") and any(p.glob("*.xml"))}
    pinned = {file.split("/")[0] for file in (*ROBOTS, *KNOWN_MISREADS)}
    assert folders - pinned == set(), "new model folders need a row in ROBOTS"


def test_every_model_file_is_read_without_error_and_quickly():
    """Every .xml that MuJoCo loads on its own (scenes, variants, left and right), 215 of them at this pin."""
    read, slowest = 0, 0.0
    for xml in sorted(ZOO.glob("*/*.xml")):
        try:
            model = mujoco.MjModel.from_xml_path(str(xml))
        except ValueError:
            continue  # a fragment meant to be included by another file
        start = time.perf_counter()
        profile = robot_profile.describe(model)
        slowest = max(slowest, time.perf_counter() - start)
        read += 1
        assert profile.kind_reasons and profile.moving_joints >= len({j for limb in profile.limbs for j in limb.joints}), xml
    assert read >= 200 and slowest < SLOWEST_READ_S


def test_a_scene_reads_the_same_as_the_robot_alone():
    """A floor, lights and a scene camera around the robot do not change what it is."""
    for robot, scene in (("unitree_go2/go2.xml", "unitree_go2/scene.xml"), ("skydio_x2/x2.xml", "skydio_x2/scene.xml"),
                         ("hello_robot_stretch_3/stretch.xml", "hello_robot_stretch_3/scene.xml"),
                         ("unitree_g1/g1.xml", "unitree_g1/scene.xml"), ("pal_tiago/tiago_motor.xml", "pal_tiago/scene_motor.xml")):
        alone, placed = _read(robot), _read(scene)
        assert (_found(alone), alone.limbs, alone.wheels) == (_found(placed), placed.limbs, placed.wheels), scene
