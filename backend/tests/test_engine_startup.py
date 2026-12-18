"""What an engine does when it starts and what it reports (DECISIONS.md D110): honest render failures, runs cut off by
a stopped engine, the data version, SQLite paths with odd characters, health and the page at /."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import mujoco
import pytest
from fastapi.testclient import TestClient

from app import main as app_main
from app.engine_version import ENGINE_API, engine_version
from app.main import create_app
from app.models.run import RunEvent
from app.services import render
from app.services.jobs import INTERRUPTED_MESSAGE, create_run, fail_interrupted_runs, run_guarded
from app.services.registry import DATA_VERSION, NewerDataError, Registry, utcnow
from app.services.render import FrameRecorder, RenderUnavailable

SITE = "https://nimbotics.net"
TINY = mujoco.MjModel.from_xml_string("<mujoco><worldbody><geom size='.1'/></worldbody></mujoco>")


# ---------------------------------------------------------------- rendering failures are not physics failures
def _no_gl(*args, **kwargs):  # noqa: ANN002, ANN003, ANN202
    raise mujoco.FatalError("an OpenGL platform library has not been loaded into this process")


def test_a_missing_opengl_becomes_a_readable_render_error(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(render, "MODE", "engine")
    monkeypatch.setattr(render.mujoco, "Renderer", _no_gl)
    with pytest.raises(RenderUnavailable) as caught:
        FrameRecorder(TINY, width=64, height=64)
    text = str(caught.value)
    assert "OpenGL" in text and "start it again" in text and "Traceback" not in text


def test_a_server_that_cannot_render_does_not_send_its_visitors_to_an_engine(monkeypatch: pytest.MonkeyPatch):
    # On the hosted site (full mode) the visitor has no engine, and "this computer" would be the server.
    monkeypatch.setattr(render, "MODE", "full")
    monkeypatch.setattr(render.mujoco, "Renderer", _no_gl)
    with pytest.raises(RenderUnavailable) as caught:
        FrameRecorder(TINY, width=64, height=64)
    text = str(caught.value)
    assert "server could not record" in text and "not a physics result" in text
    assert "engine" not in text and "this computer" not in text


def test_the_render_message_names_the_engine_only_in_engine_mode():
    failure = mujoco.FatalError("no GL")
    assert "Stop the engine" in render.render_unavailable_message(failure, "engine")
    for mode in ("full", "library"):
        assert "engine" not in render.render_unavailable_message(failure, mode)


def test_a_frame_size_mistake_is_not_reported_as_missing_opengl():
    # The model's offscreen buffer is 640x480 by default: a bigger frame is a programming error, not a GL problem.
    with pytest.raises(ValueError):
        FrameRecorder(TINY, width=4000, height=64)


def test_a_run_that_cannot_render_fails_with_that_reason(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(render.mujoco, "Renderer", _no_gl)
    registry = Registry(tmp_path / "r.db")
    run = create_run(registry, "discover", task_seed=1, planner="offline", source_robot_id="panda_01")

    def body(ctx):  # noqa: ANN001, ANN202
        FrameRecorder(TINY, width=64, height=64)
        return ctx.finish(True, "should not get here")

    done = run_guarded(registry, run.run_id, body)
    assert done.status == "failed" and done.events[-1].message.startswith("Run stopped:")
    assert "OpenGL" in done.error and registry.get_skill_by_run(run.run_id) is None


# ---------------------------------------------------------------- runs cut off by a stopped engine
def _at(registry: Registry, run_id: str, status: str) -> None:
    registry.append_event(run_id, RunEvent(at=utcnow(), status=status, message=f"now {status}"))


def test_unfinished_runs_are_marked_failed_and_finished_ones_are_left(tmp_path: Path):
    registry = Registry(tmp_path / "r.db")
    queued, executing, succeeded, failed = (
        create_run(registry, "discover", task_seed=i, planner="offline", source_robot_id="panda_01").run_id
        for i in range(4))
    _at(registry, executing, "executing")
    _at(registry, succeeded, "succeeded")
    _at(registry, failed, "failed")
    before = {rid: registry.get_run(rid) for rid in (succeeded, failed)}

    assert sorted(fail_interrupted_runs(registry)) == sorted([queued, executing])
    for rid in (queued, executing):
        run = registry.get_run(rid)
        assert run.status == "failed" and run.error == INTERRUPTED_MESSAGE and run.finished_at is not None
        assert run.events[-1].message == INTERRUPTED_MESSAGE
        assert registry.get_skill_by_run(rid) is None
    assert {rid: registry.get_run(rid) for rid in before} == before
    assert fail_interrupted_runs(registry) == []


def test_an_engine_repairs_interrupted_runs_at_start_and_a_full_server_does_not():
    registry = Registry(app_main.DATABASE)
    for_engine = create_run(registry, "discover", task_seed=5, planner="offline", source_robot_id="panda_01")
    _at(registry, for_engine.run_id, "executing")
    with TestClient(create_app(mode="full")):
        assert registry.get_run(for_engine.run_id).status == "executing"
    with TestClient(create_app(mode="engine", site_origin=SITE), base_url="http://localhost"):
        assert registry.get_run(for_engine.run_id).status == "failed"


# ---------------------------------------------------------------- data version and SQLite paths
def _user_version(path: Path) -> int:
    with sqlite3.connect(path) as conn:
        return conn.execute("PRAGMA user_version").fetchone()[0]


def test_a_new_database_records_its_data_version(tmp_path: Path):
    Registry(tmp_path / "r.db")
    assert _user_version(tmp_path / "r.db") == DATA_VERSION


def test_data_from_a_newer_engine_is_refused_and_left_alone(tmp_path: Path):
    path = tmp_path / "r.db"
    Registry(path)
    with sqlite3.connect(path) as conn:
        conn.execute(f"PRAGMA user_version = {DATA_VERSION + 1}")
    before = path.read_bytes()
    with pytest.raises(NewerDataError, match="newer"):
        Registry(path)
    assert path.read_bytes() == before


@pytest.mark.parametrize("folder", ["c%41d", "e?f", "a#b", "Jane Doé", "x%2Fy"])
def test_sqlite_paths_with_odd_characters_land_exactly_there(tmp_path: Path, folder: str):
    path = tmp_path / folder / "nimbotics.db"
    Registry(path).list_runs()
    assert path.is_file()
    assert sorted(p.name for p in tmp_path.iterdir()) == [folder]


# ---------------------------------------------------------------- health and the page at /
@pytest.fixture(scope="module")
def engine():
    with TestClient(create_app(mode="engine", site_origin=SITE), base_url="http://localhost") as c:
        yield c


def test_health_names_the_engine_version_and_api(engine):
    body = engine.get("/api/health").json()
    assert body["engine"] == {"version": engine_version(), "api": ENGINE_API, "lab": False}
    assert body["engine"]["version"] == "0.1.0"
    render_caps = body["capabilities"]["render"]
    assert set(render_caps) == {"backend", "renderer", "effects"}


def test_a_library_site_says_it_does_not_render():
    with TestClient(create_app(mode="library")) as c:
        assert c.get("/api/health").json()["capabilities"]["render"] is None


def test_the_engine_answers_at_root_with_a_link_to_the_lab(engine):
    r = engine.get("/")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    assert f'href="{SITE}/lab"' in r.text and "Nimbotics engine" in r.text and engine_version() in r.text


def test_the_page_escapes_the_site_address():
    with TestClient(create_app(mode="engine", site_origin='https://x.test"><script>'),
                    base_url="http://localhost") as c:
        assert "<script>" not in c.get("/").text


def test_only_an_engine_serves_that_page():
    with TestClient(create_app(mode="library", web_dir=None)) as c:
        assert c.get("/").status_code == 404
