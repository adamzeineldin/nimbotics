"""Run install.sh and uninstall.sh in tests: fake tools on PATH, a fake uv and Python, and a fake running engine."""

from __future__ import annotations

import io
import json
import shutil
import stat
import subprocess
import tarfile
import threading
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from conftest import INSTALLER_DIR, LOCK_NAME, render, sha256

SHELLS = [shell for shell in ("/bin/sh", "/bin/dash") if Path(shell).exists()]
FAKE_UV_DIR = "uv-fake"
SYSTEM_PATH = "/usr/bin:/bin:/usr/sbin:/sbin"
# A fake uv: `venv <path>` makes a venv whose python is the fake below and prints what uv 0.13.6 prints when it cannot
# patch a macOS Python's install name; `pip` and `python` log and succeed. Every call logs its PATH.
FAKE_UV = """#!/bin/sh
echo "uv $*" >> "$FAKE_LOG"
env | grep -E '^(UV_[A-Z_]*|VIRTUAL_ENV|PYTHONPATH|TMPDIR)=' | sed 's/^/env /' | sort >> "$FAKE_LOG"
echo "path $1 $PATH" >> "$FAKE_LOG"
case "$1" in
    venv) for a in "$@"; do v=$a; done; /bin/mkdir -p "$v/bin"; /bin/cp "$FAKE_PYTHON" "$v/bin/python"
        echo "Creating virtual environment at: $v"
        echo "warning: Failed to patch the install name of the dynamic library for $v. This may cause issues" \
            "when building Python native extensions." >&2 ;;
    pip) mkdir -p "$UV_CACHE_DIR/wheels"; [ -z "${FAKE_PIP_SLEEP:-}" ] || sleep "$FAKE_PIP_SLEEP"
        exit "${FAKE_PIP_EXIT:-0}" ;;
esac
"""
# A fake Python: logs its arguments and NIMBOTICS_HOME; `--check` exits with FAKE_CHECK_EXIT, the installer's
# "does this install still start" probe (`-I -c 'import app...'`) exits with FAKE_IMPORT_EXIT, and its engine.lock
# probe (`-I -c`) answers FAKE_HOME_LOCK (free unless a test says busy).
FAKE_PYTHON = """#!/bin/sh
echo "python $* home=${NIMBOTICS_HOME:-}" >> "$FAKE_LOG"
case "$*" in *"import app"*) exit "${FAKE_IMPORT_EXIT:-0}" ;; esac
case "$1 $2" in "-I -c") echo "${FAKE_HOME_LOCK:-free}"; exit 0 ;; esac
case "$*" in *--check*) exit "${FAKE_CHECK_EXIT:-0}" ;; esac
"""


