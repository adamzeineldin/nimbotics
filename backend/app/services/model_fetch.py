"""Download a catalog arm's model files for an engine, checked file by file against the pinned manifest (D109).

Each file comes from upstream MuJoCo Menagerie at the pinned commit (raw.githubusercontent.com, or the mirror in
NIMBOTICS_MODEL_BASE), so Nimbotics redistributes no model files. A fetch goes into a hidden staging folder beside
the target, checks every file's size and sha256 and then the whole folder's model hash, and only then renames it into
place: a model folder is either complete and exact, or absent. A kill skips every cleanup, so later fetches sweep
staging folders older than STAGING_MAX_AGE_S.

A folder the engine manages (<home>/models/<commit>, see app/menagerie_pin.py) is also repaired: files the manifest
does not list are removed (.DS_Store, sync conflict copies) and a damaged pinned file brings the folder back from the
source. Under a root the user supplied (NIMBOTICS_MENAGERIE_DIR) a model folder that exists is never changed, only
warned about; one that is missing is downloaded there like any other.

Standard library and httpx only: the API routes run this on a thread pool, never on the simulation worker, so it must
not load MuJoCo. Every failure is a ModelFetchError (a StoreError) whose text tells a person what to do.
"""

from __future__ import annotations

import errno
import hashlib
import json
import logging
import os
import shutil
import tempfile
import threading
import time
from collections.abc import Callable, Mapping
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path, PurePosixPath
from types import MappingProxyType
from urllib.parse import quote, urlsplit

import httpx

from app.config import MODEL_BASE
from app.menagerie_pin import MANAGED_MODELS_FOLDER, MENAGERIE_COMMIT
from app.services.model_hash import EMPTY_DIR_HASH, compute_dir_hash, model_dir_hash, model_files
from app.services.storage import StoreError

log = logging.getLogger(__name__)

MANIFEST_PATH = Path(__file__).resolve().parents[1] / "model_manifest.json"
FETCH_ATTEMPTS = 3
BACKOFF_S = 1.0  # waits 1 s, then 2 s, between attempts
FETCH_WORKERS = 8
CONNECT_TIMEOUT_S = 15.0
READ_TIMEOUT_S = 60.0
CHUNK_BYTES = 256 * 1024
DISK_MARGIN_BYTES = 50 * 1024 * 1024
STAGING_MAX_AGE_S = 3600
RENAME_ATTEMPTS = 3
RENAME_PAUSE_S = 0.5  # an antivirus scan can hold new files for a moment on Windows (not verified there)
USER_AGENT = "nimbotics-engine"
LOCAL_HOSTS = ("localhost", "127.0.0.1")
SHA256_HEX_LENGTH = 64
MEGABYTE = 1024 * 1024

# (model_dir, bytes done, bytes in total), called after each file.
Progress = Callable[[str, int, int], None]


class ModelFetchError(StoreError):
    """A model could not be downloaded or checked. Nothing half-done is left in its place."""


class _Retry(Exception):
    """A failure worth another attempt: a dropped connection, a timeout, 429 or a 5xx answer."""


@dataclass(frozen=True)
class PinnedFile:
    path: str  # relative, with forward slashes
    size: int
    sha256: str


@dataclass(frozen=True)
class PinnedModel:
    model_dir: str
    model_dir_hash: str
    files: tuple[PinnedFile, ...]

    @property
    def total_bytes(self) -> int:
        return sum(f.size for f in self.files)


@dataclass(frozen=True)
class Manifest:
    commit: str
    models: Mapping[str, PinnedModel]


# ------------------------------------------------------------------------------------------------- the manifest


def _pinned_file(raw: dict) -> PinnedFile:
    path = PurePosixPath(raw["path"])
    if path.is_absolute() or ".." in path.parts or not path.parts or path.as_posix() != raw["path"]:
        raise ValueError(f"unsafe path {raw['path']!r}")
    size, sha256 = raw["size"], raw["sha256"]
    if not isinstance(size, int) or size < 0:
        raise ValueError(f"bad size for {raw['path']!r}")
    if not isinstance(sha256, str) or len(sha256) != SHA256_HEX_LENGTH:
        raise ValueError(f"bad sha256 for {raw['path']!r}")
    return PinnedFile(raw["path"], size, sha256)


