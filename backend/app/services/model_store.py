"""Catalog arm models (MuJoCo Menagerie) in the file store, so every robot model lives in the cloud Library.

Each arm is stored under its pinned Menagerie commit, "models/menagerie/<commit>/<model_dir>/...", with a manifest
"models/menagerie/<commit>/<model_dir>.manifest.json" holding the model folder's hash (passports.model_dir_hash).
A machine without the files (a fresh server, a slimmer image) fetches them into a temporary folder, checks the hash
against the manifest and only then moves them into MENAGERIE_DIR; a mismatch is refused, never loaded. Passports
keep their provenance: the same commit and the same model hash as a local checkout.
Without a store everything stays as before: models come from scripts/fetch_models.sh.
An engine (NIMBOTICS_MODE=engine) has no store; it downloads a missing arm from upstream Menagerie instead, checked
against the pinned manifest (services/model_fetch.py, DECISIONS.md D109). A full or library server never does.
"""

from __future__ import annotations

import json
import logging
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

from app.config import MENAGERIE_COMMIT, MODE
from app.modes import parse_mode
from app.services import model_fetch, storage
from app.services.model_hash import compute_dir_hash, model_dir_hash, model_files
from app.services.robot_catalog import ROBOTS, RobotDecl

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class PushResult:
    robot_id: str
    files: int
    skipped: bool


def catalog_prefix(decl: RobotDecl) -> str:
    return storage.safe_key("models", "menagerie", MENAGERIE_COMMIT, decl.model_dir)


def _manifest_key(decl: RobotDecl) -> str:
    return catalog_prefix(decl) + ".manifest.json"


def _stored_manifest(store: storage.ObjectStore, decl: RobotDecl) -> dict | None:
    raw = store.get_bytes(_manifest_key(decl))
    return json.loads(raw) if raw else None


def push_catalog_model(decl: RobotDecl) -> PushResult:
    """Upload one catalog arm's model folder and its manifest; skipped when the bucket already holds this hash."""
    store = storage.get_store()
    if store is None:
        raise RuntimeError("No file store configured: set the NIMBOTICS_S3_* variables first")
    if decl.source != "menagerie" or not decl.scene_path.is_file():
        raise ValueError(f"{decl.robot_id}: no local catalog model at {decl.model_path}")
    digest = model_dir_hash(decl.model_path)
    stored = _stored_manifest(store, decl)
    if stored and stored.get("model_dir_hash") == digest:
        return PushResult(decl.robot_id, int(stored.get("files", 0)), skipped=True)
    files = model_files(decl.model_path)
    for path in files:
        store.put(storage.safe_key(catalog_prefix(decl), path.relative_to(decl.model_path).as_posix()), path)
    manifest = {"robot_id": decl.robot_id, "model_dir": decl.model_dir, "menagerie_commit": MENAGERIE_COMMIT,
                "model_dir_hash": digest, "files": len(files)}
    # The manifest goes last: a reader never sees a hash for a folder that is not fully uploaded.
    store.put_bytes(_manifest_key(decl), json.dumps(manifest, indent=2).encode())
    return PushResult(decl.robot_id, len(files), skipped=False)


def push_catalog_models() -> list[PushResult]:
    """Every catalog arm whose model is on this disk."""
    return [push_catalog_model(d) for d in ROBOTS.values() if d.source == "menagerie" and d.scene_path.is_file()]


def ensure_catalog_model(decl: RobotDecl) -> bool:
    """True when the arm's model is on this disk, fetching and checking it first if needed: from the file store on a
    server, from upstream Menagerie on an engine. Not for the simulation worker when a download may be needed: the
    API routes call it on a thread pool first, so the worker's own call finds the files in place.

    Raises StoreError (ModelFetchError on an engine) when a copy is incomplete or does not match its manifest.
    """
    if decl.source != "menagerie":
        return decl.scene_path.is_file()
    # Two requests for one arm on the thread pool must not both build its folder.
    with model_fetch.model_lock(decl.model_path):
        if parse_mode(MODE) == "engine":
            model_fetch.ensure_model(decl.model_dir, decl.model_path.parent)
            return decl.scene_path.is_file()
        return decl.scene_path.is_file() or _fetch_from_store(decl)


def _fetch_from_store(decl: RobotDecl) -> bool:
    store = storage.get_store()
    manifest = _stored_manifest(store, decl) if store else None
    if manifest is None:
        return False
    decl.model_path.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{decl.model_dir}-", dir=decl.model_path.parent))
    try:
        count = storage.pull_dir(catalog_prefix(decl), staging)
        digest = compute_dir_hash(staging)
        if count != manifest["files"] or digest != manifest["model_dir_hash"]:
            raise storage.StoreError(f"{decl.robot_id}: stored model does not match its manifest "
                                     f"({count} of {manifest['files']} files, hash {digest[:12]})")
        if decl.model_path.exists():
            shutil.rmtree(decl.model_path)  # an incomplete folder without its scene file
        staging.rename(decl.model_path)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    model_dir_hash.cache_clear()  # the path may have been hashed while it was missing
    log.info("Fetched %s from the file store (%d files, Menagerie %s)", decl.robot_id, count, MENAGERIE_COMMIT[:7])
    return True


def ensure_catalog_models(robot_ids: list[str]) -> list[str]:
    """Fetch every listed catalog arm the disk lacks; returns the ids still missing (logged, never fatal here)."""
    missing = []
    for robot_id in robot_ids:
        decl = ROBOTS[robot_id]
        try:
            if not ensure_catalog_model(decl):
                missing.append(robot_id)
        except (storage.StoreError, ValueError):
            log.exception("Could not fetch %s from the file store", robot_id)
            missing.append(robot_id)
    return missing
