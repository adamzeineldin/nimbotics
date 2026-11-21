"""Folder layouts that real manufacturer models use (MuJoCo Menagerie) and uploads used to refuse.

A folder that ships a URDF beside its MuJoCo scene (Google Barkour), and a scene that attaches a part whose meshes
sit in the part's own mesh folder (IIT SoftFoot).
"""

from __future__ import annotations

import io
import struct
import zipfile

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.services import uploads
from app.services.robot_catalog import ROBOTS, unregister

CORNERS = ((0, 0, 0), (0.05, 0, 0), (0, 0.05, 0), (0, 0, 0.05))
FACES = ((0, 2, 1), (0, 1, 3), (0, 3, 2), (1, 2, 3))
PART = b"""<mujoco model="part"><compiler meshdir="meshes"/>
  <asset><mesh name="wedge" file="wedge.stl"/></asset>
  <worldbody><body name="part"><joint name="hinge" axis="0 0 1"/><geom type="mesh" mesh="wedge"/></body></worldbody>
</mujoco>"""
SCENE = b"""<mujoco model="scene"><asset><model name="part_model" file="part.xml"/></asset>
  <worldbody><body name="stand" pos="0 0 0.2"><geom size="0.02"/>
    <attach model="part_model" body="part" prefix="p_"/></body></worldbody></mujoco>"""
MJCF = b'<mujoco><worldbody><body name="b"><joint name="j"/><geom size="0.1"/></body></worldbody></mujoco>'
URDF = b'<robot name="r"><link name="base"/></robot>'


def _stl() -> bytes:
    """A binary STL of one small tetrahedron."""
    triangles = b"".join(struct.pack("<12fH", 0, 0, 0, *(v for i in face for v in CORNERS[i]), 0) for face in FACES)
    return bytes(80) + struct.pack("<I", len(FACES)) + triangles


def _zip(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    return buf.getvalue()


def _unpacked(tmp_path, files: dict[str, bytes]):
    dest = tmp_path / "upload"
    uploads.unpack("robot.zip", _zip(files), dest)
    return dest


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr("app.main.DATABASE", tmp_path_factory.mktemp("layouts") / "layouts.db")
        with TestClient(create_app()) as c:
            yield c
    for rid in [r for r, d in ROBOTS.items() if d.source == "upload" and r.startswith("up_attached")]:
        unregister(rid)


def test_a_mujoco_scene_is_used_when_the_folder_also_ships_a_urdf(tmp_path):
    dest = _unpacked(tmp_path, {"scene.xml": b'<mujoco><include file="robot.xml"/></mujoco>', "robot.xml": MJCF,
                                "robot_mjx.xml": MJCF, "robot.urdf": URDF})
    assert uploads.find_model(dest).name == "scene.xml"


def test_a_urdf_is_used_when_the_other_xml_files_are_not_mujoco_models(tmp_path):
    dest = _unpacked(tmp_path, {"package.xml": b"<package><name>arm</name></package>",
                                "launch/display.xml": b"<launch/>", "urdf/arm.urdf": URDF})
    assert uploads.find_model(dest).name == "arm.urdf"


def test_several_top_level_models_are_named_in_the_refusal(tmp_path):
    dest = _unpacked(tmp_path, {"scene_left.xml": MJCF, "scene_right.xml": MJCF})
    with pytest.raises(uploads.UploadError, match=r"scene_left\.xml, scene_right\.xml"):
        uploads.find_model(dest)


def test_an_attached_part_keeps_its_meshes_from_its_own_mesh_folder(client):
    data = _zip({"scene.xml": SCENE, "part.xml": PART, "meshes/wedge.stl": _stl()})
    r = client.post("/api/robots/upload", params={"name": "Attached part", "filename": "part.zip", "mode": "model_only"},
                    content=data)
    assert r.status_code == 201, r.text
    assert r.json()["model"]["joints"] == 1


def test_a_part_takes_its_mesh_from_its_own_mesh_folder_when_another_folder_has_one_of_the_same_name(client):
    """A model that keeps a visual and a collision mesh under one name in two folders."""
    data = _zip({"scene.xml": SCENE, "part.xml": PART, "meshes/wedge.stl": _stl(), "collision/wedge.stl": _stl()})
    r = client.post("/api/robots/upload", params={"name": "Attached twin", "filename": "part.zip", "mode": "model_only"},
                    content=data)
    assert r.status_code == 201, r.text


def test_a_mesh_whose_name_has_brackets_is_found(client):
    part = PART.replace(b"wedge.stl", b"wedge[1].stl")
    data = _zip({"scene.xml": SCENE, "part.xml": part, "meshes/wedge[1].stl": _stl()})
    r = client.post("/api/robots/upload", params={"name": "Attached brackets", "filename": "part.zip", "mode": "model_only"},
                    content=data)
    assert r.status_code == 201, r.text
