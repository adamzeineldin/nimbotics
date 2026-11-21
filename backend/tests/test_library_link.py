"""The engine and the Library talking (DECISIONS.md D107): personal tokens, importing shared work, pulling and sharing.

Real simulation runs on an engine app, real import checks on a library app, each with its own database and files.
"""

from __future__ import annotations

import io
import json
import stat
import time
import uuid
import zipfile
from pathlib import Path

import boto3
import httpx
import pytest
from fastapi.testclient import TestClient
from moto import mock_aws

from app.api import auth as auth_api
from app.api import deps, imports as imports_api, link as link_api, password_auth, tokens as tokens_api
from app.config import ARTIFACT_DIR
from app.main import create_app
from app.models.skill import ExperienceCapsule
from app.models.verification import Verification
from app.services import library_link, storage
from app.models.run import RunRecord
from app.services.library_link import for_library, make_bundle, pull_links_absolute
from app.services.registry import Registry, utcnow
from tests import factories

SECRET = "test-secret"
PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 32
MP4 = b"\0\0\0\x18ftypmp42" + b"\0" * 32
VERDICT = {"status": "verified", "reason": "trust me", "checked_at": "2026-11-05T00:00:00Z", "simulator": "MuJoCo 3.17.0"}


def _wait(client: TestClient, run_id: str, timeout: float = 90.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        run = client.get(f"/api/runs/{run_id}").json()
        if run["status"] in ("succeeded", "failed"):
            return run
        time.sleep(0.1)
    raise TimeoutError(run_id)


class Person:
    """A signed-in Library account."""

    def __init__(self, client: TestClient, name: str) -> None:
        self.client = client
        made = client.post("/api/auth/register", json={
            "name": name, "email": f"{name}.{uuid.uuid4().hex[:8]}@example.com", "password": "correct horse battery"})
        assert made.status_code == 201, made.text
        self.user_id = made.json()["user_id"]
        self.cookie = client.cookies.get(deps.SESSION_COOKIE)
        self._token: str | None = None
        client.cookies.clear()

    def call(self, method: str, url: str, **kw) -> httpx.Response:
        self.client.cookies.clear()
        self.client.cookies.set(deps.SESSION_COOKIE, self.cookie)
        try:
            return self.client.request(method, url, **kw)
        finally:
            self.client.cookies.clear()

    def token(self) -> str:
        if self._token is None:
            made = self.call("POST", "/api/tokens", json={"name": "test computer"})
            assert made.status_code == 201, made.text
            self._token = made.json()["token"]
        return self._token


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    """A `library` site with passports in its registry (as the real one has), and an `engine` that calls it."""
    root = tmp_path_factory.mktemp("link")
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(deps, "SESSION_SECRET", SECRET)
        mp.setattr(auth_api, "SESSION_SECRET", SECRET)
        password_auth.SIGNUPS.clear()
        mp.setattr("app.main.DATABASE", root / "site.db")
        with TestClient(create_app(mode="full")):
            pass
        mp.setattr(imports_api, "ARTIFACT_DIR", root / "site-artifacts")
        imports_api.IMPORTS.clear()
        site_app = create_app(mode="library")
        with TestClient(site_app) as site:
            mp.setattr("app.main.DATABASE", root / "engine.db")
            mp.setattr(deps, "SESSION_SECRET", None)
            mp.setattr(link_api, "LINK_TOKEN_PATH", root / "engine" / "library_token.json")
            with TestClient(create_app(mode="engine", library_client=site), base_url="http://localhost") as engine:
                mp.setattr(deps, "SESSION_SECRET", SECRET)
                yield {"site": site, "engine": engine, "root": root}


@pytest.fixture(scope="module")
def alice(world) -> Person:
    return Person(world["site"], "alice")


@pytest.fixture(scope="module")
def bob(world) -> Person:
    return Person(world["site"], "bob")


@pytest.fixture(scope="module")
def learned(world) -> dict:
    """A real verified run and skill on the engine's own registry (sign-in off there, so it has no owner)."""
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(deps, "SESSION_SECRET", None)
        started = world["engine"].post("/api/runs/discover", json={
            "robot_id": "panda_01", "scene_seed": 7, "task_family": "wall_reach_v1", "publish": True})
        assert started.status_code == 202, started.text
        run = _wait(world["engine"], started.json()["run_id"])
    assert run["status"] == "succeeded", run.get("error")
    assert "recording" in run["artifacts"]
    # As an engine sends it: the Library takes pictures and video only, so a recording's own files stay behind.
    return for_library(RunRecord.model_validate(run)).model_dump(mode="json", exclude={"mine"})


def _engine_registry(world) -> Registry:
    return world["engine"].app.state.registry


def _site_registry(world) -> Registry:
    return world["site"].app.state.registry


def _real_bundle(world, learned) -> tuple[dict, dict]:
    run = _engine_registry(world).get_run(learned["run_id"])
    capsule = _engine_registry(world).get_skill_by_run(learned["run_id"])
    return run.model_dump(mode="json"), capsule.model_dump(mode="json")


def _zip(run: dict, capsule: dict, files: dict[str, bytes] | None = None) -> bytes:
    """A bundle as an engine sends it; each file sits under files/ with its path inside the run folder.

    Like library_link.for_library, it leaves out links to files the Library does not take (a recording's numbers).
    """
    run = {**run, "artifacts": {k: v for k, v in run["artifacts"].items() if v.endswith((".png", ".mp4"))}}
    links = {Path(v).name: PNG if v.endswith(".png") else MP4 for v in run["artifacts"].values()}
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("manifest.json", json.dumps({"run": run, "capsule": capsule}))
        for name, data in (links if files is None else files).items():
            z.writestr(f"files/{name}", data)
    return out.getvalue()


def _sent_files(run: dict) -> list[str]:
    """Names of the run's files an engine sends: pictures and video, not a recording's numbers."""
    return [Path(v).name for v in run["artifacts"].values() if v.endswith((".png", ".mp4"))]


def _fresh(run: dict, capsule: dict) -> tuple[dict, dict]:
    """New ids, so each import test is independent of what earlier ones stored."""
    rid = f"run_20261105_000000_{uuid.uuid4().hex[:6]}"
    sid = f"skill_reach_{capsule['strategy']['route_class']}_{uuid.uuid4().hex[:6]}"
    text = json.dumps(run).replace(run["run_id"], rid).replace(capsule["skill_id"], sid)
    new_run = json.loads(text)
    new_capsule = {**json.loads(json.dumps(capsule).replace(run["run_id"], rid)), "skill_id": sid}
    return new_run, new_capsule


def _send(site: TestClient, token: str | None, body: bytes) -> httpx.Response:
    headers = {"content-type": "application/zip", **({"authorization": f"Bearer {token}"} if token else {})}
    return site.post("/api/imports", content=body, headers=headers)


# ---------------------------------------------------------------- tokens
def test_a_token_needs_a_signed_in_person(world):
    assert world["site"].post("/api/tokens", json={"name": "x"}).status_code == 401
    assert world["site"].get("/api/tokens").status_code == 401


def test_a_token_is_shown_once_and_only_its_hash_is_stored(world, alice):
    made = alice.call("POST", "/api/tokens", json={"name": "my laptop"}).json()
    assert made["token"].startswith("nimb_") and len(made["token"]) > 40
    listed = alice.call("GET", "/api/tokens").json()
    row = next(t for t in listed if t["token_id"] == made["token_id"])
    assert row["name"] == "my laptop" and "token" not in row and "token_hash" not in row
    stored = _site_registry(world).api_tokens(alice.user_id)
    assert all(made["token"] not in t.model_dump_json() for t in stored)


def test_a_token_identifies_its_person_until_it_is_revoked(world, alice):
    made = alice.call("POST", "/api/tokens", json={"name": "old"}).json()
    bearer = {"authorization": f"Bearer {made['token']}"}
    me = world["site"].get("/api/tokens/me", headers=bearer)
    assert me.status_code == 200 and me.json()["name"] == "alice"
    assert alice.call("DELETE", f"/api/tokens/{made['token_id']}").status_code == 204
    assert world["site"].get("/api/tokens/me", headers=bearer).status_code == 401


def test_nobody_else_can_revoke_or_see_a_token(world, alice, bob):
    made = alice.call("POST", "/api/tokens", json={"name": "mine"}).json()
    assert bob.call("DELETE", f"/api/tokens/{made['token_id']}").status_code == 404
    assert made["token_id"] not in [t["token_id"] for t in bob.call("GET", "/api/tokens").json()]


def test_a_wrong_token_is_refused(world):
    assert world["site"].get("/api/tokens/me", headers={"authorization": "Bearer nimb_nope"}).status_code == 401


def test_tokens_per_person_are_capped(world):
    carol = Person(world["site"], "carol")
    for i in range(tokens_api.MAX_TOKENS):
        assert carol.call("POST", "/api/tokens", json={"name": f"c{i}"}).status_code == 201
    assert carol.call("POST", "/api/tokens", json={"name": "one more"}).status_code == 409


# ---------------------------------------------------------------- import: what goes in
def test_an_import_starts_private_with_owner_and_label_set_by_the_library(world, alice, bob, learned):
    run, capsule = _fresh(*_real_bundle(world, learned))
    # Everything the sender could lie about: the Library must overwrite all of it.
    forged_run = {**run, "computed_on": "this_server", "visibility": "public", "started_by": "Nimbotics",
                  "published_by": "Nimbotics", "owner_id": bob.user_id}
    forged_capsule = {**capsule, "computed_on": "this_server", "visibility": "public", "published_by": "Nimbotics",
                      "owner_id": bob.user_id, "pulled_from": "x", "shared_at": "2020-01-01T00:00:00Z",
                      "verification": VERDICT}
    forged_run["verification"] = VERDICT
    done = _send(world["site"], alice.token(), _zip(forged_run, forged_capsule))
    assert done.status_code == 201, done.text
    assert done.json()["skill_id"] == capsule["skill_id"]
    saved_skill = _site_registry(world).get_skill(capsule["skill_id"])
    saved_run = _site_registry(world).get_run(run["run_id"])
    for item in (saved_skill, saved_run):
        assert item.computed_on == "publisher_computer" and item.visibility == "private"
        assert item.owner_id == alice.user_id and item.published_by is None
    assert saved_skill.pulled_from is None and saved_skill.shared_at is None
    assert saved_skill.verification is None and saved_run.verification is None
    assert saved_run.started_by == "alice (email)"
    assert bob.call("GET", f"/api/skills/{capsule['skill_id']}").status_code == 404
    assert world["site"].get(f"/api/runs/{run['run_id']}").status_code == 404
    assert alice.call("GET", f"/api/skills/{capsule['skill_id']}").json()["capsule"]["mine"] is True


def test_imported_files_land_in_the_run_folder_of_the_library(world, alice, learned):
    run, capsule = _fresh(*_real_bundle(world, learned))
    assert _send(world["site"], alice.token(), _zip(run, capsule)).status_code == 201
    folder = imports_api.ARTIFACT_DIR / "runs" / run["run_id"]
    assert sorted(p.name for p in folder.iterdir()) == sorted(_sent_files(run))


class _DownStore:
    """A file store that refuses every upload, as R2 does when it cannot be reached."""

    def put(self, key: str, path: Path) -> None:
        raise storage.StoreError(f"Could not store {key}: unreachable")


def test_imported_files_are_in_the_bucket_before_the_import_answers(world, alice, learned, monkeypatch):
    # A host that stops the server once it has answered (Cloud Run) never runs an upload queued for later.
    monkeypatch.setattr(storage, "push_artifact_later", lambda path: None)
    with mock_aws():
        client = boto3.client("s3", region_name="us-east-1")
        client.create_bucket(Bucket="nimbotics-import-test")
        previous = storage.use_store(storage.ObjectStore(client, "nimbotics-import-test"))
        try:
            run, capsule = _fresh(*_real_bundle(world, learned))
            assert _send(world["site"], alice.token(), _zip(run, capsule)).status_code == 201
            prefix = f"artifacts/runs/{run['run_id']}/"
            stored = {o["Key"] for o in client.list_objects_v2(Bucket="nimbotics-import-test", Prefix=prefix)
                      .get("Contents", [])}
        finally:
            storage.use_store(previous)
    assert stored == {prefix + name for name in _sent_files(run)}


def test_an_import_whose_files_cannot_be_stored_saves_nothing(world, alice, learned):
    previous = storage.use_store(_DownStore())
    try:
        run, capsule = _fresh(*_real_bundle(world, learned))
        refused = _send(world["site"], alice.token(), _zip(run, capsule))
    finally:
        storage.use_store(previous)
    assert refused.status_code == 503, refused.text
    assert refused.json()["detail"]["code"] == "store_unavailable"
    assert _site_registry(world).get_run(run["run_id"]) is None
    assert _site_registry(world).get_skill(capsule["skill_id"]) is None
    assert not (imports_api.ARTIFACT_DIR / "runs" / run["run_id"]).exists()
    # Nothing half-saved blocks the same share once the store is back.
    assert _send(world["site"], alice.token(), _zip(run, capsule)).status_code == 201


def test_a_failed_cleanup_still_answers_503(world, alice, learned, monkeypatch):
    def database_down(*_args) -> None:
        raise RuntimeError("database unreachable")

    monkeypatch.setattr(_site_registry(world), "delete_run", database_down)
    previous = storage.use_store(_DownStore())
    try:
        run, capsule = _fresh(*_real_bundle(world, learned))
        refused = _send(world["site"], alice.token(), _zip(run, capsule))
    finally:
        storage.use_store(previous)
    assert refused.status_code == 503, refused.text
    assert refused.json()["detail"]["code"] == "store_unavailable"


def test_an_imported_skill_goes_public_with_the_existing_control(world, alice, learned):
    run, capsule = _fresh(*_real_bundle(world, learned))
    capsule = {**capsule, "task": {**capsule["task"], "scene_id": f"wall_reach_v1_s{uuid.uuid4().int % 90000 + 1000}"}}
    run["results"]["task"]["scene_id"] = capsule["task"]["scene_id"]
    assert _send(world["site"], alice.token(), _zip(run, capsule)).status_code == 201
    done = alice.call("POST", "/api/visibility", json={"kind": "skill", "id": capsule["skill_id"], "visibility": "public",
                                                       "confirm": True})
    assert done.status_code == 200, done.text
    public = world["site"].get(f"/api/skills/{capsule['skill_id']}").json()["capsule"]
    assert public["published_by"] == "alice" and public["computed_on"] == "publisher_computer"


def test_an_engine_skill_can_never_push_out_a_public_skill_the_library_computed(world, alice, learned):
    run, capsule = _fresh(*_real_bundle(world, learned))
    scene = f"wall_reach_v1_s{uuid.uuid4().int % 90000 + 1000}"
    rival = factories.capsule(f"skill_rival_{uuid.uuid4().hex[:6]}", robot=capsule["source_robot_id"])
    rival = rival.model_copy(update={
        "task": rival.task.model_copy(update={"scene_id": scene}), "provenance": {"run_id": f"run_{uuid.uuid4().hex}"},
        # The Library's own skill is far slower, so "measurably better" alone would let the engine's replace it.
        "validation": rival.validation.model_copy(update={"simulated_seconds": 999.0})})
    _site_registry(world).save_skill(rival)
    capsule = {**capsule, "task": {**capsule["task"], "scene_id": scene}}
    run["results"]["task"]["scene_id"] = scene
    assert _send(world["site"], alice.token(), _zip(run, capsule)).status_code == 201
    done = alice.call("POST", "/api/visibility", json={"kind": "skill", "id": capsule["skill_id"], "visibility": "public",
                                                       "confirm": True})
    assert done.status_code == 409 and "not re-run" in done.json()["detail"]


# ---------------------------------------------------------------- import: what stays out
def test_no_token_no_import(world, learned):
    assert _send(world["site"], None, b"x").status_code == 401
    assert _send(world["site"], "nimb_wrong", b"x").status_code == 401


def test_the_same_run_cannot_be_imported_twice(world, alice, learned):
    run, capsule = _fresh(*_real_bundle(world, learned))
    token = alice.token()
    assert _send(world["site"], token, _zip(run, capsule)).status_code == 201
    again = _send(world["site"], token, _zip(run, capsule))
    assert again.status_code == 409 and again.json()["detail"]["code"] == "already_shared"


def test_someone_elses_ids_cannot_be_overwritten(world, alice, bob, learned):
    run, capsule = _fresh(*_real_bundle(world, learned))
    assert _send(world["site"], alice.token(), _zip(run, capsule)).status_code == 201
    taken = _send(world["site"], bob.token(), _zip(run, capsule))
    assert taken.status_code == 409 and taken.json()["detail"]["code"] == "id_taken"
    assert _site_registry(world).get_run(run["run_id"]).owner_id == alice.user_id


@pytest.mark.parametrize("change, why", [
    (lambda r, c: r.update(status="failed"), "succeeded"),
    (lambda r, c: r.update(run_type="motion_check"), "discover"),
    (lambda r, c: c["validation"].update(success=False), "verified"),
    (lambda r, c: c["validation"].update(collisions=2), "collision"),
    (lambda r, c: c["validation"].update(endpoint_error_m=0.5, tolerance_m=1.0), "tolerance"),
    (lambda r, c: c["validation"].update(tolerance_m=1.0), "tolerance"),
    (lambda r, c: r.update(collision_count=3), "collision"),
    (lambda r, c: r.update(endpoint_error_m=0.009), "agree"),
    (lambda r, c: c["provenance"].update(run_id="run_20261105_000000_aaaaaa"), "agree"),
    (lambda r, c: r["results"]["task"].update(scene_id="shelf_v1_s1"), "agree"),
    (lambda r, c: r["results"]["capsule_draft"].update(skill_id="skill_reach_over_ffffff"), "agree"),
    (lambda r, c: c.update(source_robot_id="ur5e_01"), "agree"),
    (lambda r, c: r.update(artifacts={"video": "/artifacts/runs/run_other/x.mp4"}), "folder"),
    (lambda r, c: r.update(artifacts={"video": "https://evil.example/x.mp4"}), "folder"),
    (lambda r, c: r["results"].update(link="https://evil.example/x.png"), "link"),
    (lambda r, c: r["results"].update(link="/artifacts/runs/run_other/x.png"), "link"),
])
def test_an_import_that_does_not_hold_up_is_refused(world, alice, learned, change, why):
    run, capsule = _fresh(*_real_bundle(world, learned))
    change(run, capsule)
    done = _send(world["site"], alice.token(), _zip(run, capsule))
    assert done.status_code == 422, done.text
    assert why in done.json()["detail"]
    assert _site_registry(world).get_run(run["run_id"]) is None
    assert _site_registry(world).get_skill(capsule["skill_id"]) is None


def test_a_task_type_the_library_lacks_is_refused(world, alice, learned):
    run, capsule = _fresh(*_real_bundle(world, learned))
    scene = "designed_on_someones_computer_s3"
    capsule = {**capsule, "task": {**capsule["task"], "scene_id": scene}}
    run["results"]["task"]["scene_id"] = scene
    done = _send(world["site"], alice.token(), _zip(run, capsule))
    assert done.status_code == 409 and "task type" in done.json()["detail"]


def test_a_robot_the_library_cannot_stand_behind_is_refused(world, alice, learned):
    token = alice.token()
    run, capsule = _fresh(*_real_bundle(world, learned))
    wrong_model = _send(world["site"], token, _zip(run, {**capsule, "source_model_hash": "different"}))
    assert wrong_model.status_code == 409 and "model" in wrong_model.json()["detail"]
    run, capsule = _fresh(*_real_bundle(world, learned))
    run["source_robot_id"] = "up_someones_arm_1234"
    capsule["source_robot_id"] = "up_someones_arm_1234"
    uploaded = _send(world["site"], token, _zip(run, capsule))
    assert uploaded.status_code == 409 and "uploaded" in uploaded.json()["detail"]
    run, capsule = _fresh(*_real_bundle(world, learned))
    run["source_robot_id"] = "fr3_01"
    capsule["source_robot_id"] = "fr3_01"
    missing = _send(world["site"], token, _zip(run, capsule))
    assert missing.status_code == 409 and "fleet" in missing.json()["detail"]


def test_a_skill_needs_its_ancestors_on_the_library_first(world, alice, learned):
    run, capsule = _fresh(*_real_bundle(world, learned))
    capsule = {**capsule, "parent_skill_id": "skill_reach_over_abcdef", "lineage": ["skill_reach_over_abcdef"]}
    done = _send(world["site"], alice.token(), _zip(run, capsule))
    assert done.status_code == 409 and "skill_reach_over_abcdef" in done.json()["detail"]


@pytest.mark.parametrize("files, why", [
    ({"page.html": b"<script>alert(1)</script>"}, "type"),
    ({"pic.svg": b"<svg onload=alert(1)>"}, "type"),
    ({"final.png": b"<script>alert(1)</script>"}, "not a real"),
    ({"execution.mp4": b"<script>alert(1)</script>"}, "not a real"),
    ({"../../escape.png": PNG}, "path"),
    ({"/etc/x.png": PNG}, "path"),
])
def test_bad_files_are_refused(world, alice, learned, files, why, tmp_path):
    run, capsule = _fresh(*_real_bundle(world, learned))
    done = _send(world["site"], alice.token(), _zip(run, capsule, files))
    assert done.status_code == 422, done.text
    assert why in done.json()["detail"]
    assert not (imports_api.ARTIFACT_DIR / "runs" / run["run_id"]).exists()


def test_a_link_to_a_file_the_bundle_lacks_is_refused(world, alice, learned):
    run, capsule = _fresh(*_real_bundle(world, learned))
    done = _send(world["site"], alice.token(), _zip(run, capsule, {}))
    assert done.status_code == 422 and "missing" in done.json()["detail"]


@pytest.mark.parametrize("body", [b"not a zip", b""])
def test_a_broken_bundle_is_refused(world, alice, body):
    assert _send(world["site"], alice.token(), body).status_code == 422


def test_a_bundle_without_a_manifest_or_with_a_bad_one_is_refused(world, alice):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("files/final.png", PNG)
    assert _send(world["site"], alice.token(), out.getvalue()).status_code == 422
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("manifest.json", json.dumps({"run": {"run_id": "x"}, "capsule": {}}))
    assert _send(world["site"], alice.token(), out.getvalue()).status_code == 422


def test_ids_that_could_reach_outside_the_folder_are_refused(world, alice, learned):
    run, capsule = _fresh(*_real_bundle(world, learned))
    run["run_id"] = "../../evil"
    capsule["provenance"]["run_id"] = "../../evil"
    assert _send(world["site"], alice.token(), _zip(run, capsule)).status_code == 422


def test_a_zip_that_unpacks_to_too_much_is_refused(world, alice, learned, monkeypatch):
    monkeypatch.setattr(imports_api, "MAX_UNPACKED_BYTES", 10)
    run, capsule = _fresh(*_real_bundle(world, learned))
    assert _send(world["site"], alice.token(), _zip(run, capsule)).status_code == 413


def test_records_too_large_for_a_database_row_are_refused(world, alice, learned, monkeypatch):
    monkeypatch.setattr("app.services.imports.MAX_MANIFEST_BYTES", 10)
    run, capsule = _fresh(*_real_bundle(world, learned))
    assert _send(world["site"], alice.token(), _zip(run, capsule)).status_code == 413


def test_too_large_a_body_is_refused(world, alice, monkeypatch):
    monkeypatch.setattr(imports_api, "MAX_BUNDLE_BYTES", 10)
    assert _send(world["site"], alice.token(), b"x" * 11).status_code == 413


def test_daily_import_limit(world, learned, monkeypatch):
    dana = Person(world["site"], "dana")
    token = dana.token()
    monkeypatch.setattr(imports_api, "IMPORTS", password_auth.AttemptLimiter(limit=1, window_s=3600))
    run, capsule = _fresh(*_real_bundle(world, learned))
    assert _send(world["site"], token, _zip(run, capsule)).status_code == 201
    run, capsule = _fresh(*_real_bundle(world, learned))
    assert _send(world["site"], token, _zip(run, capsule)).status_code == 429


# ---------------------------------------------------------------- engine: connecting
def test_only_the_right_mode_has_each_side(world):
    assert world["site"].get("/api/link/status").status_code == 404
    assert world["engine"].post("/api/tokens", json={"name": "x"}).status_code == 404
    assert world["engine"].post("/api/imports", content=b"x").status_code == 404


def test_connecting_checks_the_token_and_never_gives_it_back(world, alice):
    engine = world["engine"]
    assert engine.put("/api/link/token", json={"token": "nimb_wrong"}).status_code == 400
    assert engine.get("/api/link/status").json()["connected"] is False
    token = alice.token()
    done = engine.put("/api/link/token", json={"token": token})
    assert done.status_code == 200, done.text
    status = engine.get("/api/link/status").json()
    assert status["connected"] is True and status["user_name"] == "alice"
    assert token not in json.dumps(status) and token not in done.text
    path = link_api.LINK_TOKEN_PATH
    assert stat.S_IMODE(path.stat().st_mode) == 0o600 and token in path.read_text()
    assert engine.delete("/api/link/token").status_code == 204
    assert engine.get("/api/link/status").json()["connected"] is False and not path.exists()


def test_engine_refuses_another_host_and_other_websites(world):
    engine = world["engine"]
    assert engine.get("/api/health", headers={"host": "evil.example"}).status_code == 400
    assert engine.post("/api/link/pull", headers={"origin": "https://evil.example"}).status_code == 403
    assert engine.get("/api/health", headers={"host": "127.0.0.1:17860"}).status_code == 200


def test_the_library_address_must_be_https_or_this_computer():
    assert library_link.check_library_url("https://nimbotics.net") == "https://nimbotics.net"
    assert library_link.check_library_url("http://127.0.0.1:8012/") == "http://127.0.0.1:8012"
    assert library_link.check_library_url("http://localhost:8000") == "http://localhost:8000"
    for bad in ("http://nimbotics.net", "ftp://x", "http://localhost.evil.com"):
        with pytest.raises(ValueError):
            library_link.check_library_url(bad)


# ---------------------------------------------------------------- engine: pulling
def test_links_become_absolute_library_addresses():
    record = {"artifacts": {"video": "/artifacts/runs/r/a.mp4"}, "results": {"x": [{"thumb": "/artifacts/runs/r/b.png"}]},
              "other": "/not/an/artifact", "n": 3}
    out = pull_links_absolute(record, "https://nimbotics.net")
    assert out["artifacts"]["video"] == "https://nimbotics.net/artifacts/runs/r/a.mp4"
    assert out["results"]["x"][0]["thumb"] == "https://nimbotics.net/artifacts/runs/r/b.png"
    assert out["other"] == "/not/an/artifact" and out["n"] == 3
    assert record["artifacts"]["video"] == "/artifacts/runs/r/a.mp4"


def _public_skill_on_site(world, robot: str, scene_seed: int, family: str = "wall_reach_v1") -> ExperienceCapsule:
    """A public run and skill stored on the Library, built from a real engine run's shape."""
    registry = _site_registry(world)
    sid = f"skill_reach_over_{uuid.uuid4().hex[:6]}"
    rid = f"run_20261105_000000_{uuid.uuid4().hex[:6]}"
    capsule = factories.capsule(sid, robot=robot, seed=scene_seed, family=family, route="over")
    capsule = capsule.model_copy(update={"provenance": {"run_id": rid}, "published_by": "erin"})
    from app.models.run import RunRecord
    registry.save_run(RunRecord(
        run_id=rid, run_type="discover", status="succeeded", source_robot_id=robot, task_seed=scene_seed, planner="p",
        simulator="MuJoCo", created_at=utcnow(), artifacts={"video": f"/artifacts/runs/{rid}/execution.mp4"},
        results={"task": {"scene_id": capsule.task.scene_id}, "published": True}))
    return registry.save_skill(capsule)


def test_pull_copies_public_work_and_links_back_to_the_library(world, alice, learned):
    capsule = _public_skill_on_site(world, "panda_01", 101)
    capsule = capsule.model_copy()
    with_hash = _engine_registry(world).get_passport("panda_01").model_hash
    _site_registry(world).update_skill(capsule.model_copy(update={"source_model_hash": with_hash}))
    done = world["engine"].post("/api/link/pull")
    assert done.status_code == 200, done.text
    body = done.json()
    assert body["skills_added"] >= 1
    pulled = _engine_registry(world).get_skill(capsule.skill_id)
    assert pulled.pulled_from == "http://testserver" and pulled.visibility == "public" and pulled.owner_id is None
    run = _engine_registry(world).get_run(capsule.provenance["run_id"])
    assert run.artifacts["video"].startswith("http://testserver/artifacts/runs/")
    # Asking again adds nothing.
    assert world["engine"].post("/api/link/pull").json()["skills_added"] == 0


def test_pull_never_copies_private_work(world, alice, learned):
    run, capsule = _fresh(*_real_bundle(world, learned))
    assert _send(world["site"], alice.token(), _zip(run, capsule)).status_code == 201
    world["engine"].post("/api/link/pull")
    assert _engine_registry(world).get_skill(capsule["skill_id"]) is None


def test_pull_adds_the_catalog_arms_and_computes_their_passports_here(world):
    capsule = _public_skill_on_site(world, "xarm7_01", 102)
    assert _engine_registry(world).get_passport("xarm7_01") is None
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(deps, "SESSION_SECRET", None)
        done = world["engine"].post("/api/link/pull").json()
    assert "xarm7_01" in done["robots_added"]
    passport = _engine_registry(world).get_passport("xarm7_01")
    assert passport is not None and "xarm7_01" in [r["robot_id"] for r in world["engine"].get("/api/robots").json()]
    # The factory's skill claims model hash "h", which is not this model: it is reported, not copied.
    assert _engine_registry(world).get_skill(capsule.skill_id) is None
    assert any(s["skill_id"] == capsule.skill_id and "model" in s["reason"] for s in done["skipped"])


def test_pull_skips_and_reports_what_it_cannot_use(world):
    registry = _site_registry(world)
    uploaded = factories.capsule(f"skill_reach_over_{uuid.uuid4().hex[:6]}", robot="up_strangers_arm_1")
    uploaded = uploaded.model_copy(update={"provenance": {"run_id": f"run_{uuid.uuid4().hex}"}})
    registry.save_skill(uploaded)
    done = world["engine"].post("/api/link/pull").json()
    assert any(s["skill_id"] == uploaded.skill_id and "uploaded" in s["reason"] for s in done["skipped"])
    assert _engine_registry(world).get_skill(uploaded.skill_id) is None


def test_pull_skips_a_task_type_this_engine_lacks_instead_of_reading_it_as_a_wall(world):
    capsule = factories.capsule(f"skill_reach_over_{uuid.uuid4().hex[:6]}", robot="panda_01")
    capsule = capsule.model_copy(update={
        "task": capsule.task.model_copy(update={"scene_id": "designed_elsewhere_s3"}),
        "provenance": {"run_id": f"run_{uuid.uuid4().hex}"},
        "source_model_hash": _engine_registry(world).get_passport("panda_01").model_hash})
    _site_registry(world).save_skill(capsule)
    done = world["engine"].post("/api/link/pull").json()
    assert any(s["skill_id"] == capsule.skill_id and "task type" in s["reason"] for s in done["skipped"])
    assert _engine_registry(world).get_skill(capsule.skill_id) is None


def test_pull_refreshes_a_verdict_and_removes_what_the_library_no_longer_offers(world):
    with_hash = _engine_registry(world).get_passport("panda_01").model_hash
    kept = _public_skill_on_site(world, "panda_01", 201)
    gone = _public_skill_on_site(world, "panda_01", 202)
    site = _site_registry(world)
    site.update_skill(kept.model_copy(update={"source_model_hash": with_hash}))
    site.update_skill(gone.model_copy(update={"source_model_hash": with_hash}))
    assert world["engine"].post("/api/link/pull").status_code == 200
    engine = _engine_registry(world)
    assert engine.get_skill(kept.skill_id) is not None and engine.get_skill(gone.skill_id) is not None

    verdict = Verification(status="verified", reason="held up", checked_at=utcnow(), simulator="MuJoCo 3.17.0")
    site.update_skill(site.get_skill(kept.skill_id).model_copy(update={"verification": verdict}))
    site.set_skill_visibility(gone.skill_id, "private")
    done = world["engine"].post("/api/link/pull").json()
    assert done["skills_removed"] >= 1
    assert engine.get_skill(kept.skill_id).verification.status == "verified"
    assert engine.get_run(kept.provenance["run_id"]).verification.status == "verified"
    assert engine.get_skill(gone.skill_id) is None and engine.get_run(gone.provenance["run_id"]) is None


def test_pull_never_removes_this_computers_own_work(world, learned):
    own = _engine_registry(world).get_skill_by_run(learned["run_id"])
    assert own.pulled_from is None
    world["engine"].post("/api/link/pull")
    assert _engine_registry(world).get_skill(own.skill_id) is not None


def test_pull_says_so_when_the_library_cannot_be_reached(world, monkeypatch):
    class Down:
        base_url = "http://testserver"

        def get(self, *a, **k):
            raise httpx.ConnectError("no route")

    monkeypatch.setattr(world["engine"].app.state, "library_client", Down())
    done = world["engine"].post("/api/link/pull")
    assert done.status_code == 502 and "reach" in done.json()["detail"]


# ---------------------------------------------------------------- engine: sharing
def test_sharing_needs_a_connection(world, learned):
    world["engine"].delete("/api/link/token")
    skill = learned["results"]["capsule_draft"]["skill_id"]
    assert world["engine"].post("/api/link/share", json={"skill_id": skill}).status_code == 409


def test_share_sends_the_real_run_files_and_marks_it_shared(world, alice, learned):
    engine = world["engine"]
    skill = learned["results"]["capsule_draft"]["skill_id"]
    assert engine.put("/api/link/token", json={"token": alice.token()}).status_code == 200
    done = engine.post("/api/link/share", json={"skill_id": skill})
    assert done.status_code == 200, done.text
    assert done.json()["shared"] == [skill]
    on_site = _site_registry(world).get_skill(skill)
    assert on_site.owner_id == alice.user_id and on_site.computed_on == "publisher_computer"
    folder = imports_api.ARTIFACT_DIR / "runs" / learned["run_id"]
    local = ARTIFACT_DIR / "runs" / learned["run_id"]
    assert {p.name for p in folder.iterdir()} == {p.name for p in local.iterdir() if p.suffix in (".mp4", ".png")}
    assert (folder / "execution.mp4").read_bytes() == (local / "execution.mp4").read_bytes()
    assert _engine_registry(world).get_skill(skill).shared_at is not None
    # Sharing it again is not an error and sends nothing new.
    assert engine.post("/api/link/share", json={"skill_id": skill}).json()["shared"] == []


def test_share_sends_local_ancestors_first_and_skips_library_ones(world, alice, learned):
    engine = world["engine"]
    parent = learned["results"]["capsule_draft"]["skill_id"]
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(deps, "SESSION_SECRET", None)
        started = engine.post("/api/transfers", json={"source_skill_id": parent, "target_robot_id": "ur5e_01", "publish": True})
        assert started.status_code == 202, started.text
        run = _wait(engine, started.json()["run_id"])
    assert run["status"] == "succeeded", run.get("error")
    child = run["results"]["capsule_draft"]["skill_id"]
    assert engine.put("/api/link/token", json={"token": alice.token()}).status_code == 200
    done = engine.post("/api/link/share", json={"skill_id": child})
    assert done.status_code == 200, done.text
    assert done.json()["shared"] == [child]  # the parent went earlier, and is known to be there
    saved = _site_registry(world).get_skill(child)
    assert saved.parent_skill_id == parent and saved.computed_on == "publisher_computer"


def test_a_skill_from_the_library_is_not_shared_back(world, alice):
    engine = world["engine"]
    pulled = next(s for s in _engine_registry(world).list_skills() if s.pulled_from)
    assert engine.put("/api/link/token", json={"token": alice.token()}).status_code == 200
    done = engine.post("/api/link/share", json={"skill_id": pulled.skill_id})
    assert done.status_code == 409 and "came from the Library" in done.json()["detail"]


def test_unknown_skill_on_share(world, alice):
    world["engine"].put("/api/link/token", json={"token": alice.token()})
    assert world["engine"].post("/api/link/share", json={"skill_id": "nope"}).status_code == 404


def test_a_refusal_from_the_library_is_passed_on(world, alice, learned, monkeypatch):
    engine = world["engine"]
    other = Person(world["site"], "frank")
    engine.put("/api/link/token", json={"token": other.token()})
    monkeypatch.setattr(imports_api, "IMPORTS", password_auth.AttemptLimiter(limit=0, window_s=3600))
    unshared = _engine_registry(world).get_skill_by_run(learned["run_id"])
    _engine_registry(world).update_skill(unshared.model_copy(update={"shared_at": None}))
    done = engine.post("/api/link/share", json={"skill_id": unshared.skill_id})
    assert done.status_code == 429 and "imports" in done.json()["detail"]


def test_make_bundle_only_holds_the_files_the_library_takes(tmp_path):
    folder = tmp_path / "runs" / "r1"
    folder.mkdir(parents=True)
    (folder / "execution.mp4").write_bytes(MP4)
    (folder / "final.png").write_bytes(PNG)
    (folder / "notes.txt").write_text("private")
    (folder / "recording.json").write_text("{}")
    (folder / "recording.npz").write_bytes(b"PK")
    capsule = factories.capsule("skill_x")
    own = "/artifacts/runs/r1/"
    run = RunRecord(run_id="r1", run_type="discover", status="succeeded", task_seed=1, planner="p", simulator="s",
                    created_at=utcnow(), results={"recording": {"samples": 3}},
                    artifacts={"video": own + "execution.mp4", "poster": own + "final.png",
                               "recording": own + "recording.json", "recording_data": own + "recording.npz"})
    archive = zipfile.ZipFile(io.BytesIO(make_bundle(run, capsule, tmp_path)))
    assert sorted(archive.namelist()) == ["files/execution.mp4", "files/final.png", "manifest.json"]
    # A recording's numbers stay on the engine: the copy the Library gets has no link to a file it was not sent.
    sent = json.loads(archive.read("manifest.json"))["run"]
    assert sent["artifacts"] == {"video": own + "execution.mp4", "poster": own + "final.png"}
    assert sent["results"]["recording"] == {"samples": 3}
    assert run.artifacts["recording"] == own + "recording.json"  # the engine's own record is unchanged
