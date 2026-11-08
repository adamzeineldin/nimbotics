"""Write app/model_manifest.json: the pinned Menagerie files an engine downloads and checks (DECISIONS.md D109).

Run from backend/ after moving the pin:  .venv/bin/python scripts/gen_model_manifest.py
Read-only on the checkout. git says which files the commit holds, and each file's bytes must match its git object, so
a conflict copy from a synced folder or an edited file stops the script rather than reaching the manifest.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import MENAGERIE_COMMIT, MENAGERIE_DIR  # noqa: E402
from app.services.model_hash import compute_dir_hash, model_files  # noqa: E402
from app.services.robot_catalog import ROBOTS  # noqa: E402

OUTPUT = Path(__file__).resolve().parents[1] / "app" / "model_manifest.json"
GIT_FILE_MODES = {"100644", "100755"}
# A partial clone must never fetch or rewrite anything just because this script looked at it.
GIT_READ_ONLY_ENV = {"GIT_NO_LAZY_FETCH": "1", "GIT_OPTIONAL_LOCKS": "0"}


class ManifestError(RuntimeError):
    """The checkout is not exactly the pinned commit, so no manifest can honestly be written from it."""


def _git(checkout: Path, *args: str) -> str:
    done = subprocess.run(["git", "-C", str(checkout), *args], capture_output=True, text=True,
                          env={**os.environ, **GIT_READ_ONLY_ENV})
    if done.returncode != 0:
        raise ManifestError(f"git {' '.join(args)} failed in {checkout}: {done.stderr.strip()}")
    return done.stdout


def _committed_blobs(checkout: Path, commit: str, model_dir: str) -> dict[str, str]:
    """Path inside the model folder to its git blob id, as the commit records them."""
    blobs = {}
    for record in _git(checkout, "ls-tree", "-r", "-z", commit, "--", f"{model_dir}/").split("\0"):
        if not record:
            continue
        info, path = record.split("\t", 1)
        mode, _, blob = info.split()
        if mode not in GIT_FILE_MODES:
            raise ManifestError(f"{path} is not a plain file in {commit[:7]} (git mode {mode})")
        blobs[path.removeprefix(f"{model_dir}/")] = blob
    if not blobs:
        raise ManifestError(f"The commit {commit[:7]} has no folder named {model_dir}")
    return blobs


def _git_blob_id(content: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(content) + content, usedforsecurity=False).hexdigest()


def _model_entry(checkout: Path, commit: str, model_dir: str) -> dict:
    folder = checkout / model_dir
    blobs = _committed_blobs(checkout, commit, model_dir)
    on_disk = {p.relative_to(folder).as_posix(): p for p in model_files(folder)}
    unexpected = sorted(on_disk.keys() ^ blobs.keys())
    if unexpected:
        raise ManifestError(f"{model_dir}: these files differ between the folder and the commit: {unexpected}")
    files = []
    for path in sorted(on_disk):
        content = on_disk[path].read_bytes()
        if _git_blob_id(content) != blobs[path]:
            raise ManifestError(f"{model_dir}/{path} differs from the commit {commit[:7]}")
        files.append({"path": path, "size": len(content), "sha256": hashlib.sha256(content).hexdigest()})
    return {"model_dir_hash": compute_dir_hash(folder), "files": files}


def build_manifest(checkout: Path, commit: str, model_dirs: list[str]) -> dict:
    head = _git(checkout, "rev-parse", "HEAD").strip()
    if head != commit:
        raise ManifestError(f"{checkout} is at {head[:7]}, not the pinned {commit[:7]}")
    return {"commit": commit, "models": {name: _model_entry(checkout, commit, name) for name in sorted(model_dirs)}}


def render(manifest: dict) -> str:
    return json.dumps(manifest, indent=1, sort_keys=True) + "\n"


def main() -> int:
    names = sorted({d.model_dir for d in ROBOTS.values() if d.source == "menagerie"})
    try:
        manifest = build_manifest(MENAGERIE_DIR, MENAGERIE_COMMIT, names)
    except ManifestError as exc:
        print(f"No manifest written: {exc}", file=sys.stderr)
        return 1
    OUTPUT.write_text(render(manifest), encoding="utf-8")
    count = sum(len(m["files"]) for m in manifest["models"].values())
    print(f"Wrote {OUTPUT.name}: {len(names)} models, {count} files, Menagerie {MENAGERIE_COMMIT[:7]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
