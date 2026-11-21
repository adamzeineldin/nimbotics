"""The robot profile: what kind of robot an upload is and what it carries (wheels, base, motors, sensors), read from
the model as it was uploaded. No robot is turned away for its shape: a wheelchair is stored with its profile."""

from __future__ import annotations

import math

import mujoco
import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.services import robot_profile, uploads
from app.services.robot_catalog import ROBOTS, unregister
from tests.test_robot_kinds import MOBILE, QUADRUPED, TORSO, _arm, _robot

BEAMS = 8


def _caster(name: str, x: float, y: float) -> str:
    return f"""
      <body name="{name}" pos="{x} {y} -0.15"><joint name="{name}_swivel" axis="0 0 1"/><geom size="0.02"/>
        <body name="{name}_wheel" pos="-0.03 0 -0.08"><joint name="{name}_roll" axis="0 1 0"/>
          <geom type="cylinder" size="0.07 0.015" euler="90 0 0"/></body></body>"""


def _beam(i: int) -> str:
    angle = 2 * math.pi * i / BEAMS
    return f'<site name="beam_{i}" zaxis="{math.cos(angle):.4f} {math.sin(angle):.4f} 0"/>'


WHEELCHAIR = _robot("wheelchair", f"""
    <body name="chassis" pos="0 0 0.3"><freejoint name="chassis_free"/>
      <geom type="box" size="0.3 0.25 0.1" density="300"/>
      <camera name="front_cam" pos="0.3 0 0.3" resolution="640 480" fovy="70"/>
      <site name="imu" pos="0 0 0.05"/>
      <body name="lidar" pos="0.25 0 0.2"><geom type="cylinder" size="0.03 0.02"/>{"".join(_beam(i) for i in range(BEAMS))}</body>
      <body name="wheel_left" pos="-0.1 0.3 0"><joint name="wheel_left" axis="0 1 0"/>
        <geom type="cylinder" size="0.3 0.02" euler="90 0 0"/></body>
      <body name="wheel_right" pos="-0.1 -0.3 0"><joint name="wheel_right" axis="0 1 0"/>
        <geom type="cylinder" size="0.3 0.02" euler="90 0 0"/></body>
      {_caster("caster_left", 0.3, 0.2)}{_caster("caster_right", 0.3, -0.2)}
    </body>""", f"""
  <actuator><velocity name="drive_left" joint="wheel_left" kv="20"/><velocity name="drive_right" joint="wheel_right" kv="20"/></actuator>
  <sensor>
    <accelerometer name="imu_acc" site="imu"/><gyro name="imu_gyro" site="imu"/>
    {"".join(f'<rangefinder name="range_{i}" site="beam_{i}"/>' for i in range(BEAMS))}
    <jointpos name="enc_left" joint="wheel_left"/><jointvel name="enc_right_speed" joint="wheel_right"/>
  </sensor>""")

URDF_CHAIR = b"""<?xml version="1.0"?>
<robot name="chair">
  <link name="base_link"><inertial><mass value="20"/><inertia ixx="1" iyy="1" izz="1" ixy="0" ixz="0" iyz="0"/></inertial>
    <collision><geometry><box size="0.6 0.5 0.2"/></geometry></collision></link>
  <link name="left_wheel"><inertial><mass value="1"/><inertia ixx="0.01" iyy="0.01" izz="0.01" ixy="0" ixz="0" iyz="0"/></inertial>
    <collision><origin rpy="1.5708 0 0"/><geometry><cylinder radius="0.3" length="0.04"/></geometry></collision></link>
  <link name="right_wheel"><inertial><mass value="1"/><inertia ixx="0.01" iyy="0.01" izz="0.01" ixy="0" ixz="0" iyz="0"/></inertial>
    <collision><origin rpy="1.5708 0 0"/><geometry><cylinder radius="0.3" length="0.04"/></geometry></collision></link>
  <joint name="left_wheel_joint" type="continuous"><parent link="base_link"/><child link="left_wheel"/>
    <origin xyz="0 0.3 0"/><axis xyz="0 1 0"/></joint>
  <joint name="right_wheel_joint" type="continuous"><parent link="base_link"/><child link="right_wheel"/>
    <origin xyz="0 -0.3 0"/><axis xyz="0 1 0"/></joint>
  <gazebo reference="base_link">
    <sensor name="front_lidar" type="gpu_lidar"><update_rate>10</update_rate>
      <lidar><scan><horizontal><samples>360</samples></horizontal></scan><range><min>0.1</min><max>12.0</max></range></lidar></sensor>
    <sensor name="depth_cam" type="rgbd_camera"><update_rate>30</update_rate>
      <camera><image><width>848</width><height>480</height></image></camera></sensor>
    <sensor name="chair_imu" type="imu"><update_rate>100</update_rate></sensor>
  </gazebo>
</robot>"""


