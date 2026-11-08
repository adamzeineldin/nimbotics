"""check_release.py refuses a release that would install the wrong thing or that a person could not trust."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
from conftest import (
    GOOD_WHEEL_FILES,
    INSTALLER_DIR,
    LOCK_BODY,
    LOCK_NAME,
    RELEASE_BASE,
    WHEEL_NAME,
    sha256,
    write_release,
    write_sums,
)

sys.path.insert(0, str(INSTALLER_DIR))
import check_release  # noqa: E402

TEST_BASE = "file:///tmp/release"


def problems(folder: Path, mode: str = "release") -> list[str]:
    return check_release.check_release(folder, mode)


def replace_in(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text, f"{old!r} not in {path.name}"
    path.write_text(text.replace(old, new), encoding="utf-8")


def test_a_good_release_passes(tmp_path):
    assert problems(write_release(tmp_path)) == []


def test_a_test_render_passes_only_in_test_mode(tmp_path):
    folder = write_release(tmp_path, base=TEST_BASE, proto="=https,file")
    assert problems(folder, "test") == []
    found = problems(folder, "release")
    assert any("'=https'" in p for p in found)
    assert any("install.sh downloads from" in p and "https://github.com/" in p for p in found)
    assert any("the lock fetches the wheel from file://" in p for p in found)


@pytest.mark.parametrize("extra", ["app/data/nimbotics.db", "app/data/artifacts/runs/r1/video.mp4",
                                   "app/data/menagerie/franka_emika_panda/scene.xml"])
def test_anything_else_under_app_data_is_refused(tmp_path, extra):
    folder = write_release(tmp_path, wheel_files={**GOOD_WHEEL_FILES, extra: b"x"})
    assert any(extra in p for p in problems(folder))


@pytest.mark.parametrize("missing", ["app/data/real/droid_100.json", "app/model_manifest.json"])
def test_required_package_data_must_be_in_the_wheel(tmp_path, missing):
    files = {name: data for name, data in GOOD_WHEEL_FILES.items() if name != missing}
    assert any(missing in p for p in problems(write_release(tmp_path, wheel_files=files)))


@pytest.mark.parametrize("copy", ["app/engine_cli 2.py", "app/services 3/x.py", "app/model_manifest 2.json"])
def test_sync_conflict_copies_are_refused(tmp_path, copy):
    folder = write_release(tmp_path, wheel_files={**GOOD_WHEEL_FILES, copy: b"x"})
    assert any(copy in p for p in problems(folder))


def test_a_placeholder_left_in_a_script_is_refused(tmp_path):
    folder = write_release(tmp_path)
    replace_in(folder / "install.ps1", RELEASE_BASE, "@@RELEASE_BASE@@")
    write_sums(folder)
    assert any("install.ps1" in p and "@@" in p for p in problems(folder))


def test_the_lock_hash_pinned_in_the_scripts_must_match_the_lock(tmp_path):
    folder = write_release(tmp_path)
    (folder / LOCK_NAME).write_text((folder / LOCK_NAME).read_text(encoding="utf-8") + "\n", encoding="utf-8")
    write_sums(folder)
    found = problems(folder)
    assert any("install.sh" in p and "lock" in p for p in found)
    assert any("install.ps1" in p and "lock" in p for p in found)


def test_the_wheel_hash_in_the_lock_must_match_the_wheel(tmp_path):
    folder = write_release(tmp_path)
    (folder / WHEEL_NAME).write_bytes((folder / WHEEL_NAME).read_bytes() + b"x")
    write_sums(folder)
    assert any(WHEEL_NAME in p and "hash" in p for p in problems(folder))


def test_the_wheel_url_in_the_lock_must_be_under_the_release_base(tmp_path):
    folder = write_release(tmp_path)
    old_sha = sha256((folder / LOCK_NAME).read_bytes())
    replace_in(folder / LOCK_NAME, f"{RELEASE_BASE}/{WHEEL_NAME}", f"https://example.com/{WHEEL_NAME}")
    lock_sha = sha256((folder / LOCK_NAME).read_bytes())
    for name in ("install.sh", "install.ps1"):
        replace_in(folder / name, old_sha, lock_sha)
    write_sums(folder)
    assert any("example.com" in p for p in problems(folder))


def test_every_requirement_needs_a_hash(tmp_path):
    folder = write_release(tmp_path, lock_body=LOCK_BODY + "requests==2.32.0\n")
    assert any("requests==2.32.0" in p for p in problems(folder))


def test_lock_options_that_change_where_packages_come_from_are_refused(tmp_path):
    folder = write_release(tmp_path, lock_body="--index-url http://evil.example/simple\n" + LOCK_BODY)
    assert any("--index-url" in p for p in problems(folder))


def test_sha256sums_must_match_every_file(tmp_path):
    folder = write_release(tmp_path)
    (folder / "uninstall.sh").write_bytes((folder / "uninstall.sh").read_bytes() + b"\n")
    assert any("SHA256SUMS" in p and "uninstall.sh" in p for p in problems(folder))


def test_sha256sums_must_list_every_file(tmp_path):
    folder = write_release(tmp_path)
    (folder / "extra.txt").write_text("x", encoding="utf-8")
    assert any("extra.txt" in p for p in problems(folder))


@pytest.mark.parametrize("name", ["install.ps1", "uninstall.ps1", "install.sh", "uninstall.sh"])
def test_scripts_must_be_plain_ascii(tmp_path, name):
    folder = write_release(tmp_path)
    (folder / name).write_bytes((folder / name).read_bytes().replace(b"# ", "# é ".encode(), 1))
    write_sums(folder)
    assert any(name in p and "ASCII" in p for p in problems(folder))


def test_a_powershell_script_with_a_byte_order_mark_is_refused(tmp_path):
    folder = write_release(tmp_path)
    (folder / "install.ps1").write_bytes(b"\xef\xbb\xbf" + (folder / "install.ps1").read_bytes())
    write_sums(folder)
    assert any("install.ps1" in p for p in problems(folder))


@pytest.mark.parametrize("name", ["install.sh", "uninstall.sh"])
def test_a_shell_script_must_end_with_its_one_top_level_command(tmp_path, name):
    folder = write_release(tmp_path)
    text = (folder / name).read_text(encoding="utf-8")
    (folder / name).write_text(text + 'echo "after"\n', encoding="utf-8")
    write_sums(folder)
    assert any(name in p and "last line" in p for p in problems(folder))


def test_a_shell_script_with_a_syntax_error_is_refused(tmp_path):
    folder = write_release(tmp_path)
    replace_in(folder / "install.sh", "nb_pins() {", "nb_pins() { if")
    write_sums(folder)
    assert any("install.sh" in p and "syntax" in p for p in problems(folder))


def test_the_command_line_reports_problems_and_exits_1(tmp_path):
    folder = write_release(tmp_path, base=TEST_BASE, proto="=https,file")
    script = INSTALLER_DIR / "check_release.py"
    failed = subprocess.run([sys.executable, "-I", str(script), str(folder)], capture_output=True, text=True)
    assert failed.returncode == 1
    assert "=https" in failed.stdout
    passed = subprocess.run([sys.executable, "-I", str(script), str(folder), "--mode", "test"], capture_output=True,
                            text=True)
    assert passed.returncode == 0, passed.stdout + passed.stderr
    assert "passed" in passed.stdout
