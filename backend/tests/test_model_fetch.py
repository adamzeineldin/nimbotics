"""An engine's model download: all or nothing, checked against the pinned manifest, safe to interrupt."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from app.menagerie_pin import MENAGERIE_COMMIT, managed_models_dir
from app.services import model_fetch, storage
from app.services.model_fetch import Manifest, ModelFetchError, PinnedFile, PinnedModel
from app.services.model_hash import EMPTY_DIR_HASH, compute_dir_hash, model_dir_hash
from tests.upstream import KILL_WAIT_S, Upstream

BACKEND = Path(__file__).resolve().parents[1]
ARM = "fake_arm"
ARM_FILES = {
    "scene.xml": b"<mujoco>scene</mujoco>",
    "LICENSE": b"Apache\n",
    "assets/a b.stl": b"solid " + b"x" * 5000,
    "assets/sub/part.obj": b"v 0 0 0\n" * 300,
    "assets/empty.txt": b"",
}


def _pinned(tmp_path: Path, name: str = ARM, files: dict[str, bytes] = ARM_FILES) -> PinnedModel:
    source = tmp_path / "source" / name
    for relative, content in files.items():
        (source / relative).parent.mkdir(parents=True, exist_ok=True)
        (source / relative).write_bytes(content)
    return PinnedModel(name, compute_dir_hash(source), tuple(
        PinnedFile(relative, len(content), hashlib.sha256(content).hexdigest()) for relative, content in sorted(files.items())))


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    monkeypatch.setattr(model_fetch, "BACKOFF_S", 0.0)
    monkeypatch.setattr(model_fetch, "RENAME_PAUSE_S", 0.0)


@pytest.fixture
def upstream():
    server = Upstream({f"{ARM}/{relative}": content for relative, content in ARM_FILES.items()})
    yield server
    server.close()


@pytest.fixture
def manifest(tmp_path) -> Manifest:
    return Manifest(MENAGERIE_COMMIT, {ARM: _pinned(tmp_path)})


@pytest.fixture
def root(tmp_path) -> Path:
    return managed_models_dir(tmp_path / "home")


def _fetch(root: Path, manifest: Manifest, upstream: Upstream, **kwargs) -> None:
    model_fetch.ensure_model(ARM, root, manifest=manifest, base=upstream.base, **kwargs)


def _assert_nothing_installed(root: Path) -> None:
    assert not (root / ARM).exists()
    assert [p.name for p in root.iterdir()] == []


# ------------------------------------------------------------------------------- success


def test_fetch_installs_the_exact_folder_and_leaves_nothing_else(root, manifest, upstream):
    seen = []
    _fetch(root, manifest, upstream, progress=lambda name, done, total: seen.append((name, done, total)))
    assert compute_dir_hash(root / ARM) == manifest.models[ARM].model_dir_hash
    assert (root / ARM / "assets" / "a b.stl").read_bytes() == ARM_FILES["assets/a b.stl"]
    assert [p.name for p in root.iterdir()] == [ARM]
    total = sum(len(c) for c in ARM_FILES.values())
    assert seen[-1] == (ARM, total, total) and len(seen) == len(ARM_FILES)


def test_a_gzip_answer_is_decoded_before_checking(root, manifest, upstream):
    upstream.script[f"{ARM}/LICENSE"] = ["gzip"]
    _fetch(root, manifest, upstream)
    assert (root / ARM / "LICENSE").read_bytes() == ARM_FILES["LICENSE"]


def test_a_present_correct_folder_needs_no_network(root, manifest, upstream):
    _fetch(root, manifest, upstream)
    upstream.requests.clear()
    _fetch(root, manifest, upstream)
    assert upstream.requests == []


def test_two_threads_asking_for_one_arm_download_it_once(root, manifest, upstream):
    threads = [threading.Thread(target=_fetch, args=(root, manifest, upstream)) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert upstream.hits(f"{ARM}/scene.xml") == 1
    assert compute_dir_hash(root / ARM) == manifest.models[ARM].model_dir_hash


def test_the_cached_hash_is_refreshed_after_a_fetch(root, manifest, upstream):
    model_dir_hash.cache_clear()
    assert model_dir_hash(root / ARM) == EMPTY_DIR_HASH  # looked at before it existed
    _fetch(root, manifest, upstream)
    assert model_dir_hash(root / ARM) == manifest.models[ARM].model_dir_hash


# ------------------------------------------------------------------------------- bad downloads


def test_a_wrong_byte_is_refused_at_once_and_nothing_is_installed(root, manifest, upstream):
    upstream.script[f"{ARM}/scene.xml"] = ["wrong"]
    with pytest.raises(ModelFetchError, match="does not match"):
        _fetch(root, manifest, upstream)
    _assert_nothing_installed(root)
    assert upstream.hits(f"{ARM}/scene.xml") == 1


def test_a_file_shorter_than_pinned_is_refused(root, manifest, upstream):
    upstream.script[f"{ARM}/scene.xml"] = ["short_declared"]
    with pytest.raises(ModelFetchError, match="does not match"):
        _fetch(root, manifest, upstream)
    _assert_nothing_installed(root)


def test_a_file_longer_than_pinned_is_refused(root, manifest, upstream):
    upstream.script[f"{ARM}/scene.xml"] = ["long"]
    with pytest.raises(ModelFetchError, match="does not match"):
        _fetch(root, manifest, upstream)
    _assert_nothing_installed(root)


def test_an_oversized_answer_is_cut_off_before_it_fills_the_disk(root, manifest, upstream, monkeypatch):
    real_open, written = Path.open, {}

    class Counting:
        def __init__(self, handle, path):
            self.handle, self.path = handle, path

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            self.handle.close()

        def write(self, chunk):
            written[self.path] = written.get(self.path, 0) + len(chunk)
            return self.handle.write(chunk)

    def counting_open(self, mode="r", *args, **kwargs):
        handle = real_open(self, mode, *args, **kwargs)
        return Counting(handle, self.name) if "w" in mode else handle

    monkeypatch.setattr(Path, "open", counting_open)
    upstream.script[f"{ARM}/scene.xml"] = ["huge"]
    with pytest.raises(ModelFetchError, match="does not match"):
        _fetch(root, manifest, upstream)
    assert written.get("scene.xml", 0) <= len(ARM_FILES["scene.xml"])


def test_a_dropped_connection_is_retried_then_succeeds(root, manifest, upstream):
    upstream.script[f"{ARM}/scene.xml"] = ["cut"]
    _fetch(root, manifest, upstream)
    assert upstream.hits(f"{ARM}/scene.xml") == 2
    assert compute_dir_hash(root / ARM) == manifest.models[ARM].model_dir_hash


def test_connections_that_keep_dropping_give_up_after_three_tries(root, manifest, upstream):
    upstream.script[f"{ARM}/scene.xml"] = ["cut"] * 5
    with pytest.raises(ModelFetchError, match="after 3 tries.*internet"):
        _fetch(root, manifest, upstream)
    assert upstream.hits(f"{ARM}/scene.xml") == 3
    _assert_nothing_installed(root)


@pytest.mark.parametrize("status", ["429", "500", "503"])
def test_busy_answers_are_retried(root, manifest, upstream, status):
    upstream.script[f"{ARM}/LICENSE"] = [status, status]
    _fetch(root, manifest, upstream)
    assert upstream.hits(f"{ARM}/LICENSE") == 3
    assert compute_dir_hash(root / ARM) == manifest.models[ARM].model_dir_hash


def test_a_busy_source_that_never_recovers_says_so(root, manifest, upstream):
    upstream.script[f"{ARM}/LICENSE"] = ["429"] * 5
    with pytest.raises(ModelFetchError, match="after 3 tries"):
        _fetch(root, manifest, upstream)
    assert upstream.hits(f"{ARM}/LICENSE") == 3
    _assert_nothing_installed(root)


def test_not_found_is_not_retried_and_names_the_address(root, manifest, upstream):
    upstream.script[f"{ARM}/LICENSE"] = ["404"]
    with pytest.raises(ModelFetchError, match=r"404.*LICENSE"):
        _fetch(root, manifest, upstream)
    assert upstream.hits(f"{ARM}/LICENSE") == 1
    _assert_nothing_installed(root)


def test_no_network_gives_a_plain_message(root, manifest):
    closed = Upstream({})
    closed.close()
    with pytest.raises(ModelFetchError, match="internet"):
        model_fetch.ensure_model(ARM, root, manifest=manifest, base=closed.base)
    _assert_nothing_installed(root)


# ------------------------------------------------------------------------------- disk


def test_too_little_free_disk_stops_before_any_download(root, manifest, upstream, monkeypatch):
    usage = shutil.disk_usage(root.parent.parent.parent)
    monkeypatch.setattr(model_fetch.shutil, "disk_usage", lambda _: usage._replace(free=1024 * 1024))
    with pytest.raises(ModelFetchError, match=r"disk space.*MB"):
        _fetch(root, manifest, upstream)
    assert upstream.requests == []
    _assert_nothing_installed(root)


def test_a_disk_filling_up_during_the_download_leaves_nothing(root, manifest, upstream, monkeypatch):
    real_open = Path.open

    def full_disk(self, mode="r", *args, **kwargs):
        if "w" in mode:
            raise OSError(28, "No space left on device")
        return real_open(self, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", full_disk)
    with pytest.raises(ModelFetchError, match="disk"):
        _fetch(root, manifest, upstream)
    monkeypatch.undo()
    _assert_nothing_installed(root)


def test_a_folder_that_cannot_be_created_is_reported(tmp_path, manifest, upstream):
    blocker = tmp_path / "file"
    blocker.write_text("not a folder", encoding="utf-8")
    with pytest.raises(ModelFetchError, match="could not"):
        model_fetch.ensure_model(ARM, blocker / "models" / MENAGERIE_COMMIT, manifest=manifest, base=upstream.base)


def test_a_rename_blocked_briefly_is_retried(root, manifest, upstream, monkeypatch):
    real_rename = Path.rename
    blocked = []

    def once_blocked(self, target):
        if not blocked:
            blocked.append(self)
            raise PermissionError(13, "in use by a scanner")
        return real_rename(self, target)

    monkeypatch.setattr(Path, "rename", once_blocked)
    _fetch(root, manifest, upstream)
    assert blocked and compute_dir_hash(root / ARM) == manifest.models[ARM].model_dir_hash


# ------------------------------------------------------------------------------- interruption


def _save_manifest(manifest: Manifest, path: Path) -> None:
    model = manifest.models[ARM]
    path.write_text(json.dumps({"commit": manifest.commit, "models": {ARM: {
        "model_dir_hash": model.model_dir_hash,
        "files": [{"path": f.path, "size": f.size, "sha256": f.sha256} for f in model.files]}}}), encoding="utf-8")


def test_a_kill_mid_download_leaves_no_folder_and_the_leftover_is_swept(root, manifest, upstream, tmp_path):
    upstream.script[f"{ARM}/assets/a b.stl"] = ["stall"]
    saved = tmp_path / "manifest.json"
    _save_manifest(manifest, saved)
    code = ("import sys\nfrom pathlib import Path\nfrom app.services import model_fetch as m\n"
            "m.ensure_model(sys.argv[2], Path(sys.argv[3]), manifest=m.load_manifest(Path(sys.argv[1])), base=sys.argv[4])")
    process = subprocess.Popen([sys.executable, "-c", code, str(saved), ARM, str(root), upstream.base], cwd=BACKEND)
    try:
        assert upstream.stalling.wait(KILL_WAIT_S)
        process.send_signal(signal.SIGKILL)
        process.wait(KILL_WAIT_S)
    finally:
        process.kill()
    upstream.release.set()
    assert not (root / ARM).exists()
    leftovers = [p for p in root.iterdir() if p.name.startswith(f".{ARM}-")]
    assert len(leftovers) == 1  # SIGKILL skips every cleanup, which is why a later run sweeps

    long_ago = time.time() - model_fetch.STAGING_MAX_AGE_S - 60
    os.utime(leftovers[0], (long_ago, long_ago))
    upstream.script.clear()
    _fetch(root, manifest, upstream)
    assert [p.name for p in root.iterdir()] == [ARM]
    assert compute_dir_hash(root / ARM) == manifest.models[ARM].model_dir_hash


def test_a_young_staging_folder_and_other_folders_are_not_swept(root, manifest, upstream):
    young = root / f".{ARM}-young"
    other = root / ".not-ours"
    young.mkdir(parents=True)
    other.mkdir()
    long_ago = time.time() - model_fetch.STAGING_MAX_AGE_S - 60
    os.utime(other, (long_ago, long_ago))
    _fetch(root, manifest, upstream)
    assert young.exists() and other.exists()


# ------------------------------------------------------------------------------- repair


def test_stray_files_are_removed_from_a_managed_folder_without_downloading(root, manifest, upstream):
    _fetch(root, manifest, upstream)
    target = root / ARM
    (target / ".DS_Store").write_bytes(b"\0")
    (target / "assets" / "a b 2.stl").write_bytes(b"conflict copy")
    (target / "junk" / "deep").mkdir(parents=True)
    (target / "junk" / "deep" / "Thumbs.db").write_bytes(b"\0")
    (target / "loop").symlink_to(target / "assets")
    model_dir_hash.cache_clear()
    assert model_dir_hash(target) != manifest.models[ARM].model_dir_hash
    upstream.requests.clear()
    _fetch(root, manifest, upstream)
    assert upstream.requests == []
    assert not (target / ".DS_Store").exists() and not (target / "junk").exists() and not (target / "loop").is_symlink()
    assert model_dir_hash(target) == manifest.models[ARM].model_dir_hash


@pytest.mark.parametrize("damage", ["changed", "missing", "symlink"])
def test_a_damaged_pinned_file_brings_the_right_folder_back(root, manifest, upstream, tmp_path, damage):
    _fetch(root, manifest, upstream)
    target = root / ARM
    if damage == "changed":
        (target / "LICENSE").write_bytes(b"edited")
    elif damage == "missing":
        (target / "LICENSE").unlink()
    else:
        (tmp_path / "elsewhere").write_bytes(ARM_FILES["LICENSE"])
        (target / "LICENSE").unlink()
        (target / "LICENSE").symlink_to(tmp_path / "elsewhere")
    model_dir_hash.cache_clear()
    model_dir_hash(target)
    _fetch(root, manifest, upstream)
    assert not (target / "LICENSE").is_symlink()
    assert compute_dir_hash(target) == manifest.models[ARM].model_dir_hash
    assert model_dir_hash(target) == manifest.models[ARM].model_dir_hash


def test_a_failed_repair_download_leaves_the_folder_for_a_later_try(root, manifest, upstream):
    _fetch(root, manifest, upstream)
    (root / ARM / "LICENSE").write_bytes(b"edited")
    upstream.script[f"{ARM}/scene.xml"] = ["404"]
    with pytest.raises(ModelFetchError):
        _fetch(root, manifest, upstream)
    assert (root / ARM / "LICENSE").read_bytes() == b"edited"
    assert [p.name for p in root.iterdir()] == [ARM]


def test_a_folder_the_user_supplied_is_left_alone_and_warned_about(tmp_path, manifest, upstream, caplog):
    own = tmp_path / "my_menagerie"
    target = own / ARM
    target.mkdir(parents=True)
    (target / "scene.xml").write_bytes(b"my own edit")
    (target / ".DS_Store").write_bytes(b"\0")
    with caplog.at_level(logging.WARNING, logger=model_fetch.__name__):
        model_fetch.ensure_model(ARM, own, manifest=manifest, base=upstream.base)
    assert upstream.requests == []
    assert (target / "scene.xml").read_bytes() == b"my own edit" and (target / ".DS_Store").exists()
    assert "differ" in caplog.text


def test_a_user_supplied_folder_still_gains_an_arm_it_lacks(tmp_path, manifest, upstream):
    own = tmp_path / "my_menagerie"
    model_fetch.ensure_model(ARM, own, manifest=manifest, base=upstream.base)
    assert compute_dir_hash(own / ARM) == manifest.models[ARM].model_dir_hash


def test_only_the_commit_folder_under_models_counts_as_managed(tmp_path):
    assert model_fetch.is_managed(managed_models_dir(tmp_path))
    assert not model_fetch.is_managed(tmp_path / "data" / "menagerie")
    assert not model_fetch.is_managed(tmp_path / "models" / "other")
    assert not model_fetch.is_managed(tmp_path / MENAGERIE_COMMIT)


# ------------------------------------------------------------------------------- settings and the manifest


@pytest.mark.parametrize("bad", ["http://mirror.example.com", "ftp://x", "file:///etc", "not a url", ""])
def test_a_mirror_must_be_https_or_this_computer(root, manifest, bad):
    with pytest.raises(ModelFetchError, match="NIMBOTICS_MODEL_BASE"):
        model_fetch.ensure_model(ARM, root, manifest=manifest, base=bad)


def test_the_mirror_setting_is_used_and_may_end_in_a_slash(root, manifest, upstream, monkeypatch):
    monkeypatch.setattr(model_fetch, "MODEL_BASE", upstream.base + "/")
    model_fetch.ensure_model(ARM, root, manifest=manifest)
    assert compute_dir_hash(root / ARM) == manifest.models[ARM].model_dir_hash


def test_default_source_is_raw_github_at_the_pinned_layout():
    assert model_fetch.model_url("https://x/", MENAGERIE_COMMIT, "arm", "a b/c.obj") \
        == f"https://x/{MENAGERIE_COMMIT}/arm/a%20b/c.obj"
    assert model_fetch.MODEL_BASE == "https://raw.githubusercontent.com/google-deepmind/mujoco_menagerie"


def test_an_arm_the_manifest_lacks_is_refused(root, manifest, upstream):
    with pytest.raises(ModelFetchError, match="other_arm"):
        model_fetch.ensure_model("other_arm", root, manifest=manifest, base=upstream.base)


def test_an_empty_model_is_a_failure_never_a_success(root, upstream):
    empty = Manifest(MENAGERIE_COMMIT, {ARM: PinnedModel(ARM, EMPTY_DIR_HASH, ())})
    with pytest.raises(ModelFetchError, match="no files"):
        _fetch(root, empty, upstream)
    assert not (root / ARM).exists()


def test_a_folder_hash_that_disagrees_with_good_files_is_refused(root, manifest, upstream):
    model = manifest.models[ARM]
    wrong = Manifest(MENAGERIE_COMMIT, {ARM: PinnedModel(ARM, "0" * 64, model.files)})
    with pytest.raises(ModelFetchError, match="does not match"):
        _fetch(root, wrong, upstream)
    _assert_nothing_installed(root)


def test_errors_are_store_errors_so_existing_handlers_catch_them():
    assert issubclass(ModelFetchError, storage.StoreError)


@pytest.mark.parametrize("content", [
    "not json", "[]", '{"commit": "' + MENAGERIE_COMMIT + '"}', '{"commit": "abc", "models": {}}',
    json.dumps({"commit": MENAGERIE_COMMIT, "models": {"a": {"model_dir_hash": "x", "files": [
        {"path": "../escape", "size": 1, "sha256": "0" * 64}]}}}),
    json.dumps({"commit": MENAGERIE_COMMIT, "models": {"a": {"model_dir_hash": "x", "files": [
        {"path": "ok", "size": -1, "sha256": "0" * 64}]}}}),
    json.dumps({"commit": MENAGERIE_COMMIT, "models": {"a": {"model_dir_hash": "x", "files": [
        {"path": "ok", "size": 1, "sha256": "short"}]}}}),
])
def test_a_broken_manifest_is_reported_not_trusted(tmp_path, content):
    path = tmp_path / "bad.json"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(ModelFetchError, match="manifest"):
        model_fetch.load_manifest(path)


def test_a_missing_manifest_is_reported(tmp_path):
    with pytest.raises(ModelFetchError, match="manifest"):
        model_fetch.load_manifest(tmp_path / "absent.json")


def test_fetching_never_loads_mujoco():
    code = "import sys, app.services.model_fetch; print('\\n'.join(sys.modules))"
    done = subprocess.run([sys.executable, "-c", code], cwd=BACKEND, check=True, capture_output=True, text=True)
    assert "mujoco" not in done.stdout.split()
