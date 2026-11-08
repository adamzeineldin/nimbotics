"""Single simulation worker thread + run bookkeeping.

MuJoCo models, data and OpenGL contexts are only touched on the worker
thread, so concurrent HTTP requests never share simulator state.
"""

from __future__ import annotations

import asyncio
import logging
import threading
import time
import uuid
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any, TypeVar

import mujoco

from app.models.run import TERMINAL_STATUSES, RunEvent, RunRecord, RunStatus, RunType
from app.models.sharing import initial_visibility
from app.services import storage
from app.services.live import LIVE
from app.services.registry import Registry, utcnow
from app.services.render import FrameSink, RenderUnavailable
from app.services.robot_adapter import RobotAdapter
from app.services.robot_catalog import get_robot_decl
from app.services.scene import build_model

log = logging.getLogger(__name__)
T = TypeVar("T")
# A run still in progress when its engine stopped (Ctrl+C, a closed window, a kill) is failed at the next start (D110).
INTERRUPTED_MESSAGE = "The engine stopped before this run finished"
UNFINISHED_PAGE = 200


class SimulationWorker:
    def __init__(self) -> None:
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="nimbotics-sim")
        self._adapters: dict[str, RobotAdapter] = {}
        self._pending = 0
        self._lock = threading.Lock()

    @property
    def pending(self) -> int:
        """Jobs queued or running on the worker thread."""
        return self._pending

    def submit(self, fn: Callable[..., T], *args: Any) -> Future[T]:
        with self._lock:
            self._pending += 1
        future = self._pool.submit(fn, *args)
        future.add_done_callback(self._done)
        return future

    def _done(self, _: Future) -> None:
        with self._lock:
            self._pending -= 1

    async def call(self, fn: Callable[..., T], *args: Any) -> T:
        return await asyncio.wrap_future(self.submit(fn, *args))

    def base_adapter(self, robot_id: str) -> RobotAdapter:
        """Robot-only adapter, cached. Call only on the worker thread."""
        if robot_id not in self._adapters:
            decl = get_robot_decl(robot_id)
            self._adapters[robot_id] = RobotAdapter(decl, build_model(decl))
        return self._adapters[robot_id]

    def forget(self, robot_id: str) -> None:
        """Drop a cached adapter (an upload that failed or was replaced)."""
        self._adapters.pop(robot_id, None)

    def shutdown(self) -> None:
        self._pool.shutdown(wait=True, cancel_futures=True)


class RunContext:
    """Writes typed progress events for one run to the registry."""

    def __init__(self, registry: Registry, run_id: str) -> None:
        self.registry = registry
        self.run_id = run_id
        self._t0 = time.perf_counter()
        # Runs just before the terminal event is written: (success, changes) -> changes. Lets a caller save a skill
        # or a verdict with the run, so anyone waiting for "done" sees it.
        self.before_finish: Callable[[bool, dict[str, Any]], dict[str, Any]] | None = None

    def event(self, status: RunStatus, message: str, **data: Any) -> RunRecord:
        log.info("[%s] %s: %s", self.run_id, status, message)
        return self.registry.append_event(
            self.run_id, RunEvent(at=utcnow(), status=status, message=message, data=data)
        )

    def live(self, label: str) -> FrameSink:
        """FrameRecorder callback that shows its frames in this run's live view under `label`."""
        return LIVE.sink(self.run_id, label)

    def update(self, **changes: Any) -> RunRecord:
        """Persist field changes (new record) without adding an event."""
        current = self.registry.get_run(self.run_id)
        return self.registry.save_run(current.model_copy(update=changes))

    def finish(self, success: bool, message: str, **changes: Any) -> RunRecord:
        status: RunStatus = "succeeded" if success else "failed"
        if self.before_finish is not None:
            try:
                changes = self.before_finish(success, changes)
            except Exception:  # noqa: BLE001 - the run still finishes honestly; the hook's work is missing
                log.exception("Run %s: finishing hook failed", self.run_id)
        return self.registry.append_event(
            self.run_id,
            RunEvent(at=utcnow(), status=status, message=message),
            finished_at=utcnow(),
            wall_clock_seconds=time.perf_counter() - self._t0,
            **changes,
        )


def new_run_id() -> str:
    return f"run_{utcnow():%Y%m%d_%H%M%S}_{uuid.uuid4().hex[:6]}"


def create_run(
    registry: Registry,
    run_type: RunType,
    task_seed: int,
    planner: str,
    source_robot_id: str | None = None,
    target_robot_id: str | None = None,
    skill_id: str | None = None,
    started_by: str | None = None,
    owner_id: str | None = None,
) -> RunRecord:
    """A queued run. With an owner (a signed-in user) it starts private to them (models/sharing.py)."""
    now = utcnow()
    return registry.save_run(
        RunRecord(
            run_id=new_run_id(),
            run_type=run_type,
            status="queued",
            source_robot_id=source_robot_id,
            target_robot_id=target_robot_id,
            skill_id=skill_id,
            started_by=started_by,
            owner_id=owner_id,
            visibility=initial_visibility(owner_id),
            task_seed=task_seed,
            planner=planner,
            simulator=f"MuJoCo {mujoco.__version__}",
            created_at=now,
            events=[RunEvent(at=now, status="queued", message="Run queued")],
        )
    )


def run_guarded(
    registry: Registry, run_id: str, body: Callable[[RunContext], RunRecord]
) -> RunRecord:
    """Execute a run body on the worker; any exception becomes an honest failed run."""
    ctx = RunContext(registry, run_id)
    registry.save_run(registry.get_run(run_id).model_copy(update={"started_at": utcnow()}))
    try:
        return body(ctx)
    except RenderUnavailable as exc:
        # Not a physics result: the Lab words this as the computer's problem, not the robot's (describe.ts).
        log.error("Run %s could not record video: %s", run_id, exc)
        return ctx.finish(False, "Run stopped: the video could not be recorded on this computer", error=str(exc))
    except Exception as exc:  # noqa: BLE001 - recorded on the run, then surfaced via API
        log.exception("Run %s crashed", run_id)
        return ctx.finish(False, f"Run crashed: {type(exc).__name__}", error=str(exc))
    finally:
        LIVE.clear(run_id)
        storage.push_run_files_later(run_id)


def _unfinished_run_ids(registry: Registry) -> list[str]:
    ids: list[str] = []
    while page := registry.list_runs(exclude_statuses=TERMINAL_STATUSES, limit=UNFINISHED_PAGE, offset=len(ids)):
        ids.extend(run.run_id for run in page)
    return ids


def fail_interrupted_runs(registry: Registry) -> list[str]:
    """Mark every run that never finished as failed, with INTERRUPTED_MESSAGE. Returns their ids.

    Only an engine calls this, at start and before any new run, and only one engine uses a home (engine_cli's lock),
    so nothing listed can still be running. A failed run never creates a skill.
    """
    ids = _unfinished_run_ids(registry)
    for run_id in ids:
        now = utcnow()
        registry.append_event(run_id, RunEvent(at=now, status="failed", message=INTERRUPTED_MESSAGE),
                              finished_at=now, error=INTERRUPTED_MESSAGE)
    return ids
