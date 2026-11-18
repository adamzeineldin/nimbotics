"""Taking in work an engine shares (DECISIONS.md D107). The Library cannot re-run it, so it checks what it can.

A bundle is a zip: manifest.json ({"run": ..., "capsule": ...}) and files/<name> for the run's files. Nothing the
sender says about who, where or how public is believed: owner, `started_by`, `computed_on` and visibility are set here.
"""

from __future__ import annotations

import json
import logging
import re
import shutil
import uuid
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path, PurePosixPath

from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError

from app.config import REACH_TOLERANCE_M
from app.models.link import ImportResult
from app.models.run import RunRecord
from app.models.skill import ExperienceCapsule
from app.models.user import User
from app.services import storage
from app.services.registry import Registry, run_scene_id
from app.services.robot_catalog import ROBOTS
from app.services.task_families import known_scene

log = logging.getLogger(__name__)

RUN_ID = re.compile(r"run_\d{8}_\d{6}_[0-9a-f]{6}")
SKILL_ID = re.compile(r"skill_[a-z0-9_]{1,80}")
MANIFEST = "manifest.json"
FILES_PREFIX = "files"
MAX_MEMBERS = 200
# The records go into one database row; a real run and skill are well under 100 KB.
MAX_MANIFEST_BYTES = 4 * 2**20
SAME_NUMBER_M = 1e-6


def _is_png(data: bytes) -> bool:
    return data.startswith(b"\x89PNG\r\n\x1a\n")


def _is_mp4(data: bytes) -> bool:
    return data[4:8] == b"ftyp"


# Served from the Library's own address, so nothing a browser could run may get in: type by name and by first bytes.
FILE_CHECKS = {".png": _is_png, ".mp4": _is_mp4}


class ImportRefused(ValueError):
    def __init__(self, status_code: int, detail: str | dict) -> None:
        super().__init__(str(detail))
        self.status_code = status_code
        self.detail = detail


def _bad(message: str) -> ImportRefused:
    return ImportRefused(422, message)


@dataclass(frozen=True)
class Bundle:
    run: RunRecord
    capsule: ExperienceCapsule
    files: dict[str, bytes]


def _member_name(name: str) -> str | None:
    """The file's name for files/<name>, or None for the manifest. Refuses anything else."""
    if name == MANIFEST:
        return None
    path = PurePosixPath(name)
    if ".." in path.parts or path.is_absolute() or len(path.parts) != 2 or path.parts[0] != FILES_PREFIX:
        raise _bad(f"The bundle has a file at an unsafe path: {name!r}")
    if path.suffix.lower() not in FILE_CHECKS or path.name.startswith("."):
        raise _bad(f"The bundle has a file of a type the Library does not take: {path.name!r}")
    return path.name


def _read_members(archive: zipfile.ZipFile, max_unpacked: int) -> tuple[bytes | None, dict[str, bytes]]:
    members = [m for m in archive.infolist() if not m.is_dir()]
    if len(members) > MAX_MEMBERS:
        raise _bad(f"The bundle holds more than {MAX_MEMBERS} files.")
    too_big = ImportRefused(413, f"The bundle unpacks to more than {max_unpacked // 2**20} MB.")
    if sum(m.file_size for m in members) > max_unpacked:
        raise too_big
    manifest, files, total = None, {}, 0
    for member in members:
        if (member.external_attr >> 16) & 0o170000 == 0o120000:
            raise _bad(f"The bundle holds a symbolic link: {member.filename!r}")
        name = _member_name(member.filename)
        with archive.open(member) as src:  # The size a zip declares can lie, so it is counted while reading.
            data = src.read(max_unpacked - total + 1)
        total += len(data)
        if total > max_unpacked:
            raise too_big
        if name is None:
            manifest = data
        elif not FILE_CHECKS[PurePosixPath(name).suffix.lower()](data):
            raise _bad(f"{name} is not a real {PurePosixPath(name).suffix} file.")
        else:
            files[name] = data
    return manifest, files


