"""A model that already cancels gravity itself (MuJoCo's gravcomp on its links) is not compensated a second time.

Found on real manufacturer arms (Flexiv Rizon 4, AgileX Piper, I2RT YAM in MuJoCo Menagerie): the servo command
added gravity feed-forward on top of the model's own, which pushed the arm upward by its full weight and made the
upload fail its hold-still check.
"""

from __future__ import annotations

import mujoco
import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.services import fleet
from app.services.robot_adapter import RobotAdapter
from app.services.robot_catalog import ROBOTS, unregister
from app.services.scene import build_model
from tests.test_uploads import EXAMPLE

# Shoulder and elbow bent, so every link pulls on its joints.
BENT_HOME = b'<keyframe><key name="home" qpos="0 1.0 0.6 0 0.4 0"/></keyframe></mujoco>'
EXACT_HOLD_M = 0.0005


def _example(gravcomp: bool) -> bytes:
    xml = EXAMPLE.read_bytes().replace(b"</mujoco>", BENT_HOME)
    return xml.replace(b"<body ", b'<body gravcomp="1" ') if gravcomp else xml


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr("app.main.DATABASE", tmp_path_factory.mktemp("gravcomp") / "gravcomp.db")
        with TestClient(create_app()) as c:
            yield c
    for rid in [r for r, d in ROBOTS.items() if d.source == "upload" and r.startswith("up_bent")]:
        unregister(rid)


def _adapter(client, name: str, gravcomp: bool) -> RobotAdapter:
    r = client.post("/api/robots/upload", params={"name": name, "filename": "arm.xml"}, content=_example(gravcomp))
    assert r.status_code == 201, r.text
    decl = ROBOTS[r.json()["robot"]["robot_id"]]
    return RobotAdapter(decl, build_model(decl))


@pytest.mark.parametrize("gravcomp", [False, True])
def test_a_bent_arm_holds_its_home_pose_with_or_without_its_own_gravity_compensation(client, gravcomp):
    adapter = _adapter(client, f"Bent {'self' if gravcomp else 'plain'}", gravcomp)
    assert bool(np.any(adapter.model.body_gravcomp > 0)) == gravcomp
    assert fleet.hold_drift(adapter) < EXACT_HOLD_M


def test_the_servo_adds_only_the_gravity_the_model_does_not_cancel_itself(client):
    adapter = _adapter(client, "Bent check", gravcomp=True)
    data = adapter.new_data()
    mujoco.mj_forward(adapter.model, data)
    home = adapter.home_q()
    assert np.max(np.abs(data.qfrc_bias[adapter.dof_idx])) > 1.0  # gravity does pull on the bent arm
    assert adapter.servo_command(data, home) == pytest.approx(home, abs=1e-9)