def _parse_manifest(raw: dict) -> Manifest:
    models = {name: PinnedModel(name, entry["model_dir_hash"], tuple(_pinned_file(f) for f in entry["files"]))
              for name, entry in raw["models"].items()}
    return Manifest(raw["commit"], MappingProxyType(models))


@lru_cache(maxsize=4)
def load_manifest(path: Path = MANIFEST_PATH) -> Manifest:
    """The pinned file list shipped with the engine (scripts/gen_model_manifest.py writes it)."""
    try:
        manifest = _parse_manifest(json.loads(path.read_text(encoding="utf-8")))
    except FileNotFoundError as exc:
        raise ModelFetchError(f"The model manifest {path} is missing, so this installation is incomplete. "
                              "Reinstall the engine.") from exc
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise ModelFetchError(f"The model manifest {path} could not be read ({exc}). Reinstall the engine.") from exc
    if manifest.commit != MENAGERIE_COMMIT:
        raise ModelFetchError(f"The model manifest {path} is for Menagerie {manifest.commit[:7]}, but this engine "
                              f"is pinned to {MENAGERIE_COMMIT[:7]}. Reinstall the engine.")
    return manifest


def _pinned_model(model_dir: str, manifest: Manifest) -> PinnedModel:
    pinned = manifest.models.get(model_dir)
    if pinned is None:
        raise ModelFetchError(f"The model manifest has no entry for {model_dir}, so it cannot be downloaded.")
    if not pinned.files or pinned.model_dir_hash == EMPTY_DIR_HASH:
        raise ModelFetchError(f"The model manifest lists no files for {model_dir}; refusing an empty model.")
    return pinned


# ------------------------------------------------------------------------------------------------- settings


def check_model_base(base: str) -> str:
    """Any mirror is safe for integrity, because every file is checked against its pinned hash; plain http is
    still refused off this computer so nobody on the network can see or stall what is fetched."""
    parts = urlsplit(base.rstrip("/"))
    if parts.scheme == "https" and parts.hostname:
        return base.rstrip("/")
    if parts.scheme == "http" and parts.hostname in LOCAL_HOSTS:
        return base.rstrip("/")
    raise ModelFetchError(f"NIMBOTICS_MODEL_BASE must be an https address, or http on this computer; got {base!r}")


def model_url(base: str, commit: str, model_dir: str, path: str) -> str:
    return f"{base.rstrip('/')}/{commit}/{quote(model_dir)}/{quote(path)}"


def is_managed(root: Path) -> bool:
    """True for the folder an engine fills itself (<home>/models/<commit>); never for a folder a person chose."""
    return root.name == MENAGERIE_COMMIT and root.parent.name == MANAGED_MODELS_FOLDER


# ------------------------------------------------------------------------------------------------- locking

_locks: dict[str, threading.RLock] = {}
_locks_guard = threading.Lock()


def model_lock(target: Path) -> threading.RLock:
    """One lock per model folder, shared by every caller in this process (re-entrant, so callers may nest)."""
    with _locks_guard:
        return _locks.setdefault(str(target), threading.RLock())


# ------------------------------------------------------------------------------------------------- downloading


class _Tally:
    def __init__(self, model_dir: str, total: int, progress: Progress | None) -> None:
        self._model_dir, self._total, self._progress = model_dir, total, progress
        self._done = 0
        self._lock = threading.Lock()

    def add(self, size: int) -> None:
        with self._lock:
            self._done += size
            if self._progress is not None:
                self._progress(self._model_dir, self._done, self._total)


def _mismatch(label: str) -> ModelFetchError:
    return ModelFetchError(f"The downloaded file {label} does not match its pinned checksum, so nothing was "
                           "installed. Try again; if this keeps happening, something on your network may be "
                           "changing downloads.")


