"""Sensor wiring end-to-end: uploading arms with sensors/cameras, retargeting actuator sensors on servo
replacement, surfacing instruments on RobotSummary, capsule observation facts, and transfer sensor compatibility."""

from __future__ import annotations

import io
import time
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.models.robot_profile import Instrument
from app.services.robot_catalog import ROBOTS, unregister
from app.services.robot_instruments import observation_summary, sensor_compatibility
from tests.test_robot_kinds import _arm, _robot

SENSED_EXAMPLE = Path(__file__).resolve().parents[2] / "frontend" / "public" / "examples" / "nimbotics-sensed-arm.xml"

# An arm with torque <motor> actuators and <actuatorfrc>/<actuatorpos> sensors on them.
# Nimbotics replaces non-servo motors with position servos, so those sensors must be retargeted instead of crashing.
MOTOR_SENSOR_ARM = _robot(
    "motor_sensor_arm",
    _arm("", "0 0 0"),
    """
  <actuator>
    <motor name="m_yaw" joint="base_yaw" gear="40"/>
    <motor name="m_shoulder" joint="shoulder_pitch" gear="40"/>
    <motor name="m_elbow" joint="elbow_pitch" gear="40"/>
    <motor name="m_w1" joint="wrist_roll" gear="20"/>
    <motor name="m_w2" joint="wrist_pitch" gear="20"/>
    <motor name="m_flange" joint="flange_roll" gear="10"/>
  </actuator>
  <sensor>
    <actuatorfrc name="frc_yaw" actuator="m_yaw"/>
    <actuatorpos name="pos_shoulder" actuator="m_shoulder"/>
  </sensor>
""",
)


def _inst(kind: str, name: str, *, simulated: bool = True, source: str = "model") -> Instrument:
    return Instrument(
        kind=kind,  # type: ignore[arg-type]
        name=name,
        mounted_on="flange",
        channels=[name] if simulated else [],
        channel_count=1 if simulated else 0,
        measures=[kind],
        targets=[],
        readings=0 if kind == "camera" or not simulated else 3,
        source=source,  # type: ignore[arg-type]
        simulated=simulated,
    )


def test_observation_summary_separates_simulated_and_declared_instruments():
    obs = observation_summary([
        _inst("camera", "wrist_cam"),
        _inst("imu", "wrist_imu"),
        _inst("force_torque", "wrist_ft"),
        _inst("range", "urdf_lidar", simulated=False, source="urdf_gazebo"),
    ])
    assert obs["simulated_kinds"] == ["camera", "force_torque", "imu"]
    assert obs["declared_only_kinds"] == ["range"]
    assert obs["cameras"] == ["wrist_cam"]
    assert obs["has_perception"] is True
    assert obs["has_contact_sensing"] is True

    declared_only = observation_summary([_inst("camera", "urdf_cam", simulated=False, source="urdf_gazebo")])
    assert declared_only["simulated_kinds"] == []
    assert declared_only["declared_only_kinds"] == ["camera"]
    assert declared_only["has_perception"] is False


def test_sensor_compatibility_compares_source_and_target_honestly():
    cam = [_inst("camera", "wrist_cam"), _inst("imu", "wrist_imu")]
    bare: list[Instrument] = []
    warn = sensor_compatibility(cam, bare)
    assert warn["check"] == "sensors" and warn["status"] == "warn"
    assert "camera" in warn["detail"] and "imu" in warn["detail"]

    info = sensor_compatibility(bare, bare)
    assert info["check"] == "sensors" and info["status"] == "info"
    assert "no onboard camera or range sensor" in info["detail"]

    ok = sensor_compatibility(cam, cam)
    assert ok["check"] == "sensors" and ok["status"] == "pass"


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr("app.main.DATABASE", tmp_path_factory.mktemp("sensor_wiring") / "sensor_wiring.db")
        with TestClient(create_app()) as c:
            yield c
    for rid in [r for r, d in ROBOTS.items() if d.source == "upload" and r.startswith(("up_motor_sensor", "up_sensed_example"))]:
        unregister(rid)


