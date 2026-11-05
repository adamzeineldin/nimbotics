"""Re-running skills that engines shared, to see whether they hold up (DECISIONS.md D108).

Only a skill's choices are trusted: its robot, layout seed and route. The layout, placement and waypoints are made again
here and must match what the skill stored; the motion is solved again here and run in physics; then every claim is
compared with what was measured. A made-up number has to survive our own simulation.

MuJoCo is not promised to be bit-identical across computers, hence the margins. Whatever cannot be compared fairly is
inconclusive rather than refuted, because a refutation takes someone's work out of the public Library.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from typing import Literal

import httpx
import mujoco
import numpy as np
from pydantic import ValidationError

from app.models.skill import ExperienceCapsule, Placement, TaskSpec
from app.services.candidate_search import physics_rollout, prepare
from app.services.capsules import MAX_TRACE_POINTS
from app.services.jobs import SimulationWorker
from app.services.librarian.check import path_length
from app.services.model_store import ensure_catalog_model
from app.services.passports import model_dir_hash
from app.services.robot_catalog import ROBOTS, RobotDecl
from app.services.route_planner import evaluate_candidate, generate_candidates
from app.services.task_families import family_of, known_scene
from app.services.task_scene import base_to_task, default_placement, generate_task

log = logging.getLogger(__name__)

ENDPOINT_MARGIN_M = 1e-3  # The same margin a run uses to say its final execution reproduces its rollout.
CLEARANCE_MARGIN_M = 1e-3
TIME_MARGIN_S = 0.1
PATH_LENGTH_MARGIN = 0.02
TRACE_MARGIN_M = 5e-3
SAME_GEOMETRY_M = 1e-6
# capsules.py stores about MAX_TRACE_POINTS; anything far beyond it is not a trace this code wrote.
MAX_CLAIMED_TRACE = 4 * MAX_TRACE_POINTS

Status = Literal["verified", "refuted", "inconclusive"]


@dataclass(frozen=True)
class Outcome:
    status: Status
    reason: str
    measured: dict[str, float] = field(default_factory=dict)


def _refuted(reason: str, measured: dict[str, float] | None = None) -> Outcome:
    return Outcome("refuted", reason, measured or {})


def _inconclusive(reason: str) -> Outcome:
    return Outcome("inconclusive", reason)


def simulator_name() -> str:
    return f"MuJoCo {mujoco.__version__}"


def _within(claim: float, measured: float, margin: float) -> bool:
    """False for NaN and infinity too: `abs(nan - x) > margin` is False, so that test would wave them through."""
    return math.isfinite(claim) and abs(claim - measured) <= margin


def _mm(value: float) -> str:
    return f"{value * 1000:.1f} mm"


def _why_not_comparable(capsule: ExperienceCapsule, decl: RobotDecl | None) -> str | None:
    if decl is None or decl.source != "menagerie":
        return "It is on an uploaded robot, whose model the verifier does not have."
    if not known_scene(capsule.task.scene_id):
        return "Its task type is not on this computer."
    made_with = capsule.environment.get("simulator")
    if made_with != simulator_name():
        return f"It was made with {made_with}, and this computer has {simulator_name()}."
    if not ensure_catalog_model(decl):
        return f"The {decl.short_name}'s model files are not on this computer."
    if model_dir_hash(decl.model_path) != capsule.source_model_hash:
        return f"It was made on a different model of the {decl.short_name} than this computer has."
    return None


def _same_numbers(claimed: object, fresh: object) -> bool:
    """Equal within SAME_GEOMETRY_M, never exactly: generated floats differ in their last bits between computers."""
    a, b = np.asarray(claimed, dtype=float), np.asarray(fresh, dtype=float)
    return a.shape == b.shape and bool(np.allclose(a, b, atol=SAME_GEOMETRY_M, rtol=0.0))


def _layout_numbers(task: TaskSpec) -> list[tuple[float, ...]]:
    return [task.start, task.target, *(v for o in task.obstacles for v in (o.center, o.half_size))]


def _same_layout(claimed: TaskSpec, fresh: TaskSpec) -> bool:
    return ((claimed.scene_id, claimed.seed, [o.name for o in claimed.obstacles])
            == (fresh.scene_id, fresh.seed, [o.name for o in fresh.obstacles])
            and _same_numbers(_layout_numbers(claimed), _layout_numbers(fresh)))


def _same_placement(claimed: Placement, fresh: Placement) -> bool:
    return ((claimed.mount is None) == (fresh.mount is None)
            and _same_numbers(claimed.translation, fresh.translation)
            and _same_numbers(claimed.yaw_rad, fresh.yaw_rad)
            and (claimed.mount is None or _same_numbers(claimed.mount, fresh.mount)))


def _claims_problem(capsule: ExperienceCapsule, summary_clearance: float | None, res, phys: dict, placement) -> tuple[str | None, dict]:
    """Compare what the skill says with what was measured; returns (problem, measured numbers)."""
    trace = [base_to_task(p, placement) for p in res.ee_trace]
    stride = max(1, len(trace) // MAX_TRACE_POINTS)
    thinned = [*trace[::stride], trace[-1]] if trace else []
    claims = capsule.validation
    measured = {
        "endpoint_error_m": float(phys["endpoint_error_m"]),
        "min_clearance_m": float(summary_clearance or 0.0),
        "simulated_seconds": float(res.simulated_seconds),
        "path_length_m": path_length(thinned),
        "collisions": float(len(res.collisions)),
    }
    if not _within(claims.endpoint_error_m, measured["endpoint_error_m"], ENDPOINT_MARGIN_M):
        return f"The endpoint error was {_mm(measured['endpoint_error_m'])}, not {_mm(claims.endpoint_error_m)}.", measured
    if not _within(claims.min_clearance_m, measured["min_clearance_m"], CLEARANCE_MARGIN_M):
        return f"The closest clearance was {_mm(measured['min_clearance_m'])}, not {_mm(claims.min_clearance_m)}.", measured
    if not _within(claims.simulated_seconds, measured["simulated_seconds"], TIME_MARGIN_S):
        return f"The execution time was {measured['simulated_seconds']:.2f} s, not {claims.simulated_seconds:.2f} s.", measured
    claimed_trace = capsule.executed_trace_task_frame
    if len(claimed_trace) < 2 or len(claimed_trace) > MAX_CLAIMED_TRACE:
        return "The skill does not hold a usable traced path.", measured
    claimed_length = path_length(claimed_trace)
    if not _within(claimed_length, measured["path_length_m"], PATH_LENGTH_MARGIN * measured["path_length_m"]):
        return f"The hand's path was {measured['path_length_m']:.3f} m long, not {claimed_length:.3f} m.", measured
    dense = np.asarray(trace)
    for point in claimed_trace:
        nearest = float(np.min(np.linalg.norm(dense - np.asarray(point, dtype=float), axis=1)))
        if not nearest <= TRACE_MARGIN_M:
            return f"The traced path strays {_mm(nearest)} from where the hand really went.", measured
    return None, measured


def verify_capsule(capsule: ExperienceCapsule) -> Outcome:
    """Worker thread only: this builds and steps MuJoCo models."""
    decl = ROBOTS.get(capsule.source_robot_id)
    reason = _why_not_comparable(capsule, decl)
    if reason:
        return _inconclusive(reason)

    task = generate_task(capsule.task.seed, family_of(capsule.task.scene_id))
    if not _same_layout(capsule.task, task):
        return _refuted(f"Its layout is not the one seed {capsule.task.seed} makes for this task type.")
    placement = default_placement(decl.robot_id)
    if not _same_placement(capsule.placement, placement):
        return _refuted(f"The {decl.short_name} is placed differently from where this task puts it.")

    strategy = capsule.strategy
    candidate = next((c for c in generate_candidates(task) if c.route_class == strategy.route_class
                      and math.isclose(c.clearance_m, strategy.clearance_m, abs_tol=1e-9)), None)
    if candidate is None:
        return _refuted(f"{strategy.route_class} at {strategy.clearance_m} m is not a route the planner makes.")
    if not _same_numbers(capsule.waypoints_task_frame, candidate.waypoints_task):
        return _refuted("Its stored route is not the one its named strategy makes on this layout.")

    setup = prepare(decl, task, placement, task.seed)
    if setup is None:
        return _refuted("Its start pose cannot be reached without a collision.")
    planned = evaluate_candidate(setup.adapter, candidate, placement, setup.q_start)
    if planned.joint_path is None:
        return _refuted(f"The route does not work on this robot: {planned.summary.reason}.")
    res, phys = physics_rollout(setup.adapter, setup.q_start, planned.joint_path, setup.target_base)
    problem, measured = _claims_problem(capsule, planned.summary.min_clearance_m, res, phys, placement)
    failed = [name.replace("_", " ") for name, ok in phys["checks"].items() if not ok]
    if failed:
        return _refuted(f"The re-run failed its physics checks: {', '.join(failed)}.", measured)
    if problem:
        return _refuted(problem, measured)
    return Outcome("verified", "Re-run in physics: it passed every check and matched what it claimed.", measured)


# ---------------------------------------------------------------- the queue
def pending(skills: list[ExperienceCapsule]) -> list[ExperienceCapsule]:
    """Engine work with no verdict yet, oldest first. It is read from the public list, so it never sees private work."""
    return sorted((s for s in skills if s.computed_on == "publisher_computer" and s.verification is None),
                  key=lambda s: s.created_at)


@dataclass(frozen=True)
class Summary:
    verified: int = 0
    refuted: int = 0
    inconclusive: int = 0
    failed: int = 0


def _public_skills(client: httpx.Client) -> list[ExperienceCapsule]:
    answer = client.get("/api/skills")
    answer.raise_for_status()
    skills = []
    for item in answer.json():
        try:
            skills.append(ExperienceCapsule.model_validate(item))
        except ValidationError:
            log.warning("A skill's record could not be read: %s", item.get("skill_id", "?"))
    return skills


def verify_pending(client: httpx.Client, key: str, worker: SimulationWorker, limit: int) -> Summary:
    """Re-run up to `limit` waiting skills. Only a verdict is posted; inconclusive skills stay waiting."""
    counts = {"verified": 0, "refuted": 0, "inconclusive": 0, "failed": 0}
    for capsule in pending(_public_skills(client))[:limit]:
        try:
            outcome = worker.submit(verify_capsule, capsule).result()
        except Exception:  # noqa: BLE001 - one skill that cannot be run must not stop the queue, or count against it
            log.exception("Could not re-run %s", capsule.skill_id)
            outcome = _inconclusive("It could not be re-run on this computer.")
        log.info("%s: %s. %s", capsule.skill_id, outcome.status, outcome.reason)
        if outcome.status == "inconclusive":
            counts["inconclusive"] += 1
            continue
        posted = client.post("/api/verifications", json={
            "skill_id": capsule.skill_id, "status": outcome.status, "reason": outcome.reason,
            "simulator": simulator_name(), "measured": outcome.measured,
        }, headers={"authorization": f"Bearer {key}"})
        if posted.status_code == 201:
            counts[outcome.status] += 1
        else:
            log.error("The Library refused the verdict on %s: %d", capsule.skill_id, posted.status_code)
            counts["failed"] += 1
    return Summary(**counts)