def _profile(xml: bytes):
    return robot_profile.describe(mujoco.MjModel.from_xml_string(xml.decode()))


def _by_kind(profile, kind: str):
    return [i for i in profile.instruments if i.kind == kind]


def test_a_wheelchair_is_a_wheeled_base_with_two_driven_wheels_and_two_casters():
    p = _profile(WHEELCHAIR)
    assert p.kind == "mobile_base" and p.drive == "differential"
    assert p.base.body == "chassis" and p.base.mobility == "floating"
    assert p.limbs == []
    wheels = {w.joint: w for w in p.wheels}
    assert set(wheels) == {"wheel_left", "wheel_right", "caster_left_roll", "caster_right_roll"}
    assert wheels["wheel_left"].driven and wheels["wheel_left"].actuator == "drive_left"
    assert wheels["wheel_left"].radius_m == pytest.approx(0.3, abs=1e-3)
    caster = wheels["caster_left_roll"]
    assert not caster.driven and caster.swivel_joint == "caster_left_swivel"
    assert caster.radius_m == pytest.approx(0.07, abs=1e-3)
    assert {(a.name, a.kind, a.drives) for a in p.actuators} == {
        ("drive_left", "velocity", "wheel_left"), ("drive_right", "velocity", "wheel_right")}
    assert any("wheel" in reason for reason in p.kind_reasons)


def test_the_wheelchairs_sensors_are_grouped_into_instruments():
    p = _profile(WHEELCHAIR)
    (imu,) = _by_kind(p, "imu")
    assert imu.name == "imu" and imu.mounted_on == "chassis"
    assert imu.channels == ["imu_acc", "imu_gyro"] and imu.measures == ["accelerometer", "gyro"] and imu.readings == 6
    (lidar,) = _by_kind(p, "range")
    assert lidar.mounted_on == "lidar" and lidar.details["beams"] == BEAMS and lidar.readings == BEAMS
    (camera,) = _by_kind(p, "camera")
    assert camera.name == "front_cam" and camera.mounted_on == "chassis"
    assert (camera.details["width"], camera.details["height"], camera.details["fovy_deg"]) == (640, 480, 70.0)
    (joints,) = _by_kind(p, "joint_state")
    assert joints.targets == ["wheel_left", "wheel_right"] and joints.measures == ["jointpos", "jointvel"]
    assert all(i.source == "model" and i.simulated for i in p.instruments)


def _limb(name: str, pos: str, joints: int = 3, length: float = 0.2, axis: str = "0 1 0") -> str:
    """A chain of `joints` hinged capsules hanging down from pos."""
    inner = ""
    for i in reversed(range(joints)):
        inner = (f'<body name="{name}_{i}" pos="{pos if i == 0 else f"0 0 -{length}"}">'
                 f'<joint name="{name}_j{i}" axis="{axis}" range="-90 90"/>'
                 f'<geom type="capsule" fromto="0 0 0 0 0 -{length}" size="0.02"/>{inner}</body>')
    return inner


def _wheel(name: str, pos: str, radius: float = 0.1) -> str:
    return (f'<body name="{name}" pos="{pos}"><joint name="{name}" axis="0 1 0"/>'
            f'<geom type="cylinder" size="{radius} 0.02" euler="90 0 0"/></body>')


