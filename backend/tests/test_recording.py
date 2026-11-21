"""Run recordings: what the robot sensed and was told to do at every video frame of a run, stored as a training
episode. Every number is read from the simulated state, and recording never changes what the simulation does."""

from __future__ import annotations

import io
import time
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.services import recording
from app.services.robot_adapter import RobotAdapter
from app.services.robot_catalog import ROBOTS, get_robot_decl, unregister
from app.services.scene import build_model
from app.services.simulation import execute_path
from tests.test_robot_kinds import _arm, _robot

CAMERA = (160, 120)
# The shipped example arm with what a real one carries on its wrist: an IMU, a range sensor and a camera.
SENSED_ARM = _robot("sensed", _arm("", "0 0 0").replace(
    '<geom type="cylinder" size="0.03 0.008" pos="0 0 0.008"/>',
    '<geom type="cylinder" size="0.03 0.008" pos="0 0 0.008"/><site name="wrist_imu" pos="0 0 0.02"/>'
    f'<camera name="wrist_cam" pos="0 0 0.03" resolution="{CAMERA[0]} {CAMERA[1]}" fovy="60"/>'), """
  <sensor>
    <accelerometer name="wrist_acc" site="wrist_imu"/><gyro name="wrist_gyro" site="wrist_imu"/>
    <rangefinder name="wrist_range" site="wrist_imu"/>
    <jointpos name="yaw_encoder" joint="base_yaw"/>
  </sensor>""")


def _panda() -> RobotAdapter:
    decl = get_robot_decl("panda_01")
    return RobotAdapter(decl, build_model(decl))


def _short_path(adapter: RobotAdapter) -> list[np.ndarray]:
    home = adapter.home_q()
    moved = home.copy()
    moved[0] = float(np.clip(home[0] + 0.2, adapter.lower[0], adapter.upper[0]))
    return [home, moved]


def test_recording_does_not_change_the_simulation(tmp_path):
    adapter = _panda()
    plain = execute_path(adapter, adapter.new_data(), _short_path(adapter))
    with recording.EpisodeRecorder(adapter, tmp_path) as rec:
        recorded = execute_path(adapter, adapter.new_data(), _short_path(adapter), sample_hook=rec.sample)
        assert rec.samples > 1
    assert recorded == plain


def test_every_sample_is_a_new_instant_even_when_every_step_is_sampled(tmp_path):
    adapter = _panda()
    with recording.EpisodeRecorder(adapter, tmp_path) as rec:
        result = execute_path(adapter, adapter.new_data(), _short_path(adapter), sample_hook=rec.sample, frame_every=1)
    assert rec.samples == result.step_count  # the final state is not sampled a second time


class _BrokenCamera:
    """Stands in for a robot camera whose renderer fails part-way through a run."""

    name, mounted_on, width, height, resized, frames = "broken", "world", 16, 16, False, 0

    def capture(self, data) -> None:
        raise RuntimeError("the renderer went away")

    def finish(self) -> None: ...

    def discard(self) -> None: ...

    def close(self) -> None: ...


def test_a_recording_that_breaks_never_changes_or_fails_the_run(tmp_path):
    adapter = _panda()
    plain = execute_path(adapter, adapter.new_data(), _short_path(adapter))
    with recording.EpisodeRecorder(adapter, tmp_path) as rec:
        rec._taps = [_BrokenCamera()]
        recorded = execute_path(adapter, adapter.new_data(), _short_path(adapter), sample_hook=rec.sample)
    assert recorded == plain
    results, artifacts = recording.record_outcome(rec, "run_broken", success=True)
    assert artifacts == {} and "the renderer went away" in results["recording_error"] and "recording" not in results
    assert not list(tmp_path.iterdir())


