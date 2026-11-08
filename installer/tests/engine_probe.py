"""Proves an installed engine works end to end: health, pinned model hashes, and one real discover run with a video.

Standard library only, so it runs with the installed engine's own Python (`<venv>/bin/python -I`), in a container
as well as on this Mac. It starts nothing: point it at an engine that is already running.

    python -I engine_probe.py --port 17860 --home ~/.nimbotics --pinned backend/tests/pinned_models.py

Prints one JSON object and exits 0 only when every check passed. A run that fails is reported with its own error;
nothing here turns a failure into a pass (CLAUDE.md: failure is a first-class state).
"""

from __future__ import annotations

import argparse
import json
import re
import struct
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HOST = "127.0.0.1"
DEFAULT_ARMS = {"panda_01": "franka_emika_panda", "ur5e_01": "universal_robots_ur5e"}
TERMINAL = {"succeeded", "failed"}
POLL_S = 2.0
REQUEST_TIMEOUT_S = 30.0
MIN_VIDEO_BYTES = 10_000
MIN_FRAMES = 10
PINNED_LINE = re.compile(r'^\s*"([a-z0-9_]+)":\s*"([0-9a-f]{64})",\s*$')


class ProbeFailed(Exception):
    pass


def read_pinned(path: Path) -> dict[str, str]:
    """model_dir -> hash from backend/tests/pinned_models.py, read as text so nothing from the repo is imported."""
    lines = path.read_text(encoding="utf-8").splitlines()
    pinned = dict(m.groups() for line in lines if (m := PINNED_LINE.match(line)))
    if not pinned:
        raise ProbeFailed(f"no pinned hashes found in {path}")
    return pinned


def call(port: int, method: str, path: str, body: dict | None = None) -> tuple[int, bytes]:
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(f"http://{HOST}:{port}{path}", data=data, method=method,
                                     headers={"Content-Type": "application/json"} if data else {})
    try:
        with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_S) as answer:
            return answer.status, answer.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


def get_json(port: int, path: str) -> dict:
    code, raw = call(port, "GET", path)
    if code != 200:
        raise ProbeFailed(f"GET {path} answered {code}: {raw[:300]!r}")
    return json.loads(raw)


def wait_health(port: int, timeout_s: float) -> dict:
    deadline = time.monotonic() + timeout_s
    while True:
        try:
            return get_json(port, "/api/health")
        except (OSError, ProbeFailed):
            if time.monotonic() > deadline:
                raise ProbeFailed(f"no engine answered on port {port} within {timeout_s:.0f} s") from None
            time.sleep(POLL_S)


def check_hashes(port: int, pinned: dict[str, str]) -> dict[str, str]:
    found = {}
    for robot_id, model_dir in DEFAULT_ARMS.items():
        passport = get_json(port, f"/api/robots/{robot_id}")
        found[robot_id] = passport.get("model_hash", "")
        if found[robot_id] != pinned[model_dir]:
            raise ProbeFailed(f"{robot_id} model_hash {found[robot_id]} differs from the pinned {pinned[model_dir]}")
    return found


def mp4_boxes(data: bytes) -> dict[str, int]:
    """Top-level ISO BMFF boxes and their sizes; raises ProbeFailed when the structure does not add up."""
    if data[4:8] != b"ftyp":
        raise ProbeFailed(f"the video does not start with an ftyp box (first bytes {data[:12]!r})")
    boxes, offset = {}, 0
    while offset < len(data):
        if offset + 8 > len(data):
            raise ProbeFailed("the video ends inside a box header")
        size, kind = struct.unpack(">I4s", data[offset:offset + 8])
        if size == 1:
            size = struct.unpack(">Q", data[offset + 8:offset + 16])[0]
        if size < 8 or offset + size > len(data):
            raise ProbeFailed(f"the video has a broken {kind!r} box")
        boxes[kind.decode("latin-1")] = size
        offset += size
    for needed in ("ftyp", "moov", "mdat"):
        if needed not in boxes:
            raise ProbeFailed(f"the video has no {needed} box")
    return boxes


