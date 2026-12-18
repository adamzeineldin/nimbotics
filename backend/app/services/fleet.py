"""Passport lifecycle: compute, render a snapshot, cache in the registry.

Functions here touch MuJoCo and must run on the simulation worker thread.
"""

from __future__ import annotations

import logging
import shutil
from pathlib import Path

import mujoco
import numpy as np

from app.config import ARTIFACT_DIR, RENDER_HEIGHT, RENDER_WIDTH
from app.models.robot import (
    PASSPORT_SCHEMA_VERSION,
    CapabilityEvidence,
    RobotPassport,
    RobotSummary,
    StoredModel,
)
from app.models.robot_profile import RobotProfile
from app.models.skill import ExperienceCapsule
from app.services.jobs import SimulationWorker
from app.services.passports import build_passport, model_dir_hash
from app.services.registry import EVERYONE, Registry, Viewer, utcnow
from app.services.render import CameraView, FrameRecorder
from app.models.sharing import can_see, initial_visibility
from app.services import model_store, robot_profile, storage, uploads
from app.services.robot_adapter import RobotAdapter
from app.services.scene import build_model
from app.services.simulation import execute_path
from app.services.robot_catalog import ROBOTS, RobotDecl, get_robot_decl

log = logging.getLogger(__name__)

RobotAccess = dict[str, tuple[str | None, str]]


def snapshot_path(robot_id: str) -> Path:
    return ARTIFACT_DIR / "snapshots" / f"{robot_id}.png"


def snapshot_url(robot_id: str) -> str:
    return f"/artifacts/snapshots/{robot_id}.png"


def compute_passport(
    worker: SimulationWorker, registry: Registry, robot_id: str, seed: int = 0, profile: RobotProfile | None = None
) -> RobotPassport:
    """profile: the whole uploaded robot, read before its arm was prepared (upload_robot). A later recompute keeps
    the stored one, because the prepared model no longer holds the parts that were held still."""
    decl = get_robot_decl(robot_id)
    adapter = worker.base_adapter(robot_id)
    passport = build_passport(decl, adapter, seed=seed, profile=profile or _kept_profile(registry, decl))
    data = adapter.new_data()
    with FrameRecorder(adapter.model) as rec:
        rec.save_png(rec.capture(data), snapshot_path(robot_id))
    storage.push_artifact_later(snapshot_path(robot_id))
    log.info("Passport computed for %s in %.2fs", robot_id, passport.compute_seconds)
    return registry.save_passport(passport)


def _kept_profile(registry: Registry, decl: RobotDecl) -> RobotProfile | None:
    """An uploaded arm's stored profile of its original model, if it has one."""
    if decl.source != "upload":
        return None
    stored = registry.get_passport(decl.robot_id)
    kept = stored.profile if stored is not None else None
    return kept if kept is not None and kept.read_from == "original_model" else None


def fleet_ids(registry: Registry, viewer: Viewer = EVERYONE) -> list[str]:
    """Arms in the fleet, in catalog order: the default fleet plus any added since, limited to what viewer sees."""
    added = registry.added_robot_ids()
    access = registry.robot_access()
    return [rid for rid, d in ROBOTS.items()
            if (d.default_fleet or rid in added) and robot_visible(access, rid, viewer)]


def robot_visible(access: RobotAccess, robot_id: str, viewer: Viewer) -> bool:
    """Catalog arms are public; an uploaded arm follows its row (registry.robot_access)."""
    if viewer is EVERYONE or robot_id not in access:
        return True
    owner, visibility = access[robot_id]
    return can_see(owner, visibility, viewer)


def ensure_passports(worker: SimulationWorker, registry: Registry) -> list[RobotPassport]:
    """Recompute any fleet passport that is missing, stale (model hash) or on an old schema.

    An arm whose model files are gone is skipped and logged, so one lost folder cannot stop a server starting.
    """
    result = []
    for robot_id in fleet_ids(registry):
        decl = ROBOTS[robot_id]
        if not decl.scene_path.is_file():
            log.warning("Skipped %s: its model file %s is missing", robot_id, decl.scene_path)
            continue
        cached = registry.get_passport(robot_id)
        fresh = (
            cached is not None
            and cached.schema_version == PASSPORT_SCHEMA_VERSION
            and cached.model_hash == model_dir_hash(decl.model_path)
            and snapshot_path(robot_id).exists()
        )
        result.append(cached if fresh else compute_passport(worker, registry, robot_id))
    return result


def add_robot(worker: SimulationWorker, registry: Registry, robot_id: str, added_by: str | None) -> RobotPassport:
    """Compute the arm's passport from its model, then list it in the fleet. Worker thread only.

    A catalog arm whose files are not on this computer is fetched first (services/model_store.py). The API routes do
    that on a thread pool before calling this, so a download never holds up the worker.
    """
    decl = get_robot_decl(robot_id)
    try:
        if not model_store.ensure_catalog_model(decl):
            raise ValueError("its model files are not on this server")
    except storage.StoreError as exc:
        raise ValueError(str(exc)) from exc
    passport = registry.get_passport(robot_id)
    if passport is None or passport.model_hash != model_dir_hash(decl.model_path) \
            or passport.schema_version != PASSPORT_SCHEMA_VERSION:
        passport = compute_passport(worker, registry, robot_id)
    registry.add_to_fleet(robot_id, added_by)
    return passport


