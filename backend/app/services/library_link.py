"""An engine's side of the Library (DECISIONS.md D107): its token, copying public work, sharing its own.

Only what a page or the planner reads is copied. Numbers about robots come from this computer: a catalog arm a pulled
skill needs joins the fleet here and gets its passport computed from the model here, never copied.
"""

from __future__ import annotations

import hashlib
import io
import json
import logging
import os
import secrets
import zipfile
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

import httpx
from pydantic import ValidationError

from app.models.link import PullResult, ShareResult, SkippedSkill
from app.models.run import RunRecord
from app.models.skill import ExperienceCapsule
from app.services.imports import FILE_CHECKS, FILES_PREFIX, MANIFEST
from app.services.registry import Registry, utcnow
from app.services.robot_catalog import ROBOTS
from app.services.task_families import known_scene

log = logging.getLogger(__name__)

LOCAL_HOSTS = ("localhost", "127.0.0.1")
CONNECT_TIMEOUT_S = 10.0
TRANSFER_TIMEOUT_S = 120.0
USER_AGENT = "nimbotics-engine"
ARTIFACT_LINK = "/artifacts/"


class LinkError(RuntimeError):
    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def check_library_url(url: str) -> str:
    """The token travels to this address, so it must be encrypted or stay on this computer."""
    parts = urlsplit(url.rstrip("/"))
    if parts.scheme == "https" and parts.hostname:
        return url.rstrip("/")
    if parts.scheme == "http" and parts.hostname in LOCAL_HOSTS:
        return url.rstrip("/")
    raise ValueError(f"NIMBOTICS_LIBRARY_URL must be https, or http on this computer; got {url!r}")


def new_client(url: str) -> httpx.Client:
    return httpx.Client(base_url=check_library_url(url), headers={"user-agent": USER_AGENT},
                        timeout=httpx.Timeout(TRANSFER_TIMEOUT_S, connect=CONNECT_TIMEOUT_S))


def library_url(client: httpx.Client) -> str:
    return str(client.base_url).rstrip("/")


def _unreachable(client: httpx.Client) -> LinkError:
    return LinkError(502, f"Could not reach the Library at {library_url(client)}.")


def _message(response: httpx.Response) -> str:
    """The Library's own words for a refusal (a string, or {"code", "message"})."""
    try:
        detail = response.json().get("detail")
    except ValueError:
        detail = None
    if isinstance(detail, dict):
        detail = detail.get("message")
    return detail if isinstance(detail, str) else f"The Library answered {response.status_code}."


def _bearer(token: str) -> dict[str, str]:
    return {"authorization": f"Bearer {token}"}


# ---------------------------------------------------------------- the token
@dataclass(frozen=True)
class Connection:
    token: str
    user_name: str


