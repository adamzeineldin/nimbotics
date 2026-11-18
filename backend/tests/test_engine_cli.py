"""`nimbotics-engine` (app/engine_cli.py, D110): its environment, home, port, lock and what it tells a person."""

from __future__ import annotations

import json
import os
import signal
import socket
import stat
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx
import pytest

from app import engine_cli
from app.config import MENAGERIE_DIR
from app.engine_cli import (
    ENGINE_PORT, EngineStop, acquire_home_lock, claim_port, engine_env, make_home, port_owner, read_home_env,
)
from app.engine_version import engine_version
from app.menagerie_pin import managed_models_dir

BACKEND = Path(__file__).resolve().parents[1]
START_TIMEOUT_S = 120


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


# ---------------------------------------------------------------- environment
def test_the_engine_port_is_not_gradios():
    assert ENGINE_PORT == 17860


def test_models_default_to_the_managed_folder_under_home(tmp_path: Path):
    env = engine_env(tmp_path, {})
    assert env["NIMBOTICS_MENAGERIE_DIR"] == str(managed_models_dir(tmp_path))
    assert env["NIMBOTICS_MENAGERIE_DIR"].endswith(f"models/{managed_models_dir(tmp_path).name}")


def test_a_model_folder_the_user_names_is_kept(tmp_path: Path):
    assert engine_env(tmp_path, {"NIMBOTICS_MENAGERIE_DIR": "/mine"})["NIMBOTICS_MENAGERIE_DIR"] == "/mine"
    from_file = engine_env(tmp_path, {}, {"NIMBOTICS_MENAGERIE_DIR": "/from-file"})
    assert from_file["NIMBOTICS_MENAGERIE_DIR"] == "/from-file"


def test_home_env_file_is_used_but_never_beats_the_engine_rules(tmp_path: Path):
    home_file = {"MODEL_API_KEY": "file-key", "DATABASE_URL": "postgres://cloud", "NIMBOTICS_DB_PATH": "/elsewhere.db",
                 "NIMBOTICS_MODE": "full", "META_MODEL_ID": "file-model"}
    env = engine_env(tmp_path, {"META_MODEL_ID": "shell-model"}, home_file)
    assert env["MODEL_API_KEY"] == "file-key"  # the documented place for the user's own key
    assert "META_MODEL_ID" not in env  # the shell's own value wins, so it is left as it is
    assert env["DATABASE_URL"] == ""  # hosted-only settings stay blank whatever the file says
    assert env["NIMBOTICS_DB_PATH"] == str(tmp_path / "nimbotics.db")
    assert env["NIMBOTICS_MODE"] == "engine"


def test_read_home_env(tmp_path: Path):
    assert read_home_env(tmp_path) == {}
    lines = "# mine\nMODEL_API_KEY=abc123\nEMPTY=\nexport META_MODEL_ID='m1'\n"
    (tmp_path / ".env").write_text(lines, encoding="utf-8")
    assert read_home_env(tmp_path) == {"MODEL_API_KEY": "abc123", "EMPTY": "", "META_MODEL_ID": "m1"}


# ---------------------------------------------------------------- home, port and lock
def test_a_new_home_is_private(tmp_path: Path):
    home = make_home(tmp_path / "new" / "home")
    assert stat.S_IMODE(home.stat().st_mode) == 0o700


def test_an_existing_home_is_left_as_it_is(tmp_path: Path):
    tmp_path.chmod(0o755)
    make_home(tmp_path)
    assert stat.S_IMODE(tmp_path.stat().st_mode) == 0o755


def test_one_engine_per_home(tmp_path: Path):
    first = acquire_home_lock(tmp_path)
    try:
        with pytest.raises(EngineStop, match="already using"):
            acquire_home_lock(tmp_path)
    finally:
        first.close()
    acquire_home_lock(tmp_path).close()