QUADROTOR = _robot("quadrotor", """
    <body name="frame" pos="0 0 1"><freejoint/><geom type="box" size="0.1 0.1 0.02"/>
      <site name="imu"/>""" + "".join(f'<site name="rotor_{i}" pos="{x} {y} 0"/>' for i, (x, y) in enumerate(
          ((.1, .1), (.1, -.1), (-.1, .1), (-.1, -.1)))) + "</body>", "<actuator>" + "".join(
              f'<motor name="thrust_{i}" site="rotor_{i}" gear="0 0 1 0 0 {0.02 * (-1) ** i}" ctrlrange="0 10"/>'
              for i in range(4)) + '</actuator><sensor><gyro site="imu"/><accelerometer site="imu"/></sensor>')
HUMANOID = _robot("humanoid", f"""
    <body name="pelvis" pos="0 0 1"><freejoint/><geom type="box" size="0.08 0.12 0.2" pos="0 0 0.2"/>
      {_limb("left_leg", "0 0.1 0", length=0.3)}{_limb("right_leg", "0 -0.1 0", length=0.3)}
      {_limb("left_arm", "0 0.2 0.4")}{_limb("right_arm", "0 -0.2 0.4")}
    </body>""")
CAR = _robot("car", f"""
    <body name="chassis" pos="0 0 0.1"><freejoint/><geom type="box" size="0.25 0.1 0.03" pos="0 0 0.05"/>
      {_wheel("rear_left", "-0.2 0.15 0")}{_wheel("rear_right", "-0.2 -0.15 0")}
      <body name="steer_left" pos="0.2 0.15 0"><joint name="steer_left" axis="0 0 1" range="-35 35"/><geom size="0.01"/>
        {_wheel("front_left", "0 0 0")}</body>
      <body name="steer_right" pos="0.2 -0.15 0"><joint name="steer_right" axis="0 0 1" range="-35 35"/><geom size="0.01"/>
        {_wheel("front_right", "0 0 0")}</body>
    </body>""", """<actuator><velocity name="drive_l" joint="rear_left" kv="5"/><velocity name="drive_r" joint="rear_right" kv="5"/>
      <position name="steer_l" joint="steer_left" kp="20"/><position name="steer_r" joint="steer_right" kp="20"/></actuator>""")
HAND = _robot("hand", '<body name="palm" pos="0 0 0.5"><geom type="box" size="0.04 0.05 0.01"/>' + "".join(
    _limb(f"finger_{i}", f"0 {0.03 * (i - 1.5):.3f} 0", length=0.03) for i in range(4)) + "</body>")
# A base that drives on its own joints (x, y, turn) with no wheel shapes, carrying nothing.
PLANAR_BASE = _robot("planar", """
    <body name="platform" pos="0 0 0.1"><joint name="base_x" type="slide" axis="1 0 0"/>
      <joint name="base_y" type="slide" axis="0 1 0"/><joint name="base_turn" axis="0 0 1"/>
      <geom type="cylinder" size="0.25 0.1"/></body>""")
PLANAR_ARM = PLANAR_BASE.replace(b'<geom type="cylinder" size="0.25 0.1"/>',
                                 b'<geom type="cylinder" size="0.25 0.1"/>' + _arm("", "0 0 0.1").encode())
RAIL_ARM = _robot("rail", f"""
    <body name="carriage" pos="0 0 0.05"><joint name="rail" type="slide" axis="1 0 0" range="-1 1"/>
      <geom type="box" size="0.1 0.1 0.05"/>{_arm("", "0 0 0.05")}</body>""")
GRIPPER = _robot("gripper", """
    <body name="palm" pos="0 0 0.3"><geom type="box" size="0.03 0.05 0.02"/>
      <body name="left"><joint name="left_slide" type="slide" axis="0 1 0" range="0 0.04"/><geom type="box" size="0.01 0.005 0.04" pos="0 0.02 0.06"/></body>
      <body name="right"><joint name="right_slide" type="slide" axis="0 -1 0" range="0 0.04"/><geom type="box" size="0.01 0.005 0.04" pos="0 -0.02 0.06"/></body>
    </body>""")