class TokenStore:
    """One JSON file only this user can read. No endpoint ever returns the token."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def load(self) -> Connection | None:
        try:
            saved = json.loads(self.path.read_text(encoding="utf-8"))
            return Connection(token=saved["token"], user_name=saved["user_name"])
        except FileNotFoundError:
            return None
        except (OSError, ValueError, KeyError, TypeError):
            log.warning("The saved Library connection could not be read; connect again.")
            return None

    def save(self, connection: Connection) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        partial = self.path.with_suffix(".tmp")
        partial.unlink(missing_ok=True)
        descriptor = os.open(partial, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as out:
            json.dump({"token": connection.token, "user_name": connection.user_name}, out)
        partial.replace(self.path)

    def forget(self) -> None:
        self.path.unlink(missing_ok=True)


def connect(store: TokenStore, client: httpx.Client, token: str) -> Connection:
    """Keep the token only after the Library says whose it is."""
    try:
        answer = client.get("/api/tokens/me", headers=_bearer(token))
    except httpx.HTTPError as exc:
        raise _unreachable(client) from exc
    if answer.status_code != 200:
        raise LinkError(400, "The Library did not accept this token.")
    connection = Connection(token=token, user_name=answer.json()["name"])
    store.save(connection)
    return connection


# ---------------------------------------------------------------- pairing through the browser (D125)
@dataclass(frozen=True)
class PendingPairing:
    """A pairing this engine started. The verifier never leaves the engine except to claim the token."""

    pairing_id: str
    verifier: str
    code: str
    expires_at: str

    def page(self, client: httpx.Client) -> str:
        return f"{library_url(client)}/connect?pairing={self.pairing_id}"


def start_pairing(client: httpx.Client) -> PendingPairing:
    verifier = secrets.token_urlsafe(32)
    challenge = hashlib.sha256(verifier.encode()).hexdigest()
    try:
        answer = client.post("/api/pairings", json={"challenge": challenge})
    except httpx.HTTPError as exc:
        raise _unreachable(client) from exc
    if answer.status_code == 404:
        raise LinkError(502, "This Library cannot connect the app yet. Try again after it is updated.")
    if answer.status_code != 201:
        raise LinkError(502 if answer.status_code >= 500 else answer.status_code, _message(answer))
    body = answer.json()
    return PendingPairing(pairing_id=body["pairing_id"], verifier=verifier, code=body["code"],
                          expires_at=body["expires_at"])


def claim_pairing(store: TokenStore, client: httpx.Client, pairing: PendingPairing) -> Connection | None:
    """The connection once the person has approved; None while they have not. LinkError 410 when it has ended."""
    try:
        answer = client.post(f"/api/pairings/{pairing.pairing_id}/claim", json={"verifier": pairing.verifier})
    except httpx.HTTPError as exc:
        raise _unreachable(client) from exc
    if answer.status_code == 202:
        return None
    if answer.status_code in (403, 404):
        raise LinkError(410, _message(answer))
    if answer.status_code != 200:
        raise LinkError(502, _message(answer))
    return connect(store, client, answer.json()["token"])


# ---------------------------------------------------------------- pulling
def pull_links_absolute(record: object, base: str) -> object:
    """A copy of record with every "/artifacts/..." string pointing at the Library, so no file has to be copied."""
    if isinstance(record, str):
        return f"{base}{record}" if record.startswith(ARTIFACT_LINK) else record
    if isinstance(record, dict):
        return {key: pull_links_absolute(value, base) for key, value in record.items()}
    if isinstance(record, list):
        return [pull_links_absolute(value, base) for value in record]
    return record


@dataclass(frozen=True)
class PullPlan:
    """What the Library offers that this engine lacks, oldest first so parents come before children."""

    found: tuple[tuple[ExperienceCapsule, RunRecord], ...]
    skipped: tuple[SkippedSkill, ...]
    offered: Mapping[str, ExperienceCapsule]

    @property
    def robots(self) -> frozenset[str]:
        return frozenset(c.source_robot_id for c, _ in self.found)


def _why_not_usable(capsule: ExperienceCapsule) -> str | None:
    decl = ROBOTS.get(capsule.source_robot_id)
    if decl is None or decl.source != "menagerie":
        return "It is on an uploaded robot, and uploaded robots are not copied to this computer yet."
    if not known_scene(capsule.task.scene_id):
        return "Its task type is not on this computer."
    if capsule.verification and capsule.verification.status == "refuted":
        return "The Library re-ran it and it did not hold up."
    return None


CLOUD_SKILLS = "/api/cloud/skills"
CLOUD_RUNS = "/api/cloud/runs"
OLD_SKILLS = "/api/skills"
OLD_RUNS = "/api/runs"


@dataclass(frozen=True)
class _Feed:
    """Where this Library serves skills to engines: its cloud feed (D117), or the public list on an older Library."""

    skills: str
    runs: str
    headers: dict[str, str]


def _offered(client: httpx.Client, token: str | None) -> tuple[_Feed, list]:
    headers = _bearer(token) if token else {}
    feeds = (_Feed(CLOUD_SKILLS, CLOUD_RUNS, headers), _Feed(OLD_SKILLS, OLD_RUNS, {}))
    for feed in feeds:
        try:
            answer = client.get(feed.skills, headers=feed.headers)
        except httpx.HTTPError as exc:
            raise _unreachable(client) from exc
        if answer.status_code == 404 and feed.skills == CLOUD_SKILLS:
            continue  # A Library from before D117 has no cloud feed; its public list is free.
        if answer.status_code in (401, 402):
            # 401: no account on the request, or a revoked token; 402: no live subscription. The Library says which.
            raise LinkError(answer.status_code, _message(answer))
        try:
            answer.raise_for_status()
            return feed, answer.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise _unreachable(client) from exc
    raise _unreachable(client)


def plan_pull(registry: Registry, client: httpx.Client, token: str | None = None) -> PullPlan:
    """`token` is this computer's connection, when it has one; a Library that charges for its feed needs it."""
    feed, offered = _offered(client, token)
    found, skipped = [], []
    capsules = []
    for item in offered:
        try:
            capsules.append(ExperienceCapsule.model_validate(item))
        except ValidationError:
            skipped.append(SkippedSkill(skill_id=str(item.get("skill_id", "?")), reason="Its record could not be read."))
    for capsule in sorted(capsules, key=lambda c: c.created_at):
        if registry.get_skill(capsule.skill_id) is not None:
            continue
        reason = _why_not_usable(capsule)
        run = None if reason else _fetch_run(client, capsule, feed)
        if reason is None and run is None:
            reason = "Its run could not be read."
        if reason:
            skipped.append(SkippedSkill(skill_id=capsule.skill_id, reason=reason))
        else:
            found.append((capsule, run))
    return PullPlan(tuple(found), tuple(skipped), {c.skill_id: c for c in capsules})


