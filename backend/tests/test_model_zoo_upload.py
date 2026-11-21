"""Real manufacturer robots through the upload endpoint, each folder zipped whole as a user would send it.

Needs the models from backend/scripts/fetch_test_models.sh (tests/test_model_zoo.py); skips without them. Every
folder of the pinned MuJoCo Menagerie commit was sent this way once (2026-11-18): 34 of 69 were stored as they are,
19 asked which limb is the arm, 8 hold several top-level scenes, 5 are over the size limits and 3 are refused for
other stated reasons. The robots here are the ones that used to be refused wrongly, plus one of each kind.
"""

from __future__ import annotations

import io
import zipfile

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.services import fleet
from app.services.robot_adapter import RobotAdapter
from app.services.robot_catalog import ROBOTS, unregister
from app.services.scene import build_model
from tests.test_model_zoo import ZOO

pytestmark = pytest.mark.skipif(
    not ZOO.is_dir(), reason="real robot models not fetched: run backend/scripts/fetch_test_models.sh")
PREFIX = "zoo "
HOLDS_STILL_M = 0.0005


def _zipped(folder: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for path in sorted((ZOO / folder).rglob("*")):
            if path.is_file():
                z.write(path, path.relative_to(ZOO / folder).as_posix())
    return buf.getvalue()


def _zip_files(folder: str, keep: tuple[str, ...]) -> bytes:
    """The folder's meshes with only the named model files (for a folder that holds several top-level scenes)."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for path in sorted((ZOO / folder).rglob("*")):
            if path.is_file() and (path.suffix.lower() != ".xml" or path.name in keep):
                z.write(path, path.relative_to(ZOO / folder).as_posix())
    return buf.getvalue()


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr("app.main.DATABASE", tmp_path_factory.mktemp("zoo") / "zoo.db")
        with TestClient(create_app()) as c:
            yield c
    for rid in [r for r, d in ROBOTS.items() if d.source == "upload" and r.startswith("up_zoo_")]:
        unregister(rid)


def _upload(client, folder: str):
    return client.post("/api/robots/upload", content=_zipped(folder),
                       params={"name": f"{PREFIX}{folder}"[:40], "filename": f"{folder}.zip", "mode": "auto"})


@pytest.mark.parametrize("folder", ["agilex_piper", "flexiv_rizon4", "i2rt_yam"])
def test_an_arm_that_cancels_gravity_itself_is_accepted_and_holds_still(client, folder):
    """These three have gravcomp on their links; they were refused for moving 10 to 18 mm while holding still."""
    r = _upload(client, folder)
    assert r.status_code == 201, r.text
    body = r.json()
    assert not any("could not hold" in note for note in body["notes"])  # it keeps the maker's own servos
    decl = ROBOTS[body["robot"]["robot_id"]]
    assert fleet.hold_drift(RobotAdapter(decl, build_model(decl))) < HOLDS_STILL_M


@pytest.mark.parametrize(("folder", "kind"), [
    ("skydio_x2", "aerial"), ("robot_soccer_kit", "mobile_base"), ("iit_softfoot", "multi_limb")])
def test_a_robot_with_no_arm_is_stored_with_its_profile(client, folder, kind):
    r = _upload(client, folder)
    assert r.status_code == 201, r.text
    assert r.json()["model"]["profile"]["kind"] == kind


def test_a_mobile_manipulator_runs_and_keeps_its_whole_profile(client):
    """Its base drives on three joints of its own (x, y, turn). Nimbotics runs them with the arm's seven as one
    chain of ten, while the profile keeps them apart: a driving base that carries a seven-joint arm."""
    r = _upload(client, "stanford_tidybot")
    assert r.status_code == 201, r.text
    robot = r.json()["robot"]
    profile = client.get(f"/api/robots/{robot['robot_id']}").json()["profile"]
    assert (robot["dof"], profile["kind"], profile["base"]["mobility"]) == (10, "mobile_manipulator", "planar")
    assert [len(limb["joints"]) for limb in profile["limbs"]] == [7]


@pytest.mark.parametrize(("folder", "legs"), [("google_barkour_vb", 4), ("unitree_go2", 4), ("agility_cassie", 2)])
def test_a_real_robot_whose_limbs_are_all_legs_is_stored_without_asking(client, folder, legs):
    """Barkour's folder also ships a URDF: it is read from its MuJoCo scene, where the legs have shapes."""
    r = _upload(client, folder)
    assert r.status_code == 201, r.text
    profile = r.json()["model"]["profile"]
    assert profile["kind"] == "legged" and sum(1 for limb in profile["limbs"] if not limb["carried_by"]) == legs


def test_a_real_quadruped_with_an_arm_is_still_asked(client):
    spot = _zip_files("boston_dynamics_spot", keep=("scene_arm.xml", "spot_arm.xml"))
    r = client.post("/api/robots/upload", content=spot,
                    params={"name": f"{PREFIX}spot arm", "filename": "spot.zip", "mode": "auto"})
    assert r.status_code == 409, r.text
    assert len(r.json()["detail"]["options"]) == 5


def test_a_folder_with_a_left_and_a_right_scene_is_refused_by_name(client):
    r = _upload(client, "wonik_allegro")
    assert r.status_code == 422 and "scene_left.xml, scene_right.xml" in r.json()["detail"]