def _download(client: httpx.Client, url: str, pinned: PinnedFile, dest: Path, label: str) -> None:
    """One attempt: stream to dest, refusing more bytes than pinned and any byte that differs."""
    digest, size = hashlib.sha256(), 0
    try:
        with client.stream("GET", url) as response:
            if response.status_code == 429 or response.status_code >= 500:
                raise _Retry(f"the source answered {response.status_code}")
            if response.status_code != 200:
                raise ModelFetchError(f"The model source answered {response.status_code} for {url}, so {label} "
                                      "was not installed. If NIMBOTICS_MODEL_BASE is set, check it; otherwise try "
                                      "again later.")
            with dest.open("wb") as out:
                for chunk in response.iter_bytes(CHUNK_BYTES):
                    size += len(chunk)
                    if size > pinned.size:
                        raise _mismatch(label)
                    digest.update(chunk)
                    out.write(chunk)
    except httpx.RequestError as exc:
        raise _Retry(str(exc) or type(exc).__name__) from exc
    if size != pinned.size or digest.hexdigest() != pinned.sha256:
        raise _mismatch(label)


def _fetch_file(client: httpx.Client, url: str, pinned: PinnedFile, dest: Path, label: str, tally: _Tally) -> None:
    for attempt in range(1, FETCH_ATTEMPTS + 1):
        try:
            _download(client, url, pinned, dest, label)
            tally.add(pinned.size)
            return
        except _Retry as exc:
            if attempt == FETCH_ATTEMPTS:
                raise ModelFetchError(f"Could not download {label} after {FETCH_ATTEMPTS} tries ({exc}). Check your "
                                      "internet connection and try again; nothing was installed.") from exc
            log.info("Retrying %s after: %s", label, exc)
            time.sleep(BACKOFF_S * 2 ** (attempt - 1))


def _download_all(pinned: PinnedModel, staging: Path, base: str, commit: str, progress: Progress | None) -> None:
    for f in pinned.files:
        (staging / f.path).parent.mkdir(parents=True, exist_ok=True)
    tally = _Tally(pinned.model_dir, pinned.total_bytes, progress)
    timeout = httpx.Timeout(READ_TIMEOUT_S, connect=CONNECT_TIMEOUT_S)
    with httpx.Client(timeout=timeout, follow_redirects=True, headers={"user-agent": USER_AGENT}) as client, \
            ThreadPoolExecutor(FETCH_WORKERS, thread_name_prefix="model-fetch") as pool:
        futures = [pool.submit(_fetch_file, client, model_url(base, commit, pinned.model_dir, f.path), f,
                               staging / f.path, f"{pinned.model_dir}/{f.path}", tally) for f in pinned.files]
        try:
            for future in as_completed(futures):
                future.result()
        except BaseException:
            pool.shutdown(wait=True, cancel_futures=True)
            raise


def _require_free_space(root: Path, pinned: PinnedModel) -> None:
    needed = pinned.total_bytes + DISK_MARGIN_BYTES
    free = shutil.disk_usage(root).free
    if free < needed:
        raise ModelFetchError(f"Not enough free disk space for the {pinned.model_dir} robot model: it needs about "
                              f"{needed // MEGABYTE} MB and {root} has {free // MEGABYTE} MB free. Free up some "
                              "space and try again.")


def _replace(staging: Path, target: Path) -> None:
    if target.exists():
        shutil.rmtree(target)  # a damaged managed folder; the checked copy is ready beside it
    for attempt in range(1, RENAME_ATTEMPTS + 1):
        try:
            staging.rename(target)
            return
        except PermissionError:
            if attempt == RENAME_ATTEMPTS:
                raise
            time.sleep(RENAME_PAUSE_S)


def _fetch_into_place(pinned: PinnedModel, root: Path, base: str, commit: str, progress: Progress | None) -> None:
    _require_free_space(root, pinned)
    staging = Path(tempfile.mkdtemp(prefix=f".{pinned.model_dir}-", dir=root))
    try:
        _download_all(pinned, staging, base, commit, progress)
        digest = compute_dir_hash(staging)
        if digest == EMPTY_DIR_HASH or digest != pinned.model_dir_hash:
            raise ModelFetchError(f"The downloaded {pinned.model_dir} folder does not match its pinned model hash "
                                  f"({digest[:12]}), so nothing was installed. Try again.")
        _replace(staging, root / pinned.model_dir)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    model_dir_hash.cache_clear()
    log.info("Downloaded %s (%d files, Menagerie %s)", pinned.model_dir, len(pinned.files), commit[:7])