def _fetch_run(client: httpx.Client, capsule: ExperienceCapsule, feed: _Feed) -> RunRecord | None:
    try:
        answer = client.get(f"{feed.runs}/{capsule.provenance.get('run_id')}", headers=feed.headers)
        return RunRecord.model_validate(answer.json()) if answer.status_code == 200 else None
    except (httpx.HTTPError, ValueError, ValidationError):
        return None


def _sync_copies(registry: Registry, offered: Mapping[str, ExperienceCapsule], url: str) -> int:
    """Copies follow the Library: a new verdict is taken over, and what it no longer offers publicly goes. Returns how
    many went. This computer's own work is never touched, and neither is anything built on a removed copy."""
    removed = 0
    for local in registry.list_skills():
        if local.pulled_from != url:
            continue
        run_id = str(local.provenance.get("run_id"))
        fresh = offered.get(local.skill_id)
        if fresh is None:
            registry.delete_skill(local.skill_id)
            registry.delete_run(run_id)
            removed += 1
        elif fresh.verification != local.verification:
            registry.update_skill(local.model_copy(update={"verification": fresh.verification}))
            run = registry.get_run(run_id)
            if run is not None:
                registry.save_run(run.model_copy(update={"verification": fresh.verification}))
    return removed


def apply_pull(registry: Registry, plan: PullPlan, url: str, robots_added: list[str]) -> PullResult:
    """Save what can be used here. A skill made on another version of an arm's model is reported, not copied."""
    removed = _sync_copies(registry, plan.offered, url)
    skills, runs, skipped = 0, 0, list(plan.skipped)
    for capsule, run in plan.found:
        passport = registry.get_passport(capsule.source_robot_id)
        if passport is None:
            skipped.append(SkippedSkill(skill_id=capsule.skill_id, reason="Its robot could not be loaded on this computer."))
            continue
        if passport.model_hash != capsule.source_model_hash:
            skipped.append(SkippedSkill(skill_id=capsule.skill_id, reason="It was made on a different model of its robot."))
            continue
        if registry.get_run(run.run_id) is None:
            copied = RunRecord.model_validate(pull_links_absolute(run.model_dump(mode="json", exclude={"mine"}), url))
            registry.save_run(copied.model_copy(update={"owner_id": None, "visibility": "public"}))
            runs += 1
        registry.save_skill(capsule.model_copy(update={"owner_id": None, "visibility": "public", "mine": False,
                                                       "pulled_from": url, "shared_at": None}))
        skills += 1
    return PullResult(library_url=url, skills_added=skills, skills_removed=removed, runs_added=runs,
                      robots_added=robots_added, skipped=skipped)


