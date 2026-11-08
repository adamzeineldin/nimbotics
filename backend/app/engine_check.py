"""The last part of `nimbotics-engine --check`, run in a child process (D110): load a default arm and draw it.

engine_cli has already chosen the OpenGL backend and fetched the default models; this proves the two work together
the way a run uses them: the model loads, and a FrameRecorder draws a non-black frame on a worker thread. A crash or
hang here ends this child, never the parent, which turns it into a plain message.

Prints one JSON line on success. Exits 1 with one line on stderr on a failure it can explain.
"""

from __future__ import annotations

import json
import sys
from concurrent.futures import ThreadPoolExecutor

from app.services.model_fetch import ModelFetchError, load_manifest
from app.services.model_hash import compute_dir_hash
from app.services.render import FrameRecorder, RenderUnavailable
from app.services.robot_adapter import RobotAdapter
from app.services.robot_catalog import ROBOTS, RobotDecl
from app.services.scene import build_model

WORKER_NAME = "nimbotics-sim"


def first_default_arm() -> RobotDecl:
    return next(d for d in ROBOTS.values() if d.default_fleet and d.source == "menagerie")


def _draw(decl: RobotDecl) -> int:
    adapter = RobotAdapter(decl, build_model(decl))
    with FrameRecorder(adapter.model) as recorder:
        return int(recorder.capture(adapter.new_data()).max())


def check() -> dict:
    """Raises RenderUnavailable, FileNotFoundError or ModelFetchError with text a person can act on."""
    decl = first_default_arm()
    pinned = load_manifest().models[decl.model_dir].model_dir_hash
    found = compute_dir_hash(decl.model_path)
    with ThreadPoolExecutor(max_workers=1, thread_name_prefix=WORKER_NAME) as pool:
        brightest = pool.submit(_draw, decl).result()
    if brightest == 0:
        raise RenderUnavailable("OpenGL started but drew an all-black picture of the robot.")
    return {"robot_id": decl.robot_id, "model_hash": found[:16], "pinned": found == pinned, "brightest": brightest}


def main() -> int:
    try:
        print(json.dumps(check()))
    except (RenderUnavailable, FileNotFoundError, ModelFetchError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
