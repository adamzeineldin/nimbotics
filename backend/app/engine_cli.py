"""`nimbotics-engine`: run the simulation engine on this computer for the hosted site (DECISIONS.md D104, D110).

The engine listens on 127.0.0.1 only and keeps its runs, files, models and log under NIMBOTICS_HOME (~/.nimbotics).
It never uses the hosted Library's database, bucket or sign-in keys, even if a .env file names them.
"""

from __future__ import annotations

import argparse
import errno
import json
import logging
import os
import signal
import socket
import subprocess
import sys
import threading
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import IO, BinaryIO

from app.engine_gl import GlUnavailable, choose_gl, gl_environment
from app.engine_log import EngineLog, log_path, setup_logging
from app.engine_version import ENGINE_API, engine_version
from app.menagerie_pin import managed_models_dir

ENGINE_HOST = "127.0.0.1"
# Not 7860: that is Gradio's default (and the hosted image's), and the Lab looks for one fixed port (D110).
ENGINE_PORT = 17860
LOWEST_PORT, HIGHEST_PORT = 1024, 65535
BYTES_PER_MB = 1_000_000  # the site's megabytes (frontend/lib/menagerieCredit.ts)
HOME_MODE = 0o700
HOME_ENV_FILE = ".env"
LOCK_FILE = "engine.lock"
CHECK_REPORT = "check.json"
GRACEFUL_SHUTDOWN_S = 3  # a run in progress is not waited for: the next start marks it failed
HEALTH_TIMEOUT_S = 2.0
CHECK_TIMEOUT_S = 300
STARTUP_FAILURE = 3  # uvicorn's exit code when the app's start-up fails
EXIT_OK, EXIT_FAILED, EXIT_INTERRUPTED = 0, 1, 130
# Marks a record for the log file only, when the terminal already shows the same words.
FILE_ONLY = {"file_only": True}
DEFAULT_SITE = "https://nimbotics.net"
# Set by the Mac app (installer/mac/EngineApp.swift, D122), which holds the engine's stdin open while it runs.
LAUNCHER_ENV, MAC_APP_LAUNCHER = "NIMBOTICS_LAUNCHER", "mac-app"
STDIN_READ_BYTES = 4096
# Hosted-only settings an engine must not inherit (load_dotenv never overrides a variable already set, even to "").
HOSTED_ONLY = (
    "DATABASE_URL", "NIMBOTICS_S3_ENDPOINT", "NIMBOTICS_S3_BUCKET", "NIMBOTICS_S3_ACCESS_KEY_ID",
    "NIMBOTICS_S3_SECRET_ACCESS_KEY", "NIMBOTICS_S3_PUBLIC_URL", "GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET",
    "GITHUB_CLIENT_ID", "GITHUB_CLIENT_SECRET", "NIMBOTICS_SESSION_SECRET", "NIMBOTICS_PUBLIC_URL",
    "NIMBOTICS_APP_URL", "NIMBOTICS_WEB_DIR", "NIMBOTICS_MAX_PENDING_JOBS", "NIMBOTICS_VERIFIER_KEY",
    "NIMBOTICS_BILLING", "STRIPE_SECRET_KEY", "STRIPE_WEBHOOK_SECRET", "STRIPE_PRICE_ID",
    "NIMBOTICS_ORIGIN_SECRET",
)

log = logging.getLogger("nimbotics.engine")


class EngineStop(Exception):
    """An expected reason not to start, worded for a person who is not a programmer."""

    def __init__(self, message: str, exit_code: int = EXIT_FAILED) -> None:
        super().__init__(message)
        self.exit_code = exit_code


# ------------------------------------------------------------------------------------------------- environment


def default_home(environ: Mapping[str, str]) -> Path:
    return Path(environ.get("NIMBOTICS_HOME") or Path.home() / ".nimbotics")