BALL = _robot("ball", "<body name='b'><freejoint/><geom size='0.1'/></body>")


@pytest.mark.parametrize(("name", "xml", "kind", "mobility", "wheels", "limbs"), [
    ("an arm on wheels", MOBILE, "mobile_manipulator", "floating", 4, 1),
    ("a two-armed torso", TORSO, "multi_limb", "fixed", 0, 2),
    ("a quadruped", QUADRUPED, "legged", "floating", 0, 4),
    ("a humanoid", HUMANOID, "legged", "floating", 0, 4),
    ("a quadrotor", QUADROTOR, "aerial", "floating", 0, 0),
    ("a car with steering", CAR, "mobile_base", "floating", 4, 0),
    ("a hand", HAND, "multi_limb", "fixed", 0, 4),
    ("a base that drives on joints", PLANAR_BASE, "mobile_base", "planar", 0, 0),
    ("an arm on a base that drives on joints", PLANAR_ARM, "mobile_manipulator", "planar", 0, 1),
    ("an arm on a rail", RAIL_ARM, "arm", "fixed", 0, 1),
    ("a gripper alone", GRIPPER, "other", "fixed", 0, 0),
    ("a ball", BALL, "other", "floating", 0, 0),
])
def test_many_shapes_are_named_from_their_parts(name, xml, kind, mobility, wheels, limbs):
    p = _profile(xml)
    assert (p.kind, p.base.mobility, len(p.wheels), len(p.limbs)) == (kind, mobility, wheels, limbs), name
    assert p.kind_reasons


CUBE = b'<body name="cube" pos="1 0 0.05"><freejoint/><geom type="box" size="0.05 0.05 0.05"/></body></worldbody>'
GANTRY_ARM = _robot("gantry", f"""
    <body name="bridge" pos="0 0 0.05"><joint name="gantry_x" type="slide" axis="1 0 0" range="-1 1"/>
      <joint name="gantry_y" type="slide" axis="0 1 0" range="-1 1"/>
      <geom type="box" size="0.1 0.1 0.05"/>{_arm("", "0 0 0.05")}</body>""")
# A free body on a tall stand with two limbs that end well above the ground (a free-flying two-armed robot).
FLOATER = _robot("floater", f"""
    <body name="hub" pos="0 0 1"><freejoint/><geom type="capsule" fromto="0 0 0 0 0 -0.95" size="0.04"/>
      {_limb("left", "0 0.2 0.4", length=0.1)}{_limb("right", "0 -0.2 0.4", length=0.1)}</body>""")
HOPPER = _robot("hopper", f"""
    <body name="body" pos="0 0 0.7"><freejoint/><geom type="box" size="0.1 0.1 0.05"/>{_limb("leg", "0 0 0")}</body>""")


@pytest.mark.parametrize(("name", "xml", "kind", "base", "mobility"), [
    ("a quadruped beside a loose cube", QUADRUPED.replace(b"</worldbody>", CUBE), "legged", "trunk", "floating"),
    ("an arm on a bolted-down gantry", GANTRY_ARM, "arm", "bridge", "fixed"),
    ("a free body whose limbs do not reach the ground", FLOATER, "multi_limb", "hub", "floating"),
    ("a hopper on one leg", HOPPER, "legged", "body", "floating"),
])
def test_shapes_that_are_easy_to_misread(name, xml, kind, base, mobility):
    p = _profile(xml)
    assert (p.kind, p.base.body, p.base.mobility) == (kind, base, mobility), name


def test_motors_that_stick_to_things_are_not_thrusters():
    """Four adhesion motors act on the body itself, as a rotor's thrust does on its site, but they lift nothing."""
    grips = "".join(f'<adhesion name="grip_{i}" body="frame" ctrlrange="0 1" gain="1"/>' for i in range(4))
    profile = _profile(_robot("sticky", '<body name="frame" pos="0 0 1"><freejoint/><geom type="box" size="0.1 0.1 0.02"/></body>',
                              f"<actuator>{grips}</actuator>"))
    assert [a.transmission for a in profile.actuators] == ["body"] * 4 and profile.kind == "other"


