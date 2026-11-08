"""The model hash: the same value on every computer, and exactly what is already stored today."""

from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path, PurePosixPath, PureWindowsPath

import pytest

from app import config, menagerie_pin
from app.services import model_hash, passports
from app.services.robot_catalog import ROBOTS
from tests.pinned_models import PINNED_HASHES

BACKEND = Path(__file__).resolve().parents[1]
CATALOG = {d.model_dir: d for d in ROBOTS.values() if d.source == "menagerie"}


@pytest.fixture
def folder(tmp_path) -> Path:
    root = tmp_path / "plain" / "arm"
    (root / "assets" / "sub").mkdir(parents=True)
    (root / "scene.xml").write_bytes(b"<mujoco/>")
    (root / "assets" / "link.stl").write_bytes(b"solid link")
    (root / "assets" / "sub" / "a.obj").write_bytes(b"v 0 0 0")
    return root


def _imported_after(module: str) -> set[str]:
    code = f"import sys, {module}; print('\\n'.join(sys.modules))"
    out = subprocess.run([sys.executable, "-c", code], cwd=BACKEND, check=True, capture_output=True, text=True)
    return set(out.stdout.split())


def test_all_ten_catalog_hashes_are_exactly_what_they_are_today():
    assert set(CATALOG) == set(PINNED_HASHES) and len(PINNED_HASHES) == 10
    assert {name: model_hash.compute_dir_hash(d.model_path) for name, d in CATALOG.items()} == PINNED_HASHES


def test_the_cached_hash_is_the_same_function_for_every_caller():
    assert passports.model_dir_hash is model_hash.model_dir_hash
    panda = CATALOG["franka_emika_panda"].model_path
    assert model_hash.model_dir_hash(panda) == PINNED_HASHES["franka_emika_panda"]


def test_windows_paths_give_the_same_string_for_every_arm():
    """Simulated with PureWindowsPath; a real Windows machine has not run this."""
    for name, decl in CATALOG.items():
        root = decl.model_path
        windows = [PureWindowsPath(*p.relative_to(root).parts) for p in model_hash.model_files(root)]
        assert any(str(w) != w.as_posix() for w in windows)  # backslashes really are in play
        read = lambda rel, r=root: (r / Path(*rel.parts)).read_bytes()  # noqa: E731
        assert model_hash.digest_entries(windows, read) == PINNED_HASHES[name]


def test_order_is_by_parts_and_case_sensitive_whatever_the_platform():
    names = ["b.xml", "a/z.obj", "a-b/c.obj", "A/y.obj"]
    expected = ["A/y.obj", "a/z.obj", "a-b/c.obj", "b.xml"]
    for flavour in (PurePosixPath, PureWindowsPath):
        rel = [flavour(*n.split("/")) for n in names]
        assert [p.as_posix() for p in sorted(rel, key=model_hash.sort_key)] == expected


def test_a_parent_folder_named_git_does_not_empty_the_hash(folder, tmp_path):
    inside_git = tmp_path / "x" / ".git" / "models" / "arm"
    inside_git.parent.mkdir(parents=True)
    folder.rename(inside_git)
    hashed = model_hash.compute_dir_hash(inside_git)
    assert hashed != model_hash.EMPTY_DIR_HASH
    inside_git.rename(folder)
    assert model_hash.compute_dir_hash(folder) == hashed


def test_a_git_folder_inside_the_model_is_not_hashed(folder):
    before = model_hash.compute_dir_hash(folder)
    (folder / ".git").mkdir()
    (folder / ".git" / "HEAD").write_text("ref", encoding="utf-8")
    assert model_hash.compute_dir_hash(folder) == before


def test_missing_or_empty_folders_give_the_named_empty_hash(tmp_path):
    assert model_hash.EMPTY_DIR_HASH == hashlib.sha256().hexdigest()
    assert model_hash.compute_dir_hash(tmp_path / "absent") == model_hash.EMPTY_DIR_HASH
    assert model_hash.compute_dir_hash(tmp_path) == model_hash.EMPTY_DIR_HASH


def test_any_change_or_extra_file_changes_the_hash(folder):
    before = model_hash.compute_dir_hash(folder)
    (folder / ".DS_Store").write_bytes(b"\0")
    assert model_hash.compute_dir_hash(folder) != before


def test_the_pin_module_reads_nothing_and_config_uses_it():
    assert config.MENAGERIE_COMMIT is menagerie_pin.MENAGERIE_COMMIT
    loaded = _imported_after("app.menagerie_pin")
    assert "app.config" not in loaded and "dotenv" not in loaded


def test_managed_models_folder_names_the_commit(tmp_path):
    assert menagerie_pin.managed_models_dir(tmp_path) == tmp_path / "models" / menagerie_pin.MENAGERIE_COMMIT


def test_hashing_does_not_load_mujoco():
    assert not {"mujoco", "app.config"} & _imported_after("app.services.model_hash")