def summarize(passport: RobotPassport, access: RobotAccess | None = None, viewer: Viewer = None,
              publishers: dict | None = None) -> RobotSummary:
    """The fleet card. With access (registry.robot_access) it says the arm's visibility and whether viewer owns it;
    with publishers (registry.robot_publishers), who made an uploaded arm public and when."""
    decl = ROBOTS.get(passport.robot_id)
    owner, visibility = (access or {}).get(passport.robot_id, (None, "public"))
    published_by, published_at = (publishers or {}).get(passport.robot_id, (None, None))
    return RobotSummary(
        visibility=visibility,
        mine=owner is not None and owner == viewer,
        published_by=published_by,
        published_at=published_at,
        maker=decl.maker if decl else "",
        controller=decl.controller.kind if decl and decl.controller else None,
        robot_id=passport.robot_id,
        display_name=passport.display_name,
        short_name=passport.short_name,
        dof=passport.dof,
        model_source=passport.model_source,
        model_hash=passport.model_hash,
        tool_type=passport.tool_type,
        max_reach_m=passport.workspace.max_reach_m,
        fallback_model=passport.fallback_model,
        snapshot_url=snapshot_url(passport.robot_id),
        created_at=passport.created_at,
        instruments=list(passport.profile.instruments) if passport.profile is not None else [],
    )


def with_skill_evidence(passport: RobotPassport, skills: list[ExperienceCapsule]) -> RobotPassport:
    """Copy of the passport whose reach capability reflects published, verified skills."""
    own = [s for s in skills if s.source_robot_id == passport.robot_id and s.validation.success]
    if not own:
        return passport
    reach = CapabilityEvidence(
        task_type="obstacle_aware_reach",
        status="verified_in_sim",
        provenance="measured",
        evidence={
            "verified_skills": len(own),
            "skill_ids": ", ".join(s.skill_id for s in own[:5]),
            "best_endpoint_error_m": min(s.validation.endpoint_error_m for s in own),
            "scenes": ", ".join(sorted({s.task.scene_id for s in own})),
        },
        note="Verified in MuJoCo on the listed scenes only; not a general guarantee.",
    )
    caps = [c for c in passport.capabilities if c.task_type != "obstacle_aware_reach"]
    return passport.model_copy(update={"capabilities": [*caps, reach]})


def upload_robot(worker: SimulationWorker, registry: Registry, filename: str, data: bytes, name: str,
                 tool_hint: str | None, uploaded_by: str | None,
                 owner_id: str | None = None) -> tuple[RobotPassport, list[str]]:
    """Turn an uploaded model into a fleet arm (services/uploads.py). Worker thread only.

    Any failure removes the files and leaves the fleet unchanged; UploadError says what to fix.
    """
    robot_id, folder = uploads.new_upload_folder(data, name)
    try:
        notes = uploads.unpack(filename, data, folder)
        uploads.check_xml(folder)
        model_file = uploads.find_model(folder)
        if model_file.suffix.lower() == ".urdf":
            uploads.flatten_meshes(model_file.parent)
        # Read the whole robot first: preparing the arm removes the wheels, motors and sensors it holds still.
        model = uploads.load_model(model_file)
        profile = robot_profile.describe(model, source_file=model_file)
        # A limb the robot stands on is not its arm. The uploader can still name one (tool_hint) to run it as an arm.
        if tool_hint is None and robot_profile.stands_on_all(model, profile, uploads.arm_ends(model)):
            raise uploads.NoArmFound(
                f"No arm of {uploads.MIN_DOF} to {uploads.MAX_DOF} joints was found: every limb that long is a leg "
                "the robot stands on. You can keep it as a model only.")
        norm, decl, drift = _normalized_decl(robot_id, name, model_file, tool_hint, uploaded_by, replace_servos=False)
        if drift > uploads.HOLD_DRIFT_LIMIT_M and not any("Added" in n and "servos" in n for n in norm.notes):
            norm, decl, drift = _normalized_decl(robot_id, name, model_file, tool_hint, uploaded_by, replace_servos=True)
        if drift > uploads.HOLD_DRIFT_LIMIT_M:
            raise uploads.UploadError(f"The arm cannot hold its home pose in physics (it moves {drift * 1000:.0f} mm "
                                      "in one second). Check its masses, joint damping and actuators.")
        uploads.register(decl)
        passport = compute_passport(worker, registry, robot_id, profile=profile)
        decl = uploads.with_task_distance(decl, passport.workspace.max_reach_m)
        uploads.register(decl)
        # The files go to the file store before the robot is recorded, so a recorded robot is never fileless.
        storage.push_upload(robot_id)
        registry.save_uploaded_robot(robot_id, uploads.decl_to_json(decl), owner_id, initial_visibility(owner_id))
        registry.add_to_fleet(robot_id, uploaded_by)
        log.info("Uploaded robot %s registered (%d joints)", robot_id, passport.dof)
        where = "its mount" if decl.mount else "the base"
        return passport, [*norm.notes, f"Task placed {decl.task_distance_m:.2f} m in front of {where} "
                          f"(half its measured reach of {passport.workspace.max_reach_m:.2f} m).", *notes]
    except Exception:
        uploads.unregister(robot_id)
        worker.forget(robot_id)
        shutil.rmtree(folder, ignore_errors=True)
        raise


