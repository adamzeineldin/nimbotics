"""uninstall.sh: removes only what the installer made, keeps runs unless asked, and forgets the Library token."""

from __future__ import annotations

import os

import pytest
from shell import SHELLS, Rig, fake_engine, tree

END = "--end-of-script"
COMMIT = "f3b6013629c7b94f8ee93fd977b161fa8350f9bc"
DATA = ("nimbotics.db", "nimbotics.db-wal", "artifacts/runs/r1/video.mp4", "uploads/arm/model.xml",
        "logs/engine.log", ".env", "engine.lock")


@pytest.fixture(params=SHELLS)
def rig(request, tmp_path):
    made = Rig(tmp_path, shell=request.param)
    made.make_previous_install("0.1.0")
    for name in (*DATA, f"models/{COMMIT}/franka_emika_panda/scene.xml", "library_token.json"):
        path = made.nimbotics / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x", encoding="utf-8")
    return made


def uninstall(rig: Rig, *args: str, extra: dict[str, str] | None = None):
    quoted = " ".join(f"'{a}'" for a in args)
    pins = f"nb_pins() {{ nb_port={rig.port}; nb_site=https://nimbotics.net; }}"
    return rig.run("uninstall.sh", f"{pins}; nb_main {quoted}", extra)


def test_by_default_runs_are_kept_and_the_token_is_deleted(rig):
    done = uninstall(rig, END)
    assert done.returncode == 0, done.stdout + done.stderr
    left = tree(rig.nimbotics)
    for name in DATA:
        assert name in left
    for gone in ("engine", "bin", "models", "library_token.json"):
        assert gone not in left
    assert "/engine" in done.stdout and "Disconnect" in done.stdout
    assert "--delete-data" in done.stdout


def test_delete_data_removes_runs_too_and_then_the_empty_folder(rig):
    done = uninstall(rig, "--delete-data", END)
    assert done.returncode == 0, done.stderr
    assert not rig.nimbotics.exists()


def test_files_the_installer_did_not_make_are_never_removed(rig):
    (rig.nimbotics / "notes.txt").write_text("mine", encoding="utf-8")
    (rig.nimbotics / "bin" / "my-tool").write_text("mine", encoding="utf-8")
    (rig.nimbotics / "models" / "my-arm").mkdir()
    (rig.nimbotics / "models" / "deadbeef").mkdir()  # hexadecimal, but not a 40-character commit
    done = uninstall(rig, "--delete-data", END)
    assert done.returncode == 0, done.stderr
    assert tree(rig.nimbotics) == ["bin", "bin/my-tool", "models", "models/deadbeef", "models/my-arm", "notes.txt"]


def test_an_engine_folder_without_the_installer_mark_is_left_alone(rig):
    (rig.nimbotics / "engine" / ".nimbotics-engine").unlink()
    done = uninstall(rig, END)
    assert (rig.nimbotics / "engine" / "versions").exists()
    assert "not removed" in done.stdout + done.stderr


def test_a_running_engine_is_refused_and_nothing_is_removed(rig):
    before = tree(rig.nimbotics)
    with fake_engine("engine") as port:
        rig.port = port
        done = uninstall(rig, "--delete-data", END)
    assert done.returncode != 0
    assert "running" in done.stderr
    assert tree(rig.nimbotics) == before


def test_nothing_installed_is_not_an_error(tmp_path):
    rig = Rig(tmp_path)
    done = uninstall(rig, END)
    assert done.returncode == 0, done.stderr
    assert "Nothing" in done.stdout


def test_a_download_cut_short_removes_nothing(rig):
    before = tree(rig.nimbotics)
    done = uninstall(rig)
    assert done.returncode != 0
    assert "cut short" in done.stderr
    assert tree(rig.nimbotics) == before


def test_the_home_folder_itself_is_refused(rig):
    done = uninstall(rig, "--delete-data", END, extra={"NIMBOTICS_HOME": str(rig.home)})
    assert done.returncode != 0
    assert "home folder itself" in done.stderr


@pytest.mark.parametrize("spelling", ["{home}/.", "{home}//", "//"])
def test_the_home_folder_spelled_another_way_is_refused(rig, spelling):
    (rig.home / ".env").write_text("mine", encoding="utf-8")
    done = uninstall(rig, "--delete-data", END, extra={"NIMBOTICS_HOME": spelling.format(home=rig.home)})
    assert done.returncode != 0
    assert "home folder itself" in done.stderr
    assert (rig.home / ".env").exists()


def test_delete_data_leaves_a_folder_the_engine_never_used_alone(tmp_path):
    # NIMBOTICS_HOME pointed at a folder of the person's own: .env, logs and artifacts there are not the engine's.
    rig = Rig(tmp_path)
    mine = rig.root / "work"
    for name in (".env", "logs/app.log", "artifacts/thesis.pdf", "uploads/photo.jpg"):
        (mine / name).parent.mkdir(parents=True, exist_ok=True)
        (mine / name).write_text("mine", encoding="utf-8")
    done = uninstall(rig, "--delete-data", END, extra={"NIMBOTICS_HOME": str(mine)})
    assert done.returncode == 0, done.stderr
    assert tree(mine) == [".env", "artifacts", "artifacts/thesis.pdf", "logs", "logs/app.log", "uploads",
                          "uploads/photo.jpg"]
    assert "no engine data" in done.stdout


def test_a_home_that_belongs_to_someone_else_is_refused_with_the_fix(rig):
    before = tree(rig.nimbotics)
    rig.fake_user(4242, "jane")
    done = uninstall(rig, "--delete-data", END)
    assert done.returncode != 0
    assert "chown" in done.stderr
    assert "Nothing to remove" not in done.stdout
    assert tree(rig.nimbotics) == before


def test_an_install_in_progress_is_refused(rig):
    rig.install_lock(os.getpid())
    before = tree(rig.nimbotics)
    done = uninstall(rig, END)
    assert done.returncode != 0
    assert "install is running" in done.stderr
    assert tree(rig.nimbotics) == before
