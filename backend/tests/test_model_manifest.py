"""The pinned file list the engine downloads against: generated from the checkout, in agreement with both pins."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path

import pytest

from app import config
from app.services import model_fetch
from app.services.model_hash import compute_dir_hash
from app.services.robot_catalog import ROBOTS
from scripts import gen_model_manifest as gen
from tests.pinned_models import PINNED_HASHES

BACKEND = Path(__file__).resolve().parents[1]
MANIFEST_FILE = BACKEND / "app" / "model_manifest.json"
FILE_COUNTS = {"franka_emika_panda": 80, "universal_robots_ur5e": 26, "franka_fr3": 48, "unitree_z1": 27}
TOTAL_FILES = 358
TOTAL_BYTES = 237_327_168


@pytest.fixture(scope="module")
def saved() -> dict:
    return json.loads(MANIFEST_FILE.read_text(encoding="utf-8"))


def _git(repo: Path, *args: str) -> str:
    identity = ("-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "core.autocrlf=false")
    done = subprocess.run(["git", "-C", str(repo), *identity, *args], check=True, capture_output=True, text=True)
    return done.stdout.strip()


@pytest.fixture
def repo(tmp_path) -> tuple[Path, str]:
    """A tiny git checkout with one model folder, standing in for the Menagerie."""
    root = tmp_path / "menagerie"
    (root / "arm" / "assets").mkdir(parents=True)
    (root / "arm" / "scene.xml").write_bytes(b"<mujoco/>")
    (root / "arm" / "assets" / "link.stl").write_bytes(b"solid link")
    (root / "other_arm").mkdir()
    (root / "other_arm" / "scene.xml").write_bytes(b"<other/>")
    _git(root.parent, "init", "-q", str(root))
    _git(root, "add", ".")
    _git(root, "commit", "-qm", "models")
    return root, _git(root, "rev-parse", "HEAD")


def test_manifest_agrees_with_config_and_fetch_models_script(saved):
    assert saved["commit"] == config.MENAGERIE_COMMIT
    script = (BACKEND / "scripts" / "fetch_models.sh").read_text(encoding="utf-8")
    assert re.search(r'^COMMIT="([0-9a-f]{40})"', script, re.M).group(1) == saved["commit"]


def test_manifest_covers_exactly_the_catalog_with_todays_hashes(saved):
    assert {d.model_dir for d in ROBOTS.values() if d.source == "menagerie"} == set(saved["models"])
    assert {name: entry["model_dir_hash"] for name, entry in saved["models"].items()} == PINNED_HASHES


def test_manifest_matches_the_sizes_measured_from_the_checkout(saved):
    models = saved["models"]
    assert sum(len(m["files"]) for m in models.values()) == TOTAL_FILES
    assert sum(f["size"] for m in models.values() for f in m["files"]) == TOTAL_BYTES
    for name, count in FILE_COUNTS.items():
        assert len(models[name]["files"]) == count


def test_saved_manifest_is_what_the_generator_writes_from_this_checkout():
    names = sorted({d.model_dir for d in ROBOTS.values() if d.source == "menagerie"})
    built = gen.build_manifest(config.MENAGERIE_DIR, config.MENAGERIE_COMMIT, names)
    assert gen.render(built) == MANIFEST_FILE.read_text(encoding="utf-8")


def test_the_fetcher_reads_the_saved_manifest():
    manifest = model_fetch.load_manifest()
    assert manifest.commit == config.MENAGERIE_COMMIT and len(manifest.models) == len(PINNED_HASHES)
    panda = manifest.models["franka_emika_panda"]
    assert panda.model_dir_hash == PINNED_HASHES["franka_emika_panda"]
    assert panda.total_bytes == sum(f.size for f in panda.files)


def test_generator_records_commit_hash_size_and_sha256(repo):
    root, commit = repo
    built = gen.build_manifest(root, commit, ["arm"])
    assert built["commit"] == commit and list(built["models"]) == ["arm"]
    files = built["models"]["arm"]["files"]
    assert [f["path"] for f in files] == ["assets/link.stl", "scene.xml"]
    assert files[1] == {"path": "scene.xml", "size": 9, "sha256": hashlib.sha256(b"<mujoco/>").hexdigest()}
    assert built["models"]["arm"]["model_dir_hash"] == compute_dir_hash(root / "arm")


def test_generator_refuses_a_checkout_at_another_commit(repo):
    root, _ = repo
    with pytest.raises(gen.ManifestError, match="is at"):
        gen.build_manifest(root, "0" * 40, ["arm"])


def test_generator_refuses_a_stray_file_such_as_a_conflict_copy(repo):
    root, commit = repo
    (root / "arm" / "scene 2.xml").write_bytes(b"<mujoco/>")
    with pytest.raises(gen.ManifestError, match="scene 2.xml"):
        gen.build_manifest(root, commit, ["arm"])


def test_generator_refuses_bytes_that_differ_from_the_commit(repo):
    root, commit = repo
    (root / "arm" / "scene.xml").write_bytes(b"<changed/>")
    with pytest.raises(gen.ManifestError, match="differs"):
        gen.build_manifest(root, commit, ["arm"])


def test_generator_refuses_a_missing_file_and_an_unknown_folder(repo):
    root, commit = repo
    (root / "arm" / "assets" / "link.stl").unlink()
    with pytest.raises(gen.ManifestError, match="link.stl"):
        gen.build_manifest(root, commit, ["arm"])
    with pytest.raises(gen.ManifestError, match="nope"):
        gen.build_manifest(root, commit, ["nope"])