def read_home_env(home: Path) -> dict[str, str]:
    """Settings from <home>/.env (the documented place for a person's own MODEL_API_KEY); {} without one."""
    from dotenv import dotenv_values  # not app.config: nothing may read the environment's settings yet

    path = home / HOME_ENV_FILE
    if not path.is_file():
        return {}
    try:
        return {key: value or "" for key, value in dotenv_values(path, encoding="utf-8").items()}
    except (OSError, UnicodeDecodeError) as exc:
        raise EngineStop(f"The settings file {path} could not be read ({exc}). Fix or remove it.") from exc


def engine_env(home: Path, environ: Mapping[str, str], home_file: Mapping[str, str] | None = None) -> dict[str, str]:
    """Environment overrides for an engine process. Pure: returns a new dict, changes nothing.

    The shell's own variables beat <home>/.env; the hosted-only blanks and the engine's own paths beat both.
    """
    from_file = {key: value for key, value in (home_file or {}).items() if key not in environ}
    blanked = {key: "" for key in HOSTED_ONLY}
    paths = {
        "NIMBOTICS_DB_PATH": str(home / "nimbotics.db"),
        "NIMBOTICS_ARTIFACT_DIR": str(home / "artifacts"),
        "NIMBOTICS_UPLOAD_DIR": str(home / "uploads"),
    }
    # A user who points the engine at their own copy of the models keeps it; otherwise models live under home.
    chosen = environ.get("NIMBOTICS_MENAGERIE_DIR") or from_file.get("NIMBOTICS_MENAGERIE_DIR")
    menagerie = chosen or str(managed_models_dir(home))
    return {**from_file, **blanked, **paths, "NIMBOTICS_MENAGERIE_DIR": menagerie, "NIMBOTICS_MODE": "engine"}


def _use_environment(new: Mapping[str, str]) -> None:
    """Make this process's environment exactly `new`. Must happen before `app.config` is imported."""
    for key in set(os.environ) - set(new):
        del os.environ[key]
    os.environ.update(new)


# ------------------------------------------------------------------------------------------------- home, port, lock


def make_home(home: Path) -> Path:
    """Create home readable only by this user. A folder that already exists is left as it is."""
    if not home.exists():
        home.mkdir(mode=HOME_MODE, parents=True)
        home.chmod(HOME_MODE)
    return home