# ---------------------------------------------------------------- sharing
def for_library(run: RunRecord) -> RunRecord:
    """The run as the Library gets it: only links to files it takes (pictures and video).

    A run's recording (services/recording.py) keeps its numbers and manifest on the engine; the summary in the
    run's results and the camera clips still go.
    """
    kept = {name: link for name, link in run.artifacts.items() if PurePosixPath(link).suffix.lower() in FILE_CHECKS}
    return run.model_copy(update={"artifacts": kept})


def make_bundle(run: RunRecord, capsule: ExperienceCapsule, artifact_dir: Path) -> bytes:
    """The zip services/imports.py takes. Owner ids never leave: they are excluded from the records' JSON."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as archive:
        manifest = {"run": for_library(run).model_dump(mode="json", exclude={"mine"}),
                    "capsule": capsule.model_dump(mode="json", exclude={"mine"})}
        archive.writestr(MANIFEST, json.dumps(manifest))
        folder = artifact_dir / "runs" / run.run_id
        for path in sorted(folder.iterdir()) if folder.is_dir() else []:
            if path.is_file() and path.suffix.lower() in FILE_CHECKS:
                archive.write(path, f"{FILES_PREFIX}/{path.name}")
    return out.getvalue()


def _send(registry: Registry, client: httpx.Client, token: str, capsule: ExperienceCapsule, artifact_dir: Path) -> bool:
    """True when this request stored it, False when the Library already had it from this person."""
    run = registry.get_run(str(capsule.provenance.get("run_id")))
    if run is None:
        raise LinkError(409, f"The run behind {capsule.skill_id} is not on this computer.")
    try:
        answer = client.post("/api/imports", content=make_bundle(run, capsule, artifact_dir),
                             headers={**_bearer(token), "content-type": "application/zip"})
    except httpx.HTTPError as exc:
        raise _unreachable(client) from exc
    if answer.status_code == 201:
        return True
    if answer.status_code == 401:
        raise LinkError(409, "This computer's connection is no longer valid; connect it again.")
    detail = answer.json().get("detail") if answer.headers.get("content-type", "").startswith("application/json") else None
    if answer.status_code == 409 and isinstance(detail, dict) and detail.get("code") == "already_shared":
        return False
    raise LinkError(answer.status_code, _message(answer))


def share(registry: Registry, client: httpx.Client, token: str, skill_id: str, artifact_dir: Path) -> ShareResult:
    """Send the skill, and first any of its ancestors the Library does not have. It stays private there."""
    capsule = registry.get_skill(skill_id)
    if capsule is None:
        raise LinkError(404, f"Unknown skill '{skill_id}'")
    if capsule.pulled_from:
        raise LinkError(409, "This skill came from the Library, so there is nothing to share.")
    shared = []
    for sid in [*capsule.lineage, skill_id]:
        item = registry.get_skill(sid)
        if item is None:
            raise LinkError(409, f"The skill it came from is not on this computer: {sid}.")
        if item.pulled_from or item.shared_at:
            continue
        if _send(registry, client, token, item, artifact_dir):
            shared.append(sid)
        registry.update_skill(item.model_copy(update={"shared_at": utcnow()}))
    return ShareResult(library_url=library_url(client), shared=shared)