def count_frames(path: Path) -> int | None:
    """Frames decoded by the engine's own ffmpeg (imageio-ffmpeg), or None when it is not importable."""
    try:
        import imageio_ffmpeg
    except ImportError:
        return None
    frames, _seconds = imageio_ffmpeg.count_frames_and_secs(str(path))
    return frames


def check_video(port: int, home: Path, run: dict) -> dict:
    url = run.get("artifacts", {}).get("video")
    if not url:
        raise ProbeFailed(f"the run has no video artifact: {run.get('artifacts')}")
    code, data = call(port, "GET", url)
    if code != 200 or len(data) < MIN_VIDEO_BYTES:
        raise ProbeFailed(f"GET {url} answered {code} with {len(data)} bytes")
    boxes = mp4_boxes(data)
    on_disk = home / "artifacts" / url.removeprefix("/artifacts/")
    if not on_disk.is_file() or on_disk.read_bytes() != data:
        raise ProbeFailed(f"the served video is not the file {on_disk}")
    frames = count_frames(on_disk)
    if frames is not None and frames < MIN_FRAMES:
        raise ProbeFailed(f"the video decodes to only {frames} frames")
    return {"url": url, "bytes": len(data), "mdat_bytes": boxes["mdat"], "frames": frames, "file": str(on_disk)}


def discover(port: int, robot_id: str, seed: int, timeout_s: float) -> dict:
    code, raw = call(port, "POST", "/api/runs/discover", {"robot_id": robot_id, "scene_seed": seed})
    if code != 202:
        raise ProbeFailed(f"POST /api/runs/discover answered {code}: {raw[:300]!r}")
    run_id = json.loads(raw)["run_id"]
    deadline = time.monotonic() + timeout_s
    while True:
        run = get_json(port, f"/api/runs/{run_id}")
        if run["status"] in TERMINAL:
            return run
        if time.monotonic() > deadline:
            raise ProbeFailed(f"run {run_id} was still {run['status']} after {timeout_s:.0f} s")
        time.sleep(POLL_S)


def probe(args: argparse.Namespace) -> dict:
    report: dict = {"port": args.port}
    health = wait_health(args.port, args.wait)
    report["health"] = {key: health.get(key) for key in ("mode", "engine", "capabilities")}
    if health.get("mode") != "engine":
        raise ProbeFailed(f"port {args.port} answers, but not as an engine: {health}")
    report["model_hash"] = check_hashes(args.port, read_pinned(args.pinned))
    if args.no_run:
        return report
    started = time.monotonic()
    run = discover(args.port, args.robot, args.seed, args.run_timeout)
    report["run"] = {"run_id": run["run_id"], "status": run["status"], "error": run.get("error"),
                     "seconds": round(time.monotonic() - started, 1)}
    if run["status"] != "succeeded":
        raise ProbeFailed(f"run {run['run_id']} {run['status']}: {run.get('error')}")
    report["video"] = check_video(args.port, args.home, run)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=17860)
    parser.add_argument("--home", type=Path, required=True)
    parser.add_argument("--pinned", type=Path, required=True, help="backend/tests/pinned_models.py")
    parser.add_argument("--robot", default="panda_01")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--wait", type=float, default=120.0, help="seconds to wait for the engine to answer")
    parser.add_argument("--run-timeout", type=float, default=900.0)
    parser.add_argument("--no-run", action="store_true", help="health and hashes only")
    args = parser.parse_args()
    report: dict = {}
    try:
        report = probe(args)
        report["passed"] = True
    except (ProbeFailed, OSError, ValueError, KeyError) as exc:
        report = {**report, "passed": False, "reason": f"{type(exc).__name__}: {exc}"}
    print(json.dumps(report, sort_keys=True), flush=True)
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