def test_the_car_is_steered_and_the_quadrotor_lists_its_thrusters():
    car = _profile(CAR)
    assert car.drive == "steered"
    assert {w.joint: w.steer_joint for w in car.wheels if w.steer_joint} == {
        "front_left": "steer_left", "front_right": "steer_right"}
    assert {w.joint for w in car.wheels if w.driven} == {"rear_left", "rear_right"}
    drone = _profile(QUADROTOR)
    assert [a.transmission for a in drone.actuators] == ["site"] * 4
    assert any("4 thrusters" in reason for reason in drone.kind_reasons)
    assert [i.kind for i in drone.instruments] == ["imu"]


def test_a_limb_on_a_driving_base_does_not_count_the_bases_own_joints():
    (limb,) = _profile(PLANAR_ARM).limbs
    assert limb.joints == ["base_yaw", "shoulder_pitch", "elbow_pitch", "wrist_roll", "wrist_pitch", "flange_roll"]


def test_an_arms_spinning_last_joint_is_not_a_wheel():
    """A continuous flange joint on a raised arm is round and unlimited, but it neither lies flat nor touches down."""
    spinning = MOBILE.replace(b'<joint name="flange_roll" axis="0 0 1" range="-170 170"/>',
                              b'<joint name="flange_roll" axis="0 1 0"/>')
    assert spinning != MOBILE
    assert len(_profile(spinning).wheels) == 4


def test_a_fixed_wheeled_base_says_it_cannot_drive_yet():
    fixed = WHEELCHAIR.replace(b'<freejoint name="chassis_free"/>', b"")
    p = _profile(fixed)
    assert p.kind == "mobile_base" and p.base.mobility == "fixed"
    assert any("fixed to the world" in n for n in p.notes)


def test_urdf_gazebo_sensors_are_listed_as_declared_not_simulated(tmp_path):
    path = tmp_path / "chair.urdf"
    path.write_bytes(URDF_CHAIR)
    declared = {i.name: i for i in robot_profile.declared_instruments(path)}
    assert set(declared) == {"front_lidar", "depth_cam", "chair_imu"}
    lidar = declared["front_lidar"]
    assert lidar.kind == "range" and lidar.mounted_on == "base_link"
    assert lidar.source == "urdf_gazebo" and not lidar.simulated
    assert lidar.details == {"declared_type": "gpu_lidar", "update_rate_hz": 10.0, "beams": 360,
                             "range_min_m": 0.1, "range_max_m": 12.0}
    assert declared["depth_cam"].kind == "camera" and declared["depth_cam"].details["width"] == 848
    assert declared["chair_imu"].kind == "imu"
    assert robot_profile.declared_instruments(tmp_path / "missing.urdf") == []


def test_odd_numbers_in_declared_sensors_are_left_out_not_fatal(tmp_path):
    path = tmp_path / "chair.urdf"
    path.write_bytes(URDF_CHAIR.replace(b"<samples>360</samples>", b"<samples>nan</samples>")
                     .replace(b"<width>848</width>", b"<width>1e999</width>")
                     .replace(b"<update_rate>100</update_rate>", b"<update_rate>inf</update_rate>"))
    declared = {i.name: i for i in robot_profile.declared_instruments(path)}
    assert "beams" not in declared["front_lidar"].details and declared["front_lidar"].details["range_max_m"] == 12.0
    assert "width" not in declared["depth_cam"].details
    assert "update_rate_hz" not in declared["chair_imu"].details


def test_declared_sensors_are_not_read_from_a_file_that_is_not_utf8(tmp_path):
    path = tmp_path / "chair.urdf"
    path.write_bytes(URDF_CHAIR.decode().replace("<?xml version=\"1.0\"?>", "").encode("utf-16"))
    assert robot_profile.declared_instruments(path) == []
    with pytest.raises(uploads.UploadError, match="UTF-8"):
        uploads.check_xml(tmp_path)