def claim_port(port: int) -> socket.socket:
    """Bind the engine's port now and hold it, so nothing can take it while the models load. Raises OSError."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    if os.name != "nt":  # on Windows SO_REUSEADDR would let two programs share the port
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        sock.bind((ENGINE_HOST, port))
    except OSError:
        sock.close()
        raise
    return sock


def port_owner(port: int) -> str:
    """'engine' when a Nimbotics engine answers on the port, 'other' when something else does, '' when nothing does."""
    import httpx

    try:
        answer = httpx.get(f"http://{ENGINE_HOST}:{port}/api/health", timeout=HEALTH_TIMEOUT_S)
    except httpx.TransportError:
        return ""
    try:
        return "engine" if answer.json().get("mode") == "engine" else "other"
    except (ValueError, AttributeError):
        return "other"


def _program_on_port(port: int) -> str | None:
    """The listening program's name, where lsof exists (macOS, most Linux). Best effort only."""
    try:
        done = subprocess.run(["lsof", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN", "-Fc"], capture_output=True,
                              text=True, timeout=HEALTH_TIMEOUT_S, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return None
    names = [line[1:] for line in done.stdout.splitlines() if line.startswith("c")]
    return names[0] if names else None


def _busy_port_message(port: int, owner: str) -> str:
    if not owner:
        return (f"Port {port} on this computer is taken, but nothing answers there yet. An engine may still be "
                "starting: wait a minute and try again.")
    program = _program_on_port(port)
    who = f"another program ({program})" if program else "another program"
    busy = f"Port {port} on this computer is in use by {who}, so the engine cannot start."
    if port != ENGINE_PORT:
        return f"{busy} Start the engine on another port with --port {port + 1}."
    # The hosted Lab looks only here (NEXT_PUBLIC_ENGINE_BASE is fixed when the site is built), so another port is a
    # last resort and must say so.
    return (f"{busy} The Lab looks for the engine only on this port, so close that program and start the engine again. "
            f"(--port {port + 1} would start it, but the Lab on the website will not find it there.)")


def check_port(port: int) -> socket.socket | None:
    """The claimed port, or None when an engine already answers there. Raises EngineStop for another program."""
    try:
        return claim_port(port)
    except OSError as exc:
        if exc.errno not in (errno.EADDRINUSE, errno.EACCES, getattr(errno, "WSAEADDRINUSE", errno.EADDRINUSE)):
            raise EngineStop(f"The engine could not use port {port} ({exc}).") from exc
    owner = port_owner(port)
    if owner == "engine":
        return None
    raise EngineStop(_busy_port_message(port, owner))


def acquire_home_lock(home: Path) -> IO[str]:
    """Hold <home>/engine.lock for as long as this engine runs: one engine per home. Raises EngineStop."""
    handle = (home / LOCK_FILE).open("a+", encoding="utf-8")
    try:
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as exc:
        handle.close()
        raise EngineStop(f"Another Nimbotics engine is already using {home}, perhaps on another port. Stop it "
                         "first (Ctrl+C in its window), or give this one its own folder with --home.") from exc
    handle.seek(0)
    handle.truncate()
    handle.write(f"{os.getpid()}\n")
    handle.flush()
    return handle


# ------------------------------------------------------------------------------------------------- OpenGL and models


def _choose_gl(environ: Mapping[str, str]) -> dict[str, str]:
    try:
        choice = choose_gl(environ)
    except GlUnavailable as exc:
        raise EngineStop(str(exc)) from exc
    print(f"OpenGL: {choice.backend}" + (f" ({choice.renderer})" if choice.renderer else ""), flush=True)
    if choice.software:
        print("This computer draws in software, so videos skip shadows and reflections (the physics is the same).",
              flush=True)
    return gl_environment(environ, choice)


class _ProgressPrinter:
    """One line when a model starts downloading and one when it is in place.

    `again` names models whose folder was already there, so a download means it is being repaired, not a first start.
    """

    def __init__(self, again: frozenset[str] | set[str] = frozenset()) -> None:
        self._started: set[str] = set()
        self._again = frozenset(again)

    def __call__(self, model_dir: str, done: int, total: int) -> None:
        # The files' own size, in the site's megabytes; what crosses the network is smaller, as GitHub compresses it.
        megabytes = round(total / BYTES_PER_MB)
        if model_dir not in self._started:
            self._started.add(model_dir)
            when = "again, as its files had changed" if model_dir in self._again else "first start only"
            print(f"Downloading the {model_dir} robot model ({megabytes} MB on disk, {when})...", flush=True)
        if done >= total:
            print(f"  {model_dir}: done", flush=True)


def ensure_default_models() -> list[str]:
    """Make sure the default arms' models are in place, downloading them on first start. Raises EngineStop."""
    from app.services.model_fetch import ModelFetchError, ensure_model
    from app.services.robot_catalog import ROBOTS

    defaults = [d for d in ROBOTS.values() if d.default_fleet and d.source == "menagerie"]
    progress = _ProgressPrinter(again={d.model_dir for d in defaults if d.model_path.is_dir()})
    for decl in defaults:
        try:
            ensure_model(decl.model_dir, decl.model_path.parent, progress=progress)
        except ModelFetchError as exc:
            raise EngineStop(f"The engine needs the {decl.model_dir} robot model and could not get it. {exc}") from exc
    return [d.robot_id for d in defaults]


def refuse_newer_data() -> None:
    """A short message instead of a start-up traceback when <home> holds data from a newer engine."""
    from app.config import DB_PATH
    from app.services.registry import NewerDataError, check_data_version, make_engine

    engine = make_engine(DB_PATH)
    try:
        check_data_version(engine)
    except NewerDataError as exc:
        raise EngineStop(str(exc)) from exc
    finally:
        engine.dispose()


# ------------------------------------------------------------------------------------------------- the Mac app


def watches_stdin(environ: Mapping[str, str]) -> bool:
    """True when the Mac app started this engine: it then stops when the app's end of its stdin closes."""
    return environ.get(LAUNCHER_ENV) == MAC_APP_LAUNCHER


def stop_when_closed(stream: BinaryIO, stop: Callable[[], None]) -> threading.Thread:
    """Call `stop` once `stream` reaches end of file: the app quit, crashed or was killed, so no engine is orphaned."""

    def watch() -> None:
        try:
            while stream.read(STDIN_READ_BYTES):
                pass
        except (OSError, ValueError):
            pass  # a stdin that cannot be read counts as closed
        stop()

    watcher = threading.Thread(target=watch, name="stdin-watch", daemon=True)
    watcher.start()
    return watcher


def _say(text: str) -> None:
    """Print for the terminal or the Mac app, which may already be gone (a closed pipe)."""
    try:
        print(text, flush=True)
    except (OSError, ValueError):
        pass


def _detach_output() -> None:
    """Nobody reads stdout or stderr any more: send them to /dev/null, so no later print fails on the closed pipe."""
    with open(os.devnull, "wb") as null:
        os.dup2(null.fileno(), sys.stdout.fileno())
        os.dup2(null.fileno(), sys.stderr.fileno())


def _interrupt_self() -> None:
    log.info("The Mac app that started the engine is gone; stopping.", extra=FILE_ONLY)
    try:
        _detach_output()
    except (OSError, ValueError):
        pass  # best effort: _say and handle_exit still cope with a closed pipe
    os.kill(os.getpid(), signal.SIGINT)


# ------------------------------------------------------------------------------------------------- serve and check


def ready_message(port: int, home: Path, site: str) -> str:
    """What the engine prints once it answers. Only an engine on ENGINE_PORT can be found by the website's Lab."""
    lab = (f"Open the Lab at {site}/lab." if port == ENGINE_PORT else
           f"The Lab at {site}/lab looks for the engine only on port {ENGINE_PORT}, so it will not find this one.")
    return (f"Nimbotics engine ready at http://{ENGINE_HOST}:{port} (version {engine_version()}).\n"
            f"{lab} Runs and files are kept in {home}.\n"
            "Press Ctrl+C, or close this window, to stop it.")


def _serve(sock: socket.socket, home: Path) -> int:
    import uvicorn

    from app.config import SITE_ORIGIN

    # The object, not "app.main:app": uvicorn resolves a string from the current folder, which may hold another `app`.
    from app.main import app

    ready = ready_message(sock.getsockname()[1], home, SITE_ORIGIN)

    class EngineServer(uvicorn.Server):
        async def startup(self, sockets: list[socket.socket] | None = None) -> None:
            await super().startup(sockets)
            if not self.should_exit:
                print(ready, flush=True)

        def handle_exit(self, sig: int, frame: object) -> None:
            first = not self.should_exit
            super().handle_exit(sig, frame)  # first: a closed terminal or a dead app must never block the stop
            if first:
                _say("Stopping. A run still in progress will be marked as failed the next time the engine starts.")

    config = uvicorn.Config(app, log_config=None, access_log=False, timeout_graceful_shutdown=GRACEFUL_SHUTDOWN_S)
    try:
        EngineServer(config).run(sockets=[sock])
    except SystemExit as exc:
        if exc.code == STARTUP_FAILURE:
            raise EngineStop("The engine could not finish starting.", STARTUP_FAILURE) from exc
        raise
    return EXIT_OK


def _app_root() -> Path:
    """The folder that holds the `app` package, so the check's child imports this very copy."""
    return Path(__file__).resolve().parent.parent


def run_check(home: Path) -> int:
    """GL and models are already done; load one default arm and draw it in a child process (app/engine_check.py)."""
    code = f"import sys; sys.path.insert(0, {str(_app_root())!r}); from app.engine_check import main; sys.exit(main())"
    try:
        done = subprocess.run([sys.executable, "-I", "-c", code], env=dict(os.environ), capture_output=True,
                              text=True, timeout=CHECK_TIMEOUT_S, stdin=subprocess.DEVNULL, cwd=home)
    except subprocess.TimeoutExpired as exc:
        raise EngineStop(f"The engine's self-check did not finish within {CHECK_TIMEOUT_S} s.") from exc
    log.info("Self-check output: %s %s", done.stdout.strip(), done.stderr.strip(), extra=FILE_ONLY)
    if done.returncode != 0:
        reason = done.stderr.strip().splitlines()[-1] if done.stderr.strip() else f"exit code {done.returncode}"
        raise EngineStop(f"The engine's self-check failed: {reason}")
    report = json.loads(done.stdout.strip().splitlines()[-1])
    (home / "logs" / CHECK_REPORT).write_text(json.dumps(report), encoding="utf-8")
    pinned = "the pinned model" if report["pinned"] else "a model that differs from the pinned one"
    print(f"Check passed: {report['robot_id']} ({pinned}, hash {report['model_hash']}) loaded and drawn on a worker "
          "thread.", flush=True)
    return EXIT_OK


def _prepare(home: Path, home_file: Mapping[str, str]) -> None:
    """Environment, OpenGL and default models, in that order, all before `app` reads its settings."""
    env = {**os.environ, **engine_env(home, os.environ, home_file)}
    _use_environment(_choose_gl(env))
    robots = ensure_default_models()
    print(f"Robot models ready: {', '.join(robots)}.", flush=True)


def _start(args: argparse.Namespace, home: Path, home_file: Mapping[str, str]) -> int:
    if args.check:
        _prepare(home, home_file)
        return run_check(home)
    if watches_stdin(os.environ):
        stop_when_closed(sys.stdin.buffer, _interrupt_self)
    sock = check_port(args.port)
    if sock is None:
        print(f"A Nimbotics engine is already running at http://{ENGINE_HOST}:{args.port}. Open the Lab and it "
              "finds it.", flush=True)
        return EXIT_OK
    try:
        lock = acquire_home_lock(home)
        try:
            _prepare(home, home_file)
            refuse_newer_data()
            return _serve(sock, home)
        finally:
            lock.close()
    finally:
        sock.close()


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="nimbotics-engine", description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--port", type=int, default=ENGINE_PORT, help=f"port on {ENGINE_HOST} (default {ENGINE_PORT})")
    parser.add_argument("--home", type=Path, default=None,
                        help="where runs, files and models are kept (default ~/.nimbotics)")
    parser.add_argument("--check", action="store_true",
                        help="check OpenGL and the robot models, draw one robot, then exit (does not start the engine)")
    parser.add_argument("--version", action="store_true", help="print the engine's version and exit")
    return parser


def _report(stop: EngineStop, opened: EngineLog) -> int:
    log.error("Stopped: %s", stop, exc_info=stop.__cause__ is not None, extra=FILE_ONLY)
    print(f"{stop}\nDetails: {opened.path}", flush=True)
    return stop.exit_code


def main(argv: Sequence[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    if args.version:
        print(f"nimbotics-engine {engine_version()} (api {ENGINE_API})")
        return EXIT_OK
    if not LOWEST_PORT <= args.port <= HIGHEST_PORT:
        parser.error(f"--port must be between {LOWEST_PORT} and {HIGHEST_PORT}")
    home = (args.home or default_home(os.environ)).expanduser().resolve()
    try:
        make_home(home)
        home_file = read_home_env(home)
        opened = setup_logging(home, {**home_file, **os.environ}, console=True)
    except EngineStop as stop:
        print(stop, flush=True)
        return stop.exit_code
    except OSError as exc:
        print(f"The engine could not use its folder {home} ({exc}). Check that you may write there, or choose "
              "another with --home.", flush=True)
        return EXIT_FAILED
    try:
        return _start(args, home, home_file)
    except EngineStop as stop:
        return _report(stop, opened)
    except KeyboardInterrupt:
        _say("Stopped.")
        return EXIT_INTERRUPTED
    except Exception as exc:  # noqa: BLE001 - the whole story goes to the log; the terminal gets one line
        log.exception("The engine stopped because of an unexpected error", extra=FILE_ONLY)
        print(f"The engine stopped because of an unexpected error ({type(exc).__name__}: {exc}).\n"
              f"Details: {log_path(home)}", flush=True)
        return EXIT_FAILED
    finally:
        opened.close()


if __name__ == "__main__":
    sys.exit(main())
