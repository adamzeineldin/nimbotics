"""An engine's API routes download a missing arm off the simulation worker, then compute its passport on it."""

from __future__ import annotations

import logging
import threading
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from app import config
from app.main import create_app
from app.menagerie_pin import managed_models_dir
from app.models.link import PullResult
from app.services import fleet, library_link, model_fetch, model_store, robot_catalog
from app.services.model_hash import compute_dir_hash
from app.services.registry import PassportRow, Registry, utcnow
from tests.pinned_models import PINNED_HASHES
from tests.upstream import CheckoutFiles, Upstream

WORKER_THREAD_PREFIX = "nimbotics-sim"
UNREACHABLE_LIBRARY = "http://127.0.0.1:9"


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    """An engine whose model folder starts empty and whose 'upstream' serves the real checkout locally."""
    root = tmp_path_factory.mktemp("engine")
    upstream = Upstream(CheckoutFiles(config.MENAGERIE_DIR))
    models = managed_models_dir(root / "home")
    downloads: list[tuple[str, str]] = []
    real_fetch = model_fetch._fetch_into_place

    def recording(pinned, *args, **kwargs):
        downloads.append((pinned.model_dir, threading.current_thread().name))
        return real_fetch(pinned, *args, **kwargs)

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(robot_catalog, "MENAGERIE_DIR", models)
        mp.setattr(model_store, "MODE", "engine")
        mp.setattr(model_fetch, "MODEL_BASE", upstream.base)
        mp.setattr(model_fetch, "_fetch_into_place", recording)
        mp.setattr("app.main.DATABASE", root / "engine.db")
        # Default arms' passports are not what these tests are about; the enabled arms' passports are real.
        mp.setattr("app.main.ensure_passports", lambda worker, registry: [])
        library = httpx.Client(base_url=UNREACHABLE_LIBRARY)
        try:
            with TestClient(create_app(mode="engine", library_client=library), base_url="http://localhost") as engine:
                yield SimpleNamespace(engine=engine, upstream=upstream, models=models, downloads=downloads)
        finally:
            library.close()
            upstream.close()


def _fleet(world) -> set[str]:
    return {r["robot_id"] for r in world.engine.get("/api/robots").json()}


def _downloads_of(world, model_dir: str) -> list[str]:
    return [thread for name, thread in world.downloads if name == model_dir]


def test_startup_brought_the_default_arms_exactly(world):
    for model_dir in ("franka_emika_panda", "universal_robots_ur5e"):
        assert compute_dir_hash(world.models / model_dir) == PINNED_HASHES[model_dir]


def test_enable_downloads_off_the_worker_and_computes_a_real_passport(world):
    answer = world.engine.post("/api/robots/lite6_01/enable")
    assert answer.status_code == 200, answer.text
    assert answer.json()["dof"] == 6 and answer.json()["model_hash"] == PINNED_HASHES["ufactory_lite6"]
    threads = _downloads_of(world, "ufactory_lite6")
    assert len(threads) == 1 and not threads[0].startswith(WORKER_THREAD_PREFIX)
    pinned = model_fetch.load_manifest().models["ufactory_lite6"]
    assert all(world.upstream.hits(f"ufactory_lite6/{f.path}") == 1 for f in pinned.files)

    assert world.engine.post("/api/robots/lite6_01/enable").status_code == 200
    assert len(_downloads_of(world, "ufactory_lite6")) == 1  # present and exact: nothing fetched again


def test_a_failed_download_is_a_plain_refusal_that_adds_nothing(world):
    world.upstream.script["ufactory_xarm7/scene.xml"] = ["404"]
    answer = world.engine.post("/api/robots/xarm7_01/enable")
    assert answer.status_code == 422
    assert "Could not load xarm7_01" in answer.json()["detail"] and "404" in answer.json()["detail"]
    assert "xarm7_01" not in _fleet(world) and not (world.models / "ufactory_xarm7").exists()


def test_pull_downloads_each_arm_before_adding_it_and_skips_one_that_fails(world, monkeypatch):
    plan = SimpleNamespace(robots=frozenset({"gen3_01", "z1_01"}))
    world.upstream.script["unitree_z1/scene.xml"] = ["404"]
    monkeypatch.setattr(library_link, "plan_pull", lambda registry, client, token=None: plan)
    monkeypatch.setattr(library_link, "apply_pull",
                        lambda registry, p, url, added: PullResult(library_url=url, robots_added=added))
    answer = world.engine.post("/api/link/pull")
    assert answer.status_code == 200, answer.text
    assert answer.json()["robots_added"] == ["gen3_01"]
    threads = _downloads_of(world, "kinova_gen3")
    assert len(threads) == 1 and not threads[0].startswith(WORKER_THREAD_PREFIX)
    assert "gen3_01" in _fleet(world) and "z1_01" not in _fleet(world)


# ------------------------------------------------------------------------------- startup passports


@pytest.fixture
def registry(tmp_path) -> Registry:
    return Registry(tmp_path / "fleet.db")


def test_startup_skips_an_arm_whose_files_are_gone(registry, tmp_path, monkeypatch, caplog):
    monkeypatch.setattr(robot_catalog, "MENAGERIE_DIR", tmp_path / "empty")
    computed = []
    monkeypatch.setattr(fleet, "compute_passport", lambda worker, reg, robot_id: computed.append(robot_id))
    with caplog.at_level(logging.WARNING, logger=fleet.__name__):
        assert fleet.ensure_passports(None, registry) == []
    assert computed == [] and "panda_01" in caplog.text


def test_an_unreadable_stored_passport_counts_as_missing(registry, monkeypatch, caplog):
    with registry._tx() as session:
        session.merge(PassportRow(robot_id="panda_01", model_hash="x", payload={"robot_id": "panda_01", "old": 1},
                                  created_at=utcnow()))
    with caplog.at_level(logging.WARNING):
        assert registry.get_passport("panda_01") is None
    assert "panda_01" in caplog.text
    recomputed = []
    monkeypatch.setattr(fleet, "compute_passport", lambda worker, reg, robot_id: recomputed.append(robot_id) or robot_id)
    monkeypatch.setattr(fleet, "fleet_ids", lambda reg: ["panda_01"])
    assert fleet.ensure_passports(None, registry) == ["panda_01"] and recomputed == ["panda_01"]