SHAPELESS = '<inertial pos="0 0 0" mass="1" diaginertia="0.01 0.01 0.01"/>'


def test_a_shapeless_wheel_is_taken_on_its_name_but_a_wheelchair_part_is_not():
    p = _profile(_robot("named", f"""
    <body name="frame" pos="0 0 0.3"><freejoint/><geom type="box" size="0.3 0.2 0.05"/>
      <body name="left_wheel" pos="0 0.3 0">{SHAPELESS}<joint name="left_wheel_joint" axis="0 1 0"/></body>
      <body name="wheelchair_footrest" pos="0.3 0 0">{SHAPELESS}<joint name="wheelchair_footrest_roll" axis="0 1 0"/></body>
      <body name="steering_wheel" pos="0 0 0.3">{SHAPELESS}<joint name="steering_wheel_turn" axis="1 0 0"/></body>
    </body>"""))
    assert [(w.joint, w.evidence, w.radius_m) for w in p.wheels] == [("left_wheel_joint", "name", None)]


def test_a_square_part_on_a_free_hinge_is_not_a_wheel():
    p = _profile(_robot("feet", """
    <body name="frame" pos="0 0 0.3"><freejoint/><geom type="box" size="0.3 0.2 0.05"/>
      <body name="foot" pos="0 0 -0.2"><joint name="foot_pitch" axis="0 1 0"/><geom type="box" size="0.1 0.02 0.1"/></body>
    </body>"""))
    assert p.wheels == [] and p.kind == "other"


def test_a_limited_caster_swivel_is_still_a_caster_and_a_motor_makes_it_steering():
    limited = WHEELCHAIR.replace(b'_swivel" axis="0 0 1"/>', b'_swivel" axis="0 0 1" range="-180 180"/>')
    assert limited != WHEELCHAIR
    p = _profile(limited)
    assert p.drive == "differential"
    assert {w.swivel_joint for w in p.wheels if not w.driven} == {"caster_left_swivel", "caster_right_swivel"}
    steered = _profile(limited.replace(b"</actuator>", b'<position name="steer" joint="caster_left_swivel" kp="50"/></actuator>'))
    assert steered.drive == "steered"
    assert {w.joint: w.steer_joint for w in steered.wheels}["caster_left_roll"] == "caster_left_swivel"


def test_a_shape_that_cannot_touch_anything_does_not_hide_the_wheels():
    """A visual-only marker below the wheels is not the ground the wheels are measured against."""
    marked = WHEELCHAIR.replace(b'<site name="imu" pos="0 0 0.05"/>',
                                b'<site name="imu" pos="0 0 0.05"/><geom size="0.05" pos="0 0 -0.9" contype="0" conaffinity="0"/>')
    assert marked != WHEELCHAIR
    assert len(_profile(marked).wheels) == 4


def test_a_very_large_robot_is_listed_up_to_a_limit_and_says_what_was_left_out():
    many = robot_profile.MAX_LISTED + 12
    bodies = "".join(f'<body name="b{i}" pos="{i} 0 1"><joint name="j{i}" axis="0 0 1"/><geom size="0.05"/></body>'
                     for i in range(many))
    motors = "".join(f'<motor name="m{i}" joint="j{i}"/>' for i in range(many))
    p = _profile(_robot("many", bodies, f"<actuator>{motors}</actuator>"))
    assert len(p.actuators) == robot_profile.MAX_LISTED
    assert any(f"{many} motors" in n and "first" in n for n in p.notes)


# ---------------------------------------------------------------- through the API
@pytest.fixture(scope="module")
def client(tmp_path_factory):
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr("app.main.DATABASE", tmp_path_factory.mktemp("profile") / "profile.db")
        with TestClient(create_app()) as c:
            yield c
    for rid in [r for r, d in ROBOTS.items() if d.source == "upload" and r.startswith("up_profile")]:
        unregister(rid)


def _upload(client, name: str, data: bytes, filename: str = "robot.xml", **params):
    return client.post("/api/robots/upload", params={"name": name, "filename": filename, **params}, content=data)