class _Answer(BaseHTTPRequestHandler):
    body = b"{}"

    def do_GET(self) -> None:  # noqa: N802 - the http.server name
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.end_headers()
        self.wfile.write(self.body)

    def log_message(self, *args: object) -> None:
        pass


@pytest.fixture
def answering() -> Iterator[ThreadingHTTPServer]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Answer)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()


def test_a_busy_port_is_named_for_what_answers_there(answering: ThreadingHTTPServer):
    port = answering.server_address[1]
    with pytest.raises(OSError):
        claim_port(port).close()
    _Answer.body = b'{"status": "ok", "mode": "engine"}'
    assert port_owner(port) == "engine"
    _Answer.body = b"<html>a different program</html>"
    assert port_owner(port) == "other"


def test_a_second_start_on_a_port_held_by_an_engine_says_already_running(
        tmp_path: Path, answering: ThreadingHTTPServer, capsys: pytest.CaptureFixture[str]):
    _Answer.body = b'{"status": "ok", "mode": "engine"}'
    code = engine_cli.main(["--port", str(answering.server_address[1]), "--home", str(tmp_path)])
    out = capsys.readouterr().out
    assert code == 0 and "already running" in out


def test_a_port_held_by_another_program_is_a_plain_message(
        tmp_path: Path, answering: ThreadingHTTPServer, capsys: pytest.CaptureFixture[str]):
    _Answer.body = b"<html>a different program</html>"
    code = engine_cli.main(["--port", str(answering.server_address[1]), "--home", str(tmp_path)])
    out = capsys.readouterr().out
    assert code == 1 and "in use by another program" in out and "Traceback" not in out
    assert str(tmp_path / "logs" / "engine.log") in out


def test_the_lab_port_taken_never_suggests_a_port_the_lab_cannot_find(monkeypatch: pytest.MonkeyPatch):
    # The hosted Lab looks for the engine on 17860 only (lib/api.ts), so --port elsewhere comes with that warning.
    monkeypatch.setattr(engine_cli, "_program_on_port", lambda port: "Python")
    text = engine_cli._busy_port_message(ENGINE_PORT, "other")
    assert "in use by another program (Python)" in text and "close that program" in text
    assert f"--port {ENGINE_PORT + 1}" in text and "will not find" in text
    elsewhere = engine_cli._busy_port_message(18000, "other")
    assert "--port 18001" in elsewhere


def test_the_ready_line_on_another_port_says_the_lab_will_not_find_it(tmp_path: Path):
    usual = engine_cli.ready_message(ENGINE_PORT, tmp_path, "https://nimbotics.net")
    assert "Open the Lab at https://nimbotics.net/lab" in usual
    other = engine_cli.ready_message(17991, tmp_path, "https://nimbotics.net")
    assert "Open the Lab at" not in other
    assert f"only on port {ENGINE_PORT}" in other and "will not find" in other


def test_model_download_progress_is_in_megabytes_on_disk(capsys: pytest.CaptureFixture[str]):
    # Decimal megabytes, as the site states sizes (lib/menagerieCredit.ts): Panda is 36,560,926 bytes.
    progress = engine_cli._ProgressPrinter()
    progress("franka_emika_panda", 0, 36_560_926)
    progress("franka_emika_panda", 36_560_926, 36_560_926)
    out = capsys.readouterr().out
    assert "franka_emika_panda robot model (37 MB on disk" in out and "34.9" not in out


def test_a_model_fetched_again_is_not_called_a_first_start(capsys: pytest.CaptureFixture[str]):
    # Seen in the real T6 run: a changed panda.xml brought the folder back, and the line said "first start only".
    progress = engine_cli._ProgressPrinter(again={"franka_emika_panda"})
    progress("franka_emika_panda", 0, 36_560_926)
    progress("universal_robots_ur5e", 0, 33_000_000)
    lines = capsys.readouterr().out.splitlines()
    assert "first start" not in lines[0] and "again" in lines[0] and "37 MB on disk" in lines[0]
    assert "first start only" in lines[1]