# ------------------------------------------------------------------------------------------------- tidying


def _sweep_staging(root: Path, manifest: Manifest) -> None:
    """Remove staging folders a killed fetch left behind. Only our own names, and only old ones."""
    prefixes = tuple(f".{name}-" for name in manifest.models)
    cutoff = time.time() - STAGING_MAX_AGE_S
    for child in root.iterdir():
        if not child.name.startswith(prefixes) or child.is_symlink() or not child.is_dir():
            continue
        try:
            stale = child.stat().st_mtime < cutoff
        except FileNotFoundError:
            continue  # another process finished with it in the meantime
        if stale:
            log.info("Removing an interrupted download: %s", child)
            shutil.rmtree(child, ignore_errors=True)


def _remove_unpinned(target: Path, pinned: PinnedModel) -> int:
    """Delete files the manifest does not list, any symlink, and folders left empty. Returns how many went."""
    keep = {f.path for f in pinned.files}
    removed = 0
    for folder, dirs, files in os.walk(target, topdown=False):
        here = Path(folder)
        for name in files:
            path = here / name
            if path.is_symlink() or path.relative_to(target).as_posix() not in keep:
                path.unlink()
                removed += 1
        for name in dirs:
            path = here / name
            if path.is_symlink():
                path.unlink()
                removed += 1
            elif not any(path.iterdir()):
                path.rmdir()
    return removed


def _repair(target: Path, pinned: PinnedModel) -> bool:
    """True when the managed folder is exact after removing strays; False when a pinned file needs fetching."""
    removed = _remove_unpinned(target, pinned)
    if removed:
        model_dir_hash.cache_clear()
        log.warning("Removed %d files the manifest does not list from %s", removed, target)
    return compute_dir_hash(target) == pinned.model_dir_hash


def _warn_if_changed(target: Path, model_dir: str, manifest: Manifest | None) -> None:
    try:
        pinned = _pinned_model(model_dir, manifest or load_manifest())
    except ModelFetchError as exc:
        log.warning("Could not check %s: %s", target, exc)
        return
    if compute_dir_hash(target) != pinned.model_dir_hash:
        stray = sorted({p.relative_to(target).as_posix() for p in model_files(target)} - {f.path for f in pinned.files})
        log.warning("%s differs from the pinned Menagerie model, so its runs will not match other computers' "
                    "(files the manifest does not list: %s). This folder was chosen with NIMBOTICS_MENAGERIE_DIR, "
                    "so the engine leaves it as it is.", target, stray[:5] or "none")


# ------------------------------------------------------------------------------------------------- entry point


def ensure_model(model_dir: str, root: Path, *, manifest: Manifest | None = None, base: str | None = None,
                 progress: Progress | None = None) -> None:
    """Make root/model_dir the exact pinned model folder, downloading it if needed. Raises ModelFetchError.

    Under a root the user chose, an existing folder is only checked and warned about, never changed; a missing one
    is downloaded.
    """
    target = root / model_dir
    with model_lock(target):
        try:
            if target.exists() and not is_managed(root):
                _warn_if_changed(target, model_dir, manifest)
                return
            manifest = manifest or load_manifest()
            pinned = _pinned_model(model_dir, manifest)
            checked_base = check_model_base(MODEL_BASE if base is None else base)
            root.mkdir(parents=True, exist_ok=True)
            _sweep_staging(root, manifest)
            if target.exists() and _repair(target, pinned):
                return
            if target.exists():
                log.warning("%s does not match its pinned files; downloading it again", target)
            _fetch_into_place(pinned, root, checked_base, manifest.commit, progress)
        except OSError as exc:
            if exc.errno == errno.ENOSPC:
                raise ModelFetchError(f"The disk filled up while downloading the {model_dir} robot model, so nothing "
                                      "was installed. Free up some space and try again.") from exc
            raise ModelFetchError(f"The engine could not write the {model_dir} robot model under {root} ({exc}). "
                                  "Check that this folder exists and that you may write to it.") from exc