def test_a_wheelchair_upload_is_stored_with_its_profile_without_choosing_a_mode(client):
    r = _upload(client, "Profile chair", WHEELCHAIR, mode="auto")
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["robot"] is None
    profile = body["model"]["profile"]
    assert profile["kind"] == "mobile_base" and profile["read_from"] == "original_model"
    assert len(profile["wheels"]) == 4
    assert {i["kind"] for i in profile["instruments"]} == {"imu", "range", "camera", "joint_state"}
    listed = {m["robot_id"]: m for m in client.get("/api/robots/models").json()}
    assert listed[body["model"]["robot_id"]]["profile"]["kind"] == "mobile_base"


def test_a_urdf_upload_keeps_its_declared_sensors(client):
    r = _upload(client, "Profile urdf chair", URDF_CHAIR, filename="chair.urdf", mode="auto")
    assert r.status_code == 201, r.text
    profile = r.json()["model"]["profile"]
    assert profile["kind"] == "mobile_base" and len(profile["wheels"]) == 2
    declared = [i for i in profile["instruments"] if i["source"] == "urdf_gazebo"]
    assert {i["name"] for i in declared} == {"front_lidar", "depth_cam", "chair_imu"}
    assert not any(i["simulated"] for i in declared)


def test_auto_mode_still_asks_when_several_limbs_could_be_the_arm(client):
    asked = _upload(client, "Profile torso", TORSO, mode="auto")
    assert asked.status_code == 409 and len(asked.json()["detail"]["options"]) == 2


@pytest.mark.parametrize(("name", "xml", "joints"), [("Profile dog", QUADRUPED, 12), ("Profile hopper", HOPPER, 3)])
def test_auto_mode_stores_a_robot_whose_limbs_are_all_legs_without_asking(client, name, xml, joints):
    r = _upload(client, name, xml, mode="auto")
    assert r.status_code == 201, r.text
    model = r.json()["model"]
    assert r.json()["robot"] is None and (model["profile"]["kind"], model["joints"]) == ("legged", joints)


def test_a_humanoid_is_still_asked_because_its_arms_could_be_the_arm(client):
    asked = _upload(client, "Profile humanoid", HUMANOID, mode="auto")
    assert asked.status_code == 409
    assert {o["tool"] for o in asked.json()["detail"]["options"]} == {"left_leg_2", "right_leg_2", "left_arm_2", "right_arm_2"}


def test_a_free_body_whose_limbs_do_not_reach_the_ground_is_still_asked(client):
    assert _upload(client, "Profile floater", FLOATER, mode="auto").status_code == 409


def test_an_uploader_may_still_name_a_leg_as_the_arm(client):
    r = _upload(client, "Profile dog leg", QUADRUPED, mode="auto", tool="fl_calf")
    assert r.status_code != 422 or "No arm of" not in r.json()["detail"], r.text


def test_an_uploaded_arm_keeps_the_profile_of_the_whole_robot(client):
    """The arm runs with its base held still, but the passport still says what the robot was: wheels and motors."""
    r = _upload(client, "Profile mobile", MOBILE, mode="auto")
    assert r.status_code == 201, r.text
    robot_id = r.json()["robot"]["robot_id"]
    passport = client.get(f"/api/robots/{robot_id}").json()
    profile = passport["profile"]
    assert profile["kind"] == "mobile_manipulator" and profile["read_from"] == "original_model"
    assert len(profile["wheels"]) == 4 and all(w["driven"] for w in profile["wheels"])
    assert passport["field_provenance"]["profile"] == "model"
    # A recomputed passport keeps what was read from the upload (the prepared model has no wheels left).
    again = client.post(f"/api/robots/{robot_id}/profile").json()
    assert again["profile"]["kind"] == "mobile_manipulator" and len(again["profile"]["wheels"]) == 4


def test_catalog_arms_get_a_profile_too(client):
    profile = client.get("/api/robots/panda_01").json()["profile"]
    assert profile["kind"] == "arm" and profile["wheels"] == [] and profile["base"]["mobility"] == "fixed"
