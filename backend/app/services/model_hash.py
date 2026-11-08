"""The hash of a robot model folder: every file's relative path and bytes, in one order on every computer.

Standard library only: the model fetcher uses it off the simulation worker thread, so it must never load MuJoCo.
Stored passports, capsules and the hosted Library compare against this value, and tests/pinned_models.py fixes it.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Iterable
from functools import lru_cache
from pathlib import Path, PurePath

GIT_FOLDER = ".git"
# What hashing nothing gives: a missing or empty folder. A fetch treats it as a failure, never as a real model.
EMPTY_DIR_HASH = hashlib.sha256().hexdigest()


def sort_key(relative: PurePath) -> tuple[str, ...]:
    """By path parts, case-sensitive: what Path sorts by on POSIX, whichever computer computes it."""
    return relative.parts


def model_files(model_dir: Path) -> list[Path]:
    """Every file under model_dir except git's own. Only parts below model_dir count, so a parent named .git is fine."""
    found = (p for p in model_dir.rglob("*") if p.is_file() and GIT_FOLDER not in p.relative_to(model_dir).parts)
    return sorted(found, key=lambda p: sort_key(p.relative_to(model_dir)))


def digest_entries(relative_paths: Iterable[PurePath], read: Callable[[PurePath], bytes]) -> str:
    """sha256 over each path, with forward slashes on every computer, followed by its bytes."""
    digest = hashlib.sha256()
    for relative in sorted(relative_paths, key=sort_key):
        digest.update(relative.as_posix().encode())
        digest.update(read(relative))
    return digest.hexdigest()


def compute_dir_hash(model_dir: Path) -> str:
    """Hash the folder as it is on disk now. A check of downloaded or repaired files uses this one."""
    relative = [p.relative_to(model_dir) for p in model_files(model_dir)]
    return digest_entries(relative, lambda rel: (model_dir / rel).read_bytes())


@lru_cache(maxsize=8)
def model_dir_hash(model_dir: Path) -> str:
    """compute_dir_hash, remembered per path. Whatever changes a folder's files must call cache_clear()."""
    return compute_dir_hash(model_dir)