def executable(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return path


def fake_uv_tarball(folder: Path) -> tuple[Path, str]:
    """A uv release tarball laid out like Astral's (<asset name>/uv), and its sha256."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        data = FAKE_UV.encode()
        info = tarfile.TarInfo(f"{FAKE_UV_DIR}/uv")
        info.size, info.mode = len(data), 0o755
        tar.addfile(info, io.BytesIO(data))
    path = folder / f"{FAKE_UV_DIR}.tar.gz"
    path.write_bytes(buffer.getvalue())
    return path, sha256(path.read_bytes())


class Rig:
    """One fake world: a home folder, a fake release on file://, a fake uv, and a log of what ran."""

    def __init__(self, root: Path, shell: str = "/bin/sh", lock_sha: str | None = None) -> None:
        self.root, self.shell = root, shell
        self.home = root / "Jane O'Doe home"
        self.release = root / "release"
        self.bin = root / "fakebin"
        self.log = root / "log.txt"
        for folder in (self.home, self.release, self.bin):
            folder.mkdir(parents=True, exist_ok=True)
        (self.release / LOCK_NAME).write_text("fake lock\n", encoding="utf-8")
        real_lock_sha = sha256((self.release / LOCK_NAME).read_bytes())
        self.uv_tarball, self.uv_sha = fake_uv_tarball(self.release)
        self.fake_python = executable(root / "fake-python", FAKE_PYTHON)
        self.port = 9  # nothing answers on the discard port
        self.lock_sha = lock_sha or real_lock_sha

    @property
    def nimbotics(self) -> Path:
        return self.home / ".nimbotics"

    def library(self, name: str) -> Path:
        """The script with its placeholders filled for file://, minus its one top-level command."""
        source = INSTALLER_DIR / (f"{name}.in" if name.startswith("install.") else name)
        text = render(source.read_text(encoding="utf-8"), base=f"file://{self.release}", lock_sha=self.lock_sha,
                      proto="=https,file")
        lines = text.rstrip("\n").splitlines()
        path = self.root / f"lib-{name}"
        path.write_text("\n".join(lines[:-1]) + "\n", encoding="utf-8")
        return path

    def overrides(self) -> str:
        """Replace the platform step (run right after nb_pins) with the fake uv and the test's port.

        Everything else is the real script.
        """
        return (f"nb_platform() {{ nb_uv_asset={FAKE_UV_DIR}.tar.gz; nb_uv_dir={FAKE_UV_DIR}; "
                f"nb_uv_sha={self.uv_sha}; nb_uv_base='file://{self.release}'; nb_uv_fallback=''; "
                f"nb_port={self.port}; }}")

    def env(self, extra: Mapping[str, str] | None = None) -> dict[str, str]:
        return {"HOME": str(self.home), "PATH": f"{self.bin}:{SYSTEM_PATH}", "FAKE_LOG": str(self.log),
                "FAKE_PYTHON": str(self.fake_python), "LC_ALL": "C", **(extra or {})}

    def run(self, name: str, snippet: str, extra: Mapping[str, str] | None = None) -> subprocess.CompletedProcess:
        lib = self.library(name)
        return subprocess.run([self.shell, "-c", f'. "$0"; {snippet}', str(lib)], env=self.env(extra),
                              capture_output=True, text=True, timeout=120, cwd=self.root)

    def install(self, *args: str, extra: Mapping[str, str] | None = None) -> subprocess.CompletedProcess:
        quoted = " ".join(f"'{a}'" for a in args)
        return self.run("install.sh", f"{self.overrides()}; nb_main {quoted}", extra)

    def logged(self) -> str:
        return self.log.read_text(encoding="utf-8") if self.log.exists() else ""

    def fake_tool(self, name: str, text: str) -> Path:
        return executable(self.bin / name, text)

    def fake_user(self, uid: int, name: str = "someone") -> Path:
        """`id` answers as another user (uid 0 is root), as under sudo; every file here stays the test user's."""
        return self.fake_tool("id", f'#!/bin/sh\ncase "$1" in -u) echo {uid} ;; -un) echo {name} ;; '
                                    f'*) /usr/bin/id "$@" ;; esac\n')

    def install_lock(self, pid: int) -> Path:
        """The folder a running install holds in its home (nb_take_lock), naming the process that holds it."""
        lock = self.nimbotics / ".install-lock"
        lock.mkdir(parents=True)
        (lock / "pid").write_text(f"{pid}\n", encoding="utf-8")
        return lock

    def launcher(self) -> Path:
        return self.nimbotics / "bin" / "nimbotics-engine"

    def versions(self) -> list[str]:
        folder = self.nimbotics / "engine" / "versions"
        return sorted(p.name for p in folder.iterdir()) if folder.exists() else []

    def make_previous_install(self, version: str = "0.0.9") -> Path:
        """A finished older install whose launcher must survive any failed update."""
        venv = self.nimbotics / "engine" / "versions" / version
        (venv / "bin").mkdir(parents=True)
        shutil.copy(self.fake_python, venv / "bin" / "python")
        (venv / ".complete").write_text("", encoding="utf-8")
        (self.nimbotics / "engine" / ".nimbotics-engine").write_text("", encoding="utf-8")
        old_uv = self.nimbotics / "engine" / "uv" / "0.0.1"
        old_uv.mkdir(parents=True)
        (old_uv / "uv").write_text("", encoding="utf-8")
        launcher = self.launcher()
        launcher.parent.mkdir(parents=True, exist_ok=True)
        executable(launcher, f"#!/bin/sh\nexec '{venv}/bin/python' -I -m app.engine_cli \"$@\"\n")
        return launcher


@contextmanager
def fake_engine(mode: str = "engine") -> Iterator[int]:
    """A server on 127.0.0.1 that answers /api/health like an engine (or like something else)."""
    body = json.dumps({"status": "ok", "mode": mode}, separators=(",", ":")).encode()

    class Health(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802 - the http.server name
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args: object) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Health)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server.server_address[1]
    finally:
        server.shutdown()
        server.server_close()


def tree(folder: Path) -> list[str]:
    return sorted(str(p.relative_to(folder)) for p in folder.rglob("*")) if folder.exists() else []