def read_bundle(data: bytes, max_unpacked: int) -> Bundle:
    try:
        archive = zipfile.ZipFile(BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise _bad("The bundle could not be opened.") from exc
    with archive:
        try:
            manifest, files = _read_members(archive, max_unpacked)
        except (zipfile.BadZipFile, OSError, EOFError, RuntimeError) as exc:
            raise _bad("The bundle could not be read.") from exc
    if manifest is None:
        raise _bad("The bundle has no manifest.")
    if len(manifest) > MAX_MANIFEST_BYTES:
        raise ImportRefused(413, "The run and skill records in the bundle are too large.")
    try:
        parsed = json.loads(manifest)
        return Bundle(RunRecord.model_validate(parsed["run"]), ExperienceCapsule.model_validate(parsed["capsule"]), files)
    except (ValueError, KeyError, TypeError, ValidationError) as exc:
        # ValidationError echoes the input; what the sender sent is not repeated back or logged.
        raise _bad("The run or skill in the bundle is not valid.") from exc


def _strings(value: object) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, list | tuple):
        for item in value:
            yield from _strings(item)


def _check_results(run: RunRecord, capsule: ExperienceCapsule) -> None:
    """Failure stays first-class: only a verified success, by the Library's own tolerance, comes in as a skill."""
    if run.status != "succeeded":
        raise _bad("Only a succeeded run can be shared.")
    if run.run_type not in ("discover", "transfer"):
        raise _bad("Only discover and transfer runs hold a skill.")
    if capsule.status != "verified_in_sim" or not capsule.validation.success:
        raise _bad("The skill is not verified.")
    if capsule.validation.collisions != 0 or run.collision_count not in (0, None):
        raise _bad("A skill with a collision cannot be shared.")
    if capsule.validation.tolerance_m != REACH_TOLERANCE_M or capsule.validation.endpoint_error_m > REACH_TOLERANCE_M:
        raise _bad(f"The skill's endpoint error is outside the {REACH_TOLERANCE_M * 1000:.0f} mm tolerance.")


def _check_agreement(run: RunRecord, capsule: ExperienceCapsule) -> None:
    draft = run.results.get("capsule_draft")
    robot = run.target_robot_id if run.run_type == "transfer" else run.source_robot_id
    disagree = (
        capsule.provenance.get("run_id") != run.run_id
        or capsule.source_robot_id != robot
        or run_scene_id(run) != capsule.task.scene_id
        or not isinstance(draft, dict) or draft.get("skill_id") != capsule.skill_id
        or (run.endpoint_error_m is not None
            and abs(run.endpoint_error_m - capsule.validation.endpoint_error_m) > SAME_NUMBER_M)
    )
    if disagree:
        raise _bad("The run and the skill do not agree with each other.")


def _check_links(run: RunRecord, capsule: ExperienceCapsule) -> None:
    """Every file a page will load is this run's own, stored here: no other run's, and no other website's."""
    own = f"/artifacts/runs/{run.run_id}/"
    if any(not link.startswith(own) or ".." in link for link in run.artifacts.values()):
        raise _bad("A run file link points outside the run's own folder.")
    record = [run.results, run.candidate_summaries, [e.data for e in run.events], capsule.model_dump(mode="json")]
    for text in _strings(record):
        if text.startswith(("http://", "https://")) or (text.startswith("/artifacts/") and not text.startswith(own)):
            raise _bad("The record holds a link to something outside the run's own folder.")


def _check_robot(registry: Registry, run: RunRecord, capsule: ExperienceCapsule) -> None:
    for robot_id in {capsule.source_robot_id, run.source_robot_id, run.target_robot_id} - {None}:
        decl = ROBOTS.get(robot_id)
        if decl is None or decl.source != "menagerie":
            raise ImportRefused(409, "Skills on an uploaded robot cannot be shared from an engine yet.")
    passport = registry.get_passport(capsule.source_robot_id)
    if passport is None:
        raise ImportRefused(409, f"The {ROBOTS[capsule.source_robot_id].short_name} is not in the Library's fleet yet.")
    if passport.model_hash != capsule.source_model_hash:
        raise ImportRefused(409, f"This skill was made on a different model of the {passport.short_name} than the Library's.")


def _check_task(capsule: ExperienceCapsule) -> None:
    if not known_scene(capsule.task.scene_id):
        raise ImportRefused(409, "Skills on a task type you designed cannot be shared from an engine yet.")