def store_model(worker: SimulationWorker, registry: Registry, filename: str, data: bytes, name: str,
                uploaded_by: str | None, owner_id: str | None = None) -> StoredModel:
    """Keep an upload as a model only: checked like any upload, stored with a picture, never run. Worker thread only."""
    robot_id, folder = uploads.new_upload_folder(data, name, stored_models=len(registry.stored_models()))
    try:
        notes = uploads.unpack(filename, data, folder)
        uploads.check_xml(folder)
        model_file = uploads.find_model(folder)
        if model_file.suffix.lower() == ".urdf":
            uploads.flatten_meshes(model_file.parent)
        profile = robot_profile.describe(uploads.load_model(model_file), source_file=model_file)
        model, described = uploads.describe_model(model_file, folder)
        _whole_robot_snapshot(model, snapshot_path(robot_id))
        stored = StoredModel(robot_id=robot_id, name=name, joints=uploads.moving_joints(model), bodies=model.nbody - 1,
                             notes=[*described, *notes], profile=profile,
                             snapshot_url=snapshot_url(robot_id), created_at=utcnow(),
                             uploaded_by=uploaded_by, model_hash=model_dir_hash(folder))
        storage.push_upload(robot_id)
        storage.push_artifact_later(snapshot_path(robot_id))
        registry.save_uploaded_robot(robot_id, stored.model_dump_json(exclude={"visibility", "mine"}), owner_id,
                                     initial_visibility(owner_id), kind="model_only")
        log.info("Stored model-only upload %s (%d joints)", robot_id, stored.joints)
        return stored.model_copy(update={"visibility": initial_visibility(owner_id), "mine": owner_id is not None})
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        snapshot_path(robot_id).unlink(missing_ok=True)
        raise


def stored_models(registry: Registry, viewer: Viewer) -> list[StoredModel]:
    return [StoredModel.model_validate_json(row.facts_json).model_copy(update={
                "visibility": row.visibility, "mine": row.owner_id is not None and row.owner_id == viewer,
                "published_by": row.published_by, "published_at": row.published_at})
            for row in registry.stored_models(viewer)]


def _whole_robot_snapshot(model: mujoco.MjModel, path: Path) -> None:
    """A picture of the whole robot at its home pose (or its model pose), framed from the model's own extent."""
    model.vis.global_.offwidth = max(model.vis.global_.offwidth, RENDER_WIDTH)
    model.vis.global_.offheight = max(model.vis.global_.offheight, RENDER_HEIGHT)
    data = mujoco.MjData(model)
    key = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_KEY, "home")
    if key >= 0:
        mujoco.mj_resetDataKeyframe(model, data, key)
    mujoco.mj_forward(model, data)
    view = CameraView(lookat=tuple(float(v) for v in model.stat.center),
                      distance=float(max(1.0, 2.4 * model.stat.extent)), azimuth=145.0, elevation=-18.0)
    with FrameRecorder(model, view) as rec:
        rec.save_png(rec.capture(data), path)


def _normalized_decl(robot_id: str, name: str, model_file: Path, tool_hint: str | None, uploaded_by: str | None,
                     replace_servos: bool) -> tuple[uploads.Normalized, RobotDecl, float]:
    norm = uploads.normalize(model_file, model_file.parent, tool_hint, replace_servos=replace_servos)
    decl = uploads.make_decl(robot_id, name, model_file.parent, norm, uploaded_by)
    try:
        adapter = RobotAdapter(decl, build_model(decl))
    except ValueError as exc:
        raise uploads.UploadError(f"Nimbotics could not drive this arm: {exc}") from exc
    return norm, decl, hold_drift(adapter)


def hold_drift(adapter: RobotAdapter, seconds: float = 1.0) -> float:
    """How far the tool moves when the servos hold the home pose (gravity-compensated) for `seconds`."""
    data = adapter.new_data()
    start = adapter.fk(data).copy()
    home = adapter.home_q()
    res = execute_path(adapter, data, [home, home], max_settle_seconds=seconds)
    return float(np.linalg.norm(np.array(res.final_ee_pos) - start))