def test_a_recording_that_cannot_be_written_leaves_no_files_behind(tmp_path, monkeypatch):
    adapter = _panda()
    with recording.EpisodeRecorder(adapter, tmp_path) as rec:
        execute_path(adapter, adapter.new_data(), _short_path(adapter), sample_hook=rec.sample)

    def full_disk(path, **arrays):
        Path(path).write_bytes(b"partial")
        raise OSError("No space left on device")

    monkeypatch.setattr(recording.np, "savez_compressed", full_disk)
    results, artifacts = recording.record_outcome(rec, "run_full", success=True)
    assert artifacts == {} and "No space left" in results["recording_error"]
    assert not list(tmp_path.iterdir())


def test_an_episode_holds_state_commands_and_time_for_every_sample(tmp_path):
    adapter = _panda()
    data = adapter.new_data()
    with recording.EpisodeRecorder(adapter, tmp_path) as rec:
        result = execute_path(adapter, data, _short_path(adapter), sample_hook=rec.sample)
        manifest = rec.save("run_test", success=False)
    assert manifest.success is False and manifest.robot_id == "panda_01" and manifest.samples == rec.samples
    arrays = np.load(tmp_path / recording.DATA_FILE)
    streams = {s.kind: s for s in manifest.streams if s.kind != "sensor"}
    assert set(streams) == {"time", "joint_position", "joint_velocity", "joint_target", "command", "end_effector_position"}
    joints = [j.name for j in adapter.joints]
    assert streams["joint_position"].labels == joints and streams["joint_position"].units == ["rad"] * len(joints)
    assert streams["command"].labels == [a.name for a in adapter.actuators]
    for stream in manifest.streams:
        assert arrays[stream.key].shape == (manifest.samples, len(stream.labels)), stream.key
    stamps = arrays[streams["time"].key][:, 0]
    assert np.all(np.diff(stamps) > 0) and stamps[-1] == pytest.approx(result.simulated_seconds)
    # The last sample is the final simulated state, and the target stream is what the path asked for, not what happened.
    assert arrays[streams["joint_position"].key][-1] == pytest.approx(result.final_q, abs=1e-12)
    # final_ee_pos is the kinematics of the step before the last (MuJoCo updates positions at the start of a step);
    # the recording recomputes them for the final joints, so the two agree to within one settled step.
    assert arrays[streams["end_effector_position"].key][-1] == pytest.approx(result.final_ee_pos, abs=1e-4)
    assert arrays[streams["joint_target"].key][-1] == pytest.approx(_short_path(adapter)[1])
    assert manifest.duration_s == pytest.approx(stamps[-1] - stamps[0])
    assert (tmp_path / recording.MANIFEST_FILE).is_file()


def test_nothing_is_saved_from_a_recorder_that_saw_no_samples(tmp_path):
    with recording.EpisodeRecorder(_panda(), tmp_path) as rec, pytest.raises(recording.RecordingFailed, match="No samples"):
        rec.save("run_empty", success=True)
    assert not list(tmp_path.iterdir())


# ---------------------------------------------------------------- through the API
@pytest.fixture(scope="module")
def client(tmp_path_factory):
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr("app.main.DATABASE", tmp_path_factory.mktemp("recording") / "recording.db")
        with TestClient(create_app()) as c:
            yield c
    for rid in [r for r, d in ROBOTS.items() if d.source == "upload" and r.startswith("up_recorded")]:
        unregister(rid)


