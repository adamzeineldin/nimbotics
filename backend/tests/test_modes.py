"""Server modes (DECISIONS.md D104): full, library (hosted, no simulation) and engine (local, simulates)."""

from __future__ import annotations

import os
import re
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import MENAGERIE_DIR
from app.engine_cli import engine_env
from app.main import create_app
from app.modes import cors_origin_regex, parse_mode, simulates

SITE = "https://nimbotics.net"


def test_parse_mode_defaults_to_full_and_rejects_unknown():
    assert parse_mode(None) == "full" and parse_mode("") == "full"
    assert parse_mode(" Engine ") == "engine"
    with pytest.raises(ValueError, match="NIMBOTICS_MODE"):
        parse_mode("cloud")


def test_only_library_mode_does_not_simulate():
    assert simulates("full") and simulates("engine") and not simulates("library")


def test_cors_regex_opens_the_site_only_to_an_engine():
    engine = re.compile(cors_origin_regex("engine", None, SITE))
    full = re.compile(cors_origin_regex("full", None, SITE))
    assert engine.fullmatch(SITE) and engine.fullmatch("http://localhost:3000")
    assert not engine.fullmatch("https://nimbotics.net.evil.com") and not engine.fullmatch("https://evil.com")
    assert full.fullmatch("http://127.0.0.1:3000") and not full.fullmatch(SITE)
    assert cors_origin_regex("engine", r"https://x\.test", SITE) == r"https://x\.test"


@pytest.fixture(scope="module")
def library_client():
    with TestClient(create_app(mode="library")) as c:
        yield c


def test_library_health_says_it_does_not_simulate(library_client):
    body = library_client.get("/api/health").json()
    assert body["mode"] == "library" and body["capabilities"]["simulate"] is False


def test_library_refuses_runs_with_a_pointer_to_the_engine(library_client):
    r = library_client.post("/api/robots/panda_01/motion-check", json={"seed": 7})
    assert r.status_code == 501 and "engine" in r.json()["detail"]
    discover = library_client.post("/api/runs/discover", json={"robot_id": "panda_01", "scene_seed": 1})
    assert discover.status_code == 501


def test_library_still_serves_reads(library_client):
    assert library_client.get("/api/robots").status_code == 200
    assert library_client.get("/api/skills").status_code == 200
    assert library_client.get("/api/runs").status_code == 200


@pytest.fixture(scope="module")
def engine_client():
    with TestClient(create_app(mode="engine", site_origin=SITE), base_url="http://localhost") as c:
        yield c


def test_engine_health_says_it_simulates(engine_client):
    body = engine_client.get("/api/health").json()
    assert body["mode"] == "engine" and body["capabilities"]["simulate"] is True


def test_engine_answers_the_site_preflight_with_private_network_access(engine_client):
    r = engine_client.options("/api/health", headers={
        "Origin": SITE, "Access-Control-Request-Method": "GET", "Access-Control-Request-Private-Network": "true",
    })
    assert r.status_code == 200
    assert r.headers["access-control-allow-origin"] == SITE
    assert r.headers["access-control-allow-private-network"] == "true"


def test_engine_refuses_other_sites(engine_client):
    r = engine_client.options("/api/health", headers={
        "Origin": "https://evil.com", "Access-Control-Request-Method": "GET",
        "Access-Control-Request-Private-Network": "true",
    })
    # Refused: without an allowed origin the browser blocks the call whatever else the preflight says.
    assert r.status_code == 400 and "access-control-allow-origin" not in r.headers


def test_full_mode_never_sends_the_private_network_header():
    with TestClient(create_app(mode="full")) as c:
        r = c.options("/api/health", headers={
            "Origin": "http://localhost:3000", "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Private-Network": "true",
        })
    assert "access-control-allow-private-network" not in r.headers


def test_engine_env_keeps_everything_on_this_computer(tmp_path: Path):
    env = engine_env(tmp_path, {"DATABASE_URL": "postgres://cloud", "NIMBOTICS_S3_BUCKET": "b",
                                "GOOGLE_CLIENT_ID": "g", "MODEL_API_KEY": "user-key"})
    assert env["NIMBOTICS_MODE"] == "engine"
    for key in ("DATABASE_URL", "NIMBOTICS_S3_ENDPOINT", "NIMBOTICS_S3_BUCKET", "GOOGLE_CLIENT_ID",
                "GITHUB_CLIENT_ID", "NIMBOTICS_SESSION_SECRET", "NIMBOTICS_WEB_DIR", "NIMBOTICS_PUBLIC_URL"):
        assert env[key] == ""
    assert env["NIMBOTICS_DB_PATH"] == str(tmp_path / "nimbotics.db")
    assert env["NIMBOTICS_ARTIFACT_DIR"] == str(tmp_path / "artifacts")
    assert env["NIMBOTICS_UPLOAD_DIR"] == str(tmp_path / "uploads")
    # The user's own model key is theirs to use; the engine leaves it alone.
    assert "MODEL_API_KEY" not in env


def test_make_engine_command_starts_an_engine_that_answers(tmp_path: Path):
    """`make engine` runs this. It must not need the editable install: some Macs hide its .pth file, and Python skips it.

    Like `make engine`, it names the checkout's model folder, so the engine downloads nothing.
    """
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    env = {**os.environ, "NIMBOTICS_MENAGERIE_DIR": str(MENAGERIE_DIR)}
    engine = subprocess.Popen([sys.executable, "-m", "app.engine_cli", "--port", str(port), "--home", str(tmp_path)],
                              cwd=Path(__file__).resolve().parents[1], env=env,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        deadline = time.time() + 90
        while time.time() < deadline and engine.poll() is None:
            try:
                assert httpx.get(f"http://127.0.0.1:{port}/api/health", timeout=2).json()["mode"] == "engine"
                assert (tmp_path / "nimbotics.db").exists()
                assert not (tmp_path / "models").exists()
                return
            except httpx.TransportError:
                time.sleep(0.5)
        raise AssertionError(f"engine did not start: exit {engine.poll()}")
    finally:
        engine.terminate()
        engine.wait(timeout=30)