def _check_new(registry: Registry, run: RunRecord, capsule: ExperienceCapsule, user: User, artifact_dir: Path) -> None:
    held = registry.get_run(run.run_id) or registry.get_skill(capsule.skill_id)
    if held is None and not (artifact_dir / "runs" / run.run_id).exists():
        return
    if held is not None and held.owner_id == user.user_id:
        raise ImportRefused(409, {"code": "already_shared", "message": "This is already on the Library."})
    raise ImportRefused(409, {"code": "id_taken", "message": "The Library already holds something with this id."})


def _check_ancestors(registry: Registry, run: RunRecord, capsule: ExperienceCapsule, user: User) -> None:
    # A discover run names the skill it made; only what the skill came from must already be here.
    for skill_id in {capsule.parent_skill_id, run.skill_id, *capsule.lineage} - {None, capsule.skill_id}:
        if registry.get_skill(skill_id, viewer=user.user_id) is None:
            raise ImportRefused(409, f"Share the skill it came from first: {skill_id}.")


def check_bundle(registry: Registry, bundle: Bundle, user: User, artifact_dir: Path) -> None:
    run, capsule = bundle.run, bundle.capsule
    if not RUN_ID.fullmatch(run.run_id) or not SKILL_ID.fullmatch(capsule.skill_id):
        raise _bad("The bundle's ids are not valid.")
    _check_results(run, capsule)
    _check_agreement(run, capsule)
    _check_links(run, capsule)
    missing = [name for name in (PurePosixPath(link).name for link in run.artifacts.values())
               if name not in bundle.files]
    if missing:
        raise _bad(f"The bundle is missing files: {', '.join(sorted(missing))}.")
    _check_new(registry, run, capsule, user, artifact_dir)
    _check_task(capsule)
    _check_robot(registry, run, capsule)
    _check_ancestors(registry, run, capsule, user)


def store_bundle(registry: Registry, bundle: Bundle, user: User, artifact_dir: Path, started_by: str | None) -> ImportResult:
    """Files first, in a folder that appears whole; then the records, private, with what only the Library may say."""
    run, capsule = bundle.run, bundle.capsule
    runs_dir = artifact_dir / "runs"
    folder, partial = runs_dir / run.run_id, runs_dir / f".import-{uuid.uuid4().hex}"
    partial.mkdir(parents=True)
    try:
        for name, data in bundle.files.items():
            (partial / name).write_bytes(data)
        partial.rename(folder)
        ours = {"computed_on": "publisher_computer", "visibility": "private", "owner_id": user.user_id, "mine": False,
                "published_by": None, "published_at": None, "verification": None}
        registry.save_run(run.model_copy(update={**ours, "started_by": started_by, "error": None}))
        registry.save_skill(capsule.model_copy(update={**ours, "pulled_from": None, "shared_at": None}))
    except IntegrityError as exc:
        raise ImportRefused(409, {"code": "id_taken", "message": "The Library already holds something with this id."}) from exc
    finally:
        shutil.rmtree(partial, ignore_errors=True)
    _store_files_now(registry, folder, run.run_id, capsule.skill_id)
    return ImportResult(run_id=run.run_id, skill_id=capsule.skill_id)


def _store_files_now(registry: Registry, folder: Path, run_id: str, skill_id: str) -> None:
    """Upload the run's files before answering: a host may stop the server once it has answered, and its disk
    goes with it (Cloud Run). Records come first, so a lost id race can never overwrite another run's files;
    when the store fails they are removed again and the share can simply be retried."""
    try:
        storage.push_dir(folder, storage.safe_key(storage.ARTIFACTS_PREFIX, "runs", run_id))
    except storage.StoreError as exc:
        log.error("Import of run %s refused: its files could not be stored: %s", run_id, exc)
        try:
            registry.delete_skill(skill_id)
            registry.delete_run(run_id)
        except Exception:  # noqa: BLE001 - the engine still gets the 503; the operator gets the leftover ids
            log.exception("Import of run %s: could not remove its records (skill %s); they point at files the "
                          "store does not have and need deleting by hand", run_id, skill_id)
        shutil.rmtree(folder, ignore_errors=True)
        raise ImportRefused(503, {"code": "store_unavailable",
                                  "message": "The Library could not store the run's files just now, so nothing "
                                             "was saved. Try sharing again in a minute."}) from exc