def test_version_answers_without_touching_anything(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    assert engine_cli.main(["--version", "--home", str(tmp_path / "never")]) == 0
    assert capsys.readouterr().out.strip() == f"nimbotics-engine {engine_version()} (api 1)"
    assert not (tmp_path / "never").exists()


# ---------------------------------------------------------------- real processes
def _engine_env(**extra: str) -> dict[str, str]:
    """The checkout's own models, so no test ever downloads, and nothing from the developer's .env."""
    return {**os.environ, "NIMBOTICS_MENAGERIE_DIR": str(MENAGERIE_DIR), "MODEL_API_KEY": "", **extra}


def _start(home: Path, port: int, **extra: str) -> subprocess.Popen:
    return subprocess.Popen([sys.executable, "-m", "app.engine_cli", "--port", str(port), "--home", str(home)],
                            cwd=BACKEND, env=_engine_env(**extra), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True)


def _wait_for_health(engine: subprocess.Popen, port: int) -> dict:
    deadline = time.time() + START_TIMEOUT_S
    while time.time() < deadline and engine.poll() is None:
        try:
            return httpx.get(f"http://127.0.0.1:{port}/api/health", timeout=2).json()
        except httpx.TransportError:
            time.sleep(0.5)
    raise AssertionError(f"engine did not start: exit {engine.poll()}")


def test_an_engine_starts_says_ready_after_binding_and_stops_quickly_on_ctrl_c(tmp_path: Path):
    port = _free_port()
    engine = _start(tmp_path, port)
    try:
        health = _wait_for_health(engine, port)
        assert health["mode"] == "engine" and health["engine"]["version"] == engine_version()
        assert health["capabilities"]["render"]["backend"] == ("cgl" if sys.platform == "darwin" else
                                                               health["capabilities"]["render"]["backend"])
        assert "Nimbotics engine" in httpx.get(f"http://127.0.0.1:{port}/", timeout=5).text
        second = subprocess.run([sys.executable, "-m", "app.engine_cli", "--port", str(port), "--home",
                                 str(tmp_path / "other")], cwd=BACKEND, env=_engine_env(), capture_output=True,
                                text=True, timeout=60)
        assert second.returncode == 0 and "already running" in second.stdout
        same_home = subprocess.run([sys.executable, "-m", "app.engine_cli", "--port", str(_free_port()), "--home",
                                    str(tmp_path)], cwd=BACKEND, env=_engine_env(), capture_output=True, text=True,
                                   timeout=60)
        assert same_home.returncode == 1 and "already using" in same_home.stdout
        started = time.time()
        engine.send_signal(signal.SIGINT)
        out, _ = engine.communicate(timeout=30)
        assert time.time() - started < 10
    finally:
        if engine.poll() is None:
            engine.kill()
            engine.wait(timeout=30)
    ready = out.index("Nimbotics engine ready")
    assert out.index("Application startup complete") < ready  # printed only once the port answers
    assert "Stopping" in out and "Traceback" not in out
    assert (tmp_path / "logs" / "engine.log").is_file() and (tmp_path / "nimbotics.db").is_file()


def test_no_opengl_stops_the_engine_with_the_fix_and_no_traceback(tmp_path: Path):
    # On this Mac MuJoCo refuses osmesa, which stands in for a computer without OpenGL.
    done = subprocess.run([sys.executable, "-m", "app.engine_cli", "--port", str(_free_port()), "--home",
                           str(tmp_path)], cwd=BACKEND, env=_engine_env(MUJOCO_GL="osmesa"), capture_output=True,
                          text=True, timeout=120)
    assert done.returncode == 1
    assert "cannot draw" in done.stdout and "MUJOCO_GL=osmesa" in done.stdout
    assert "Traceback" not in done.stdout + done.stderr
    assert str(tmp_path / "logs" / "engine.log") in done.stdout


def test_a_model_download_that_cannot_reach_its_source_is_a_plain_message(tmp_path: Path):
    closed = _free_port()
    done = subprocess.run([sys.executable, "-m", "app.engine_cli", "--port", str(_free_port()), "--home",
                           str(tmp_path)], cwd=BACKEND,
                          env={**_engine_env(), "NIMBOTICS_MENAGERIE_DIR": "",
                               "NIMBOTICS_MODEL_BASE": f"http://127.0.0.1:{closed}"},
                          capture_output=True, text=True, timeout=120)
    assert done.returncode == 1 and "Traceback" not in done.stdout + done.stderr
    assert "franka_emika_panda" in done.stdout and str(tmp_path / "logs" / "engine.log") in done.stdout
    assert not (managed_models_dir(tmp_path) / "franka_emika_panda").exists()


def test_check_loads_and_draws_a_default_arm(tmp_path: Path):
    done = subprocess.run([sys.executable, "-m", "app.engine_cli", "--check", "--home", str(tmp_path)], cwd=BACKEND,
                          env=_engine_env(), capture_output=True, text=True, timeout=300)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "Check passed" in done.stdout and "panda_01" in done.stdout
    report = json.loads((tmp_path / "logs" / "check.json").read_text(encoding="utf-8"))
    assert report["robot_id"] == "panda_01" and report["pinned"] is True and report["brightest"] > 0


# ------------------------------------------------------------------------------------------------- the Mac app (D122)


def test_closing_stdin_stops_an_engine_the_mac_app_started():
    """The Mac app holds the engine's stdin open; if the app dies, the closed pipe stops the engine (no orphan)."""
    read_end, write_end = os.pipe()
    stopped = threading.Event()
    with os.fdopen(read_end, "rb", buffering=0) as stream:
        watcher = engine_cli.stop_when_closed(stream, stopped.set)
        time.sleep(0.05)
        assert not stopped.is_set(), "it must wait while the app holds the pipe"
        os.write(write_end, b"anything the app might send\n")
        time.sleep(0.05)
        assert not stopped.is_set(), "only end of file stops it"
        os.close(write_end)
        watcher.join(timeout=2)
    assert stopped.is_set()


def test_only_the_mac_app_turns_on_the_stdin_watch():
    assert engine_cli.watches_stdin({"NIMBOTICS_LAUNCHER": "mac-app"})
    assert not engine_cli.watches_stdin({})
    assert not engine_cli.watches_stdin({"NIMBOTICS_LAUNCHER": "terminal"})


def test_an_engine_whose_app_died_stops_even_though_its_output_is_gone(tmp_path: Path):
    """The app's death closes the engine's stdout as well as its stdin: the stop must not fail on a broken pipe."""
    port = _free_port()
    env = {**os.environ, "NIMBOTICS_HOME": str(tmp_path / "home"), "NIMBOTICS_LAUNCHER": "mac-app",
           "NIMBOTICS_MENAGERIE_DIR": str(MENAGERIE_DIR)}
    child = subprocess.Popen([sys.executable, "-I", "-B", "-u", "-c",
                              f"import sys; sys.path.insert(0, {str(BACKEND)!r}); from app.engine_cli import main; "
                              f"sys.exit(main(['--port', '{port}']))"],
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env,
                             cwd=tmp_path)
    try:
        deadline = time.monotonic() + START_TIMEOUT_S
        while time.monotonic() < deadline:
            try:
                if httpx.get(f"http://127.0.0.1:{port}/api/health", timeout=1).status_code == 200:
                    break
            except httpx.TransportError:
                time.sleep(0.3)
        else:
            pytest.fail("the engine did not start")
        child.stdout.close()  # the app is gone: nobody reads its output any more...
        child.stdin.close()  # ...and its end of stdin closes
        assert child.wait(timeout=15) in (0, 130)
    finally:
        if child.poll() is None:
            child.kill()
            child.wait()