def _wait(client, run_id: str, timeout: float = 60.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        run = client.get(f"/api/runs/{run_id}").json()
        if run["status"] in ("succeeded", "failed"):
            return run
        time.sleep(0.2)
    raise TimeoutError(run_id)


@pytest.fixture(scope="module")
def sensed_run(client) -> dict:
    uploaded = client.post("/api/robots/upload", params={"name": "Recorded arm", "filename": "robot.xml"}, content=SENSED_ARM)
    assert uploaded.status_code == 201, uploaded.text
    robot_id = uploaded.json()["robot"]["robot_id"]
    started = client.post(f"/api/robots/{robot_id}/motion-check", json={"seed": 7})
    assert started.status_code == 202, started.text
    return _wait(client, started.json()["run_id"])


def test_a_motion_check_stores_a_recording_with_the_robots_own_sensors(client, sensed_run):
    assert sensed_run["status"] == "succeeded", sensed_run["error"]
    summary = sensed_run["results"]["recording"]
    manifest = client.get(sensed_run["artifacts"]["recording"]).json()
    assert manifest["success"] is True and manifest["run_id"] == sensed_run["run_id"]
    assert summary["samples"] == manifest["samples"] > 10 and summary["rate_hz"] == manifest["rate_hz"] == pytest.approx(30, abs=1)
    sensors = {(s["instrument_kind"], s["name"]): s for s in manifest["streams"] if s["kind"] == "sensor"}
    assert set(sensors) == {("imu", "wrist_imu"), ("range", "flange"), ("joint_state", "joint sensors")}
    assert sensors[("imu", "wrist_imu")]["labels"] == [
        "wrist_acc[0]", "wrist_acc[1]", "wrist_acc[2]", "wrist_gyro[0]", "wrist_gyro[1]", "wrist_gyro[2]"]
    assert sensors[("imu", "wrist_imu")]["units"] == ["m/s^2"] * 3 + ["rad/s"] * 3
    arrays = np.load(io.BytesIO(client.get(manifest["data_url"]).content))
    by_kind = {s["kind"]: s for s in manifest["streams"] if s["kind"] != "sensor"}
    # The encoder is a MuJoCo sensor on the first joint: it must agree with the state recorded beside it.
    encoder = arrays[sensors[("joint_state", "joint sensors")]["key"]][:, 0]
    assert encoder == pytest.approx(arrays[by_kind["joint_position"]["key"]][:, 0], abs=1e-9)
    # At rest the accelerometer reads gravity.
    assert np.linalg.norm(arrays[sensors[("imu", "wrist_imu")]["key"]][-1, :3]) == pytest.approx(9.81, abs=0.2)


def test_each_camera_gets_one_frame_per_sample(client, sensed_run):
    manifest = client.get(sensed_run["artifacts"]["recording"]).json()
    cameras = {c["name"]: c for c in manifest["cameras"]}
    assert set(cameras) == {"observer", "wrist_cam"}
    wrist = cameras["wrist_cam"]
    assert (wrist["role"], wrist["mounted_on"], wrist["width"], wrist["height"]) == ("robot_camera", "flange", *CAMERA)
    assert cameras["observer"]["role"] == "observer" and cameras["observer"]["url"] == sensed_run["artifacts"]["video"]
    assert wrist["frames"] == cameras["observer"]["frames"] == manifest["samples"]
    assert any("by index" in note for note in manifest["notes"])
    assert client.get(wrist["url"]).status_code == 200


def test_a_run_that_never_moves_has_no_recording(client):
    started = client.post("/api/robots/panda_01/motion-check", json={"target": [1.15, 0, 0.3]})
    run = _wait(client, started.json()["run_id"])
    assert run["status"] == "failed" and "recording" not in run["artifacts"] and "recording" not in run["results"]


def test_a_discovered_skills_execution_is_recorded(client):
    started = client.post("/api/runs/discover", json={"robot_id": "panda_01", "scene_seed": 42})
    assert started.status_code == 202, started.text
    run = _wait(client, started.json()["run_id"], timeout=120.0)
    assert run["status"] == "succeeded", run["error"]
    manifest = client.get(run["artifacts"]["recording"]).json()
    assert manifest["success"] is True and manifest["samples"] == run["results"]["recording"]["samples"]
    assert [c["name"] for c in manifest["cameras"]] == ["observer"]
    arrays = np.load(io.BytesIO(client.get(manifest["data_url"]).content))
    keys = {s["kind"]: s["key"] for s in manifest["streams"]}
    assert arrays[keys["joint_position"]].shape[1] == run["results"]["joint_path_dof"]
    assert arrays[keys["time"]][-1, 0] == pytest.approx(run["simulated_seconds"])
