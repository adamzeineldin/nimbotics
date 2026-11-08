"""Installer audit T7 (the automated half): `curl ... | sh` in a real pseudo-terminal, as a person pastes it.

With a terminal on stdout the installer ends by starting the engine. This waits for the ready line, checks that the
engine answers on its port, then presses Ctrl+C the way a keyboard does (byte 0x03 through the terminal, so the
terminal driver sends SIGINT to the foreground process group) and times the stop. Real downloads.

    python3 -I installer/tests/real_pty.py <test release folder> <new scratch folder>

The by-hand half stays with the owner: pasting the line into Terminal.app to see whether macOS warns.
Prints one JSON object; exit 0 only when every step passed.
"""

from __future__ import annotations

import json
import os
import pty
import select
import signal
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ENGINE_PORT = 17860
CLEAN_PATH = "/usr/bin:/bin:/usr/sbin:/sbin"
INSTALL_TIMEOUT_S = 900.0
STOP_LIMIT_S = 3.0
STOP_WAIT_S = 15.0
READY = b"Nimbotics engine ready at"
CTRL_C = b"\x03"
READY_NEVER = b"\x00\x00 never printed"


def read_until(fd: int, needle: bytes, timeout_s: float, seen: bytearray) -> bool:
    """Collect output into `seen` until `needle` appears, the child closes the terminal, or time runs out."""
    deadline = time.monotonic() + timeout_s
    while needle not in seen:
        left = deadline - time.monotonic()
        if left <= 0:
            return False
        ready, _, _ = select.select([fd], [], [], min(left, 1.0))
        if not ready:
            continue
        try:
            chunk = os.read(fd, 65536)
        except OSError:  # EIO: every process holding the terminal has gone
            return needle in seen
        if not chunk:
            return needle in seen
        seen.extend(chunk)
    return True


def health() -> dict | None:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{ENGINE_PORT}/api/health", timeout=5) as answer:
            return json.loads(answer.read())
    except OSError:
        return None


def listening(port: int) -> bool:
    """True while any process listens on the port (lsof sees every program, not only one that answers HTTP)."""
    done = subprocess.run(["/usr/sbin/lsof", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN"], capture_output=True, check=False)
    return done.returncode == 0


def wait_exit(pid: int, fd: int, timeout_s: float, seen: bytearray) -> int | None:
    """The child's exit code, reading its output meanwhile so a full terminal buffer never holds it up."""
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        done, status = os.waitpid(pid, os.WNOHANG)
        if done:
            return os.waitstatus_to_exitcode(status)
        read_until(fd, READY_NEVER, 0.05, seen)
    return None


def main() -> int:
    release, work = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    home = work / "home"
    home.mkdir(parents=True, exist_ok=False)
    if health() is not None or listening(ENGINE_PORT):
        print(json.dumps({"passed": False, "reason": f"something already answers on port {ENGINE_PORT}"}))
        return 1
    command = f"curl --proto '=https,file' -fsSL 'file://{release}/install.sh' | sh"
    env = {"HOME": str(home), "PATH": CLEAN_PATH, "TERM": "xterm-256color"}
    started = time.monotonic()
    pid, fd = pty.fork()
    if pid == 0:  # the child: a login-like shell in the new terminal, as Terminal.app would run the pasted line
        os.chdir(home)
        os.execve("/bin/sh", ["/bin/sh", "-c", command], env)
    seen = bytearray()
    report: dict = {"command": command}
    ready = read_until(fd, READY, INSTALL_TIMEOUT_S, seen)
    report["ready_after_s"] = round(time.monotonic() - started, 1)
    answer = health() if ready else None
    report["health"] = answer and {"mode": answer.get("mode"), "engine": answer.get("engine")}
    stop_started = time.monotonic()
    os.write(fd, CTRL_C)
    code = wait_exit(pid, fd, STOP_WAIT_S, seen)
    report["stop_s"] = round(time.monotonic() - stop_started, 2)
    read_until(fd, READY_NEVER, 0.5, seen)  # whatever is left in the terminal
    if code is None:
        os.kill(pid, signal.SIGKILL)
        code = wait_exit(pid, fd, STOP_WAIT_S, seen)
        report["killed"] = True
    os.close(fd)
    text = seen.decode("utf-8", "replace")
    (work / "terminal.txt").write_text(text, encoding="utf-8")
    report["exit_code"] = code
    report["after_stop_health"] = health()
    report["after_stop_listening"] = listening(ENGINE_PORT)
    checks = {
        "ready line": ready,
        "engine answered": bool(answer) and answer.get("mode") == "engine",
        "Stopping printed": "Stopping." in text,
        "no traceback": "Traceback" not in text,
        f"stopped within {STOP_LIMIT_S:.0f} s": report["stop_s"] <= STOP_LIMIT_S and not report.get("killed"),
        # uvicorn raises the caught SIGINT again once its shutdown is done, so a terminal's Ctrl+C ends in the shell's
        # usual 130 ("Stopped."); a signal sent to a background engine, where SIGINT starts ignored, ends in 0.
        "clean exit (0, or 130 after a finished shutdown)": code == 0 or (
            code == 130 and "Application shutdown complete." in text and text.rstrip().endswith("Stopped.")),
        "port free after": report["after_stop_health"] is None and not report["after_stop_listening"],
    }
    report["checks"] = checks
    report["passed"] = all(checks.values())
    print(json.dumps(report, sort_keys=True))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