def _wait(client: TestClient, run_id: str, timeout: float = 120.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        run = client.get(f"/api/runs/{run_id}").json()
        if run["status"] in ("succeeded", "failed"):
            return run
        time.sleep(0.2)
    raise TimeoutError(run_id)


def test_uploading_arm_with_actuator_sensors_retargets_them_when_servos_are_replaced(client):
    res = client.post(
        "/api/robots/upload",
        params={"name": "Motor sensor arm", "filename": "motor_sensor.xml"},
        content=MOTOR_SENSOR_ARM,
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert any("Retargeted 2 actuator sensor" in note for note in body["notes"])
    assert any("Simulated onboard instruments kept" in note for note in body["notes"])
    robot_id = body["robot"]["robot_id"]
    kinds = {i["kind"] for i in body["robot"]["instruments"] if i["simulated"]}
    assert "joint_state" in kinds

    started = client.post(f"/api/robots/{robot_id}/motion-check", json={"seed": 7})
    assert started.status_code == 202, started.text
    run = _wait(client, started.json()["run_id"])
    assert run["status"] == "succeeded", run["error"]
    manifest = client.get(run["artifacts"]["recording"]).json()
    sensor_streams = [s for s in manifest["streams"] if s["kind"] == "sensor"]
    assert any("frc_yaw" in s["labels"] and "pos_shoulder" in s["labels"] for s in sensor_streams)


def test_sensed_example_arm_uploads_discovers_records_and_warns_on_transfer_to_bare_arm(client):
    res = client.post(
        "/api/robots/upload",
        params={"name": "Sensed example", "filename": SENSED_EXAMPLE.name},
        content=SENSED_EXAMPLE.read_bytes(),
    )
    assert res.status_code == 201, res.text
    body = res.json()
    robot = body["robot"]
    robot_id = robot["robot_id"]
    sim_kinds = {i["kind"] for i in robot["instruments"] if i["simulated"]}
    assert sim_kinds == {"camera", "imu", "force_torque", "range", "joint_state"}

    # Listed on GET /api/robots too, so the Lab knows every arm's sensors immediately.
    listed = {r["robot_id"]: r for r in client.get("/api/robots").json()}
    assert {i["kind"] for i in listed[robot_id]["instruments"] if i["simulated"]} == sim_kinds
    assert listed["panda_01"]["instruments"] == []

    # Discover a skill with the sensed arm (auto-publish) and verify recordings + capsule requirements.
    disc_start = client.post(
        "/api/runs/discover",
        json={"robot_id": robot_id, "scene_seed": 42, "task_family": "wall_reach_v1", "publish": True},
    )
    assert disc_start.status_code == 202, disc_start.text
    disc = _wait(client, disc_start.json()["run_id"])
    assert disc["status"] == "succeeded", disc["error"]
    assert disc["results"]["published"] is True

    manifest = client.get(disc["artifacts"]["recording"]).json()
    assert {c["name"] for c in manifest["cameras"]} == {"observer", "wrist_cam"}
    recorded_kinds = {s["instrument_kind"] for s in manifest["streams"] if s["kind"] == "sensor"}
    assert recorded_kinds == {"imu", "force_torque", "range", "joint_state"}
    arrays = np.load(io.BytesIO(client.get(manifest["data_url"]).content))
    for s in manifest["streams"]:
        assert arrays[s["key"]].shape == (manifest["samples"], len(s["labels"]))

    capsule = disc["results"]["capsule_draft"]
    assert set(capsule["requirements"]["source_sensors"]) == sim_kinds
    assert capsule["requirements"]["perception_for_policy"] == "onboard_camera_or_range"

    # Transfer to bare UR5e: physics still runs, and compatibility honestly warns about missing sensors.
    xfer_start = client.post(
        "/api/transfers",
        json={"source_skill_id": capsule["skill_id"], "target_robot_id": "ur5e_01"},
    )
    assert xfer_start.status_code == 202, xfer_start.text
    xfer = _wait(client, xfer_start.json()["run_id"])
    assert xfer["status"] == "succeeded", xfer["error"]
    sensor_check = next(c for c in xfer["results"]["compatibility"] if c["check"] == "sensors")
    assert sensor_check["status"] == "warn"
    assert "camera" in sensor_check["detail"] and "ur5e" not in sensor_check["detail"].lower()
