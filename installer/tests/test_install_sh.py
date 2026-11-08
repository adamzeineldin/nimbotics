"""install.sh: refuses early on computers it cannot serve, installs only what the hashes allow, and never leaves a
half-made engine where the launcher points. Uses a fake uv and Python; a real install is run by hand (see PROGRESS)."""

from __future__ import annotations

import fcntl
import os
import shlex
import signal
import stat
import subprocess
import sys
import time

import pytest
from conftest import VERSION
from shell import SHELLS, Rig, fake_engine, tree

END = "--end-of-script"


@pytest.fixture(params=SHELLS)
def rig(request, tmp_path):
    return Rig(tmp_path, shell=request.param)


# ------------------------------------------------------------------------------------------------- small functions


@pytest.mark.parametrize("have,want,ok", [("12.0", "12", True), ("11.7.10", "12", False), ("26.1", "12", True),
                                          ("2.28", "2.28", True), ("2.27", "2.28", False), ("2.31", "2.28", True),
                                          ("3.0", "2.28", True), ("2.9", "2.28", False)])
def test_version_comparison(rig, have, want, ok):
    done = rig.run("install.sh", f"nb_at_least '{have}' '{want}'")
    assert (done.returncode == 0) is ok


def fake_platform(rig: Rig, os_name: str, cpu: str, *, macos: str = "15.1", arm64_flag: str = "0",
                  glibc: str | None = "glibc 2.36") -> None:
    rig.fake_tool("uname", f'#!/bin/sh\ncase "$1" in -s) echo {os_name} ;; -m) echo {cpu} ;; esac\n')
    rig.fake_tool("sw_vers", f"#!/bin/sh\necho {macos}\n")
    rig.fake_tool("sysctl", f"#!/bin/sh\necho {arm64_flag}\n")
    rig.fake_tool("getconf", f"#!/bin/sh\necho '{glibc}'\n" if glibc else "#!/bin/sh\nexit 1\n")


@pytest.mark.parametrize("os_name,cpu,kwargs,refusal", [
    ("Darwin", "x86_64", {}, "Intel Macs"),
    ("Darwin", "x86_64", {"arm64_flag": "1"}, "Rosetta"),
    ("Darwin", "arm64", {"macos": "11.7.10"}, "macOS 12"),
    ("Linux", "x86_64", {"glibc": "glibc 2.27"}, "2.28"),
    ("Linux", "x86_64", {"glibc": None}, "glibc"),
    ("Linux", "riscv64", {}, "riscv64"),
    ("FreeBSD", "amd64", {}, "FreeBSD"),
])
def test_unsupported_computers_are_refused_with_the_reason(rig, os_name, cpu, kwargs, refusal):
    fake_platform(rig, os_name, cpu, **kwargs)
    done = rig.run("install.sh", "nb_pins; nb_platform; echo REACHED")
    assert done.returncode != 0
    assert refusal in done.stderr
    assert "REACHED" not in done.stdout


@pytest.mark.parametrize("os_name,cpu,asset", [
    ("Darwin", "arm64", "uv-aarch64-apple-darwin.tar.gz"),
    ("Linux", "x86_64", "uv-x86_64-unknown-linux-gnu.tar.gz"),
    ("Linux", "aarch64", "uv-aarch64-unknown-linux-gnu.tar.gz"),
])
def test_supported_computers_get_their_pinned_uv(rig, os_name, cpu, asset):
    fake_platform(rig, os_name, cpu)
    done = rig.run("install.sh", 'nb_pins; nb_platform; echo "$nb_uv_asset $nb_uv_sha"')
    assert done.returncode == 0, done.stderr
    name, sha = done.stdout.split()
    assert name == asset
    assert len(sha) == 64 and set(sha) <= set("0123456789abcdef")


def test_quoting_survives_spaces_quotes_and_dollars(rig):
    tricky = "/tmp/Jane O'Doe $HOME `x` \"q\""
    done = rig.run("install.sh", f"""eval "v=$(nb_quote '{tricky.replace("'", "'\\''")}')"; printf '%s' "$v" """)
    assert done.stdout == tricky


def test_the_engine_check_recognises_only_an_engine(rig):
    with fake_engine("engine") as port:
        assert rig.run("install.sh", f"nb_port={port}; nb_engine_running").returncode == 0
    with fake_engine("library") as port:
        assert rig.run("install.sh", f"nb_port={port}; nb_engine_running").returncode != 0
    assert rig.run("install.sh", "nb_port=9; nb_engine_running").returncode != 0


def test_too_little_disk_space_is_refused_with_the_numbers(rig):
    rig.fake_tool("df", "#!/bin/sh\nprintf 'Filesystem 1024-blocks Used Available Capacity Mounted\\n"
                        "/dev/x 1000000 900000 204800 90% /\\n'\n")
    done = rig.run("install.sh", 'nb_pins; nb_free_space "$HOME"')
    assert done.returncode != 0
    assert "200 MB" in done.stderr and "1024 MB" in done.stderr


def test_unreadable_free_space_only_warns(rig):
    rig.fake_tool("df", "#!/bin/sh\nexit 1\n")
    done = rig.run("install.sh", 'nb_pins; nb_free_space "$HOME"; echo REACHED')
    assert "REACHED" in done.stdout


def fake_free_space(rig: Rig, mb: int) -> None:
    rig.fake_tool("df", "#!/bin/sh\nprintf 'Filesystem 1024-blocks Used Available Capacity Mounted\\n"
                        f"/dev/x 1000000 900000 {mb * 1024} 90% /\\n'\n")


def test_a_small_disk_is_refused_before_uv_is_downloaded(rig):
    # Seen on a real 20 MB home (Linux matrix): uv (about 31 MB) was unpacked before the space check, and tar's
    # "No space left on device" ended the install with exit 2 and no message of ours.
    fake_free_space(rig, 20)
    done = rig.install(END)
    assert done.returncode == 1, done.stdout + done.stderr
    assert "needs about 1024 MB free" in done.stderr and "only 20 MB is free" in done.stderr
    assert "Downloading uv" not in done.stdout
    assert not rig.logged()  # neither uv nor Python ran
    assert tree(rig.nimbotics / "engine") == [".nimbotics-engine"]


def test_an_installed_engine_is_checked_again_on_a_nearly_full_disk(rig):
    # Re-running the line to check or repair the launcher downloads nothing, so it needs no free space.
    assert rig.install(END).returncode == 0
    fake_free_space(rig, 20)
    done = rig.install(END)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "already installed" in done.stdout
    assert "MB free" not in done.stderr


def test_uv_that_cannot_be_unpacked_stops_with_a_plain_message(rig):
    # Free space can change, or df can be unreadable, between the check and the unpack.
    rig.fake_tool("tar", "#!/bin/sh\necho 'tar: uv: Cannot write: No space left on device' >&2\nexit 2\n")
    done = rig.install(END)
    assert done.returncode == 1, done.stdout + done.stderr
    assert "Nimbotics install stopped: could not unpack uv" in done.stderr
    assert "No space left on device" in done.stderr
    assert not (rig.nimbotics / "engine" / "uv").exists()
    assert not rig.launcher().exists()


# ------------------------------------------------------------------------------------------------- whole runs


def test_a_fresh_install_checks_then_switches_the_launcher(rig):
    (rig.home / ".zshrc").write_text("# mine\n", encoding="utf-8")
    done = rig.install(END)
    assert done.returncode == 0, done.stdout + done.stderr
    engine = rig.nimbotics / "engine"
    assert (engine / "versions" / VERSION / ".complete").exists()
    assert (engine / ".nimbotics-engine").exists()
    assert stat.S_IMODE(rig.nimbotics.stat().st_mode) == 0o700
    log = rig.logged()
    pip = next(line for line in log.splitlines() if line.startswith("uv pip install"))
    for flag in ("--no-config", "--require-hashes", "--no-build", "--compile-bytecode"):
        assert flag in pip
    assert f"python -I -m app.engine_cli --check home={rig.nimbotics}" in log
    # The cache (filled by the fake uv) and the temporary folder are gone; nothing was written outside .nimbotics.
    assert "uv pip install" in log
    assert not (engine / "cache").exists()
    assert not [p for p in engine.iterdir() if p.name.startswith("tmp")]
    assert sorted(p.name for p in rig.home.iterdir()) == [".nimbotics", ".zshrc"]
    assert (rig.home / ".zshrc").read_text(encoding="utf-8") == "# mine\n"
    assert "/.nimbotics/bin/nimbotics-engine'" in done.stdout


def test_uv_runs_with_no_user_settings_and_temporary_files_under_the_install(rig):
    hostile = {"UV_INDEX_URL": "http://127.0.0.1:9/evil", "UV_NO_VERIFY_HASHES": "1", "VIRTUAL_ENV": "/x",
               "PYTHONPATH": "/evil", "UV_PYTHON": "3.11"}
    done = rig.install(END, extra=hostile)
    assert done.returncode == 0, done.stderr
    seen = dict(line[len("env "):].split("=", 1) for line in rig.logged().splitlines() if line.startswith("env "))
    assert set(seen) == {"UV_CACHE_DIR", "UV_PYTHON_INSTALL_DIR", "TMPDIR"}
    engine = str(rig.nimbotics / "engine")
    assert all(value.startswith(engine) for value in seen.values()), seen


def uv_path(rig, command: str) -> str:
    return next(line.split(" ", 2)[2] for line in rig.logged().splitlines() if line.startswith(f"path {command} "))


def test_on_a_mac_uv_makes_python_with_no_developer_tools_within_reach(rig):
    # uv runs install_name_tool on a new macOS Python: that /usr/bin shim asks to install Apple's Command Line Tools
    # on a Mac without them, and writes Apple's tool cache outside the home on one with them (seen in the real T3).
    done = rig.run("install.sh", f"{rig.overrides()}; nb_os=Darwin; nb_main {END}")
    assert done.returncode == 0, done.stdout + done.stderr
    assert "/usr/bin" not in uv_path(rig, "venv").split(":")
    assert "/usr/bin" in uv_path(rig, "pip").split(":")
    assert "Creating virtual environment at:" in done.stdout
    assert "Failed to patch the install name" not in done.stdout + done.stderr
    assert not [p for p in (rig.nimbotics / "engine").iterdir() if p.name.startswith("tmp")]


def test_a_failed_python_on_a_mac_still_stops_with_uvs_reason(rig):
    failing_uv = ('nb_get_uv() { mkdir -p "${nb_uv%/*}"; '
                  "printf '#!/bin/sh\\necho no python here >&2; exit 3\\n' >\"$nb_uv\"; chmod 755 \"$nb_uv\"; }")
    done = rig.run("install.sh", f"{rig.overrides()}; nb_os=Darwin; {failing_uv}; nb_main {END}")
    assert done.returncode == 1
    assert "no python here" in done.stdout + done.stderr
    assert "Python 3.13.18 could not be installed" in done.stderr
    assert not rig.launcher().exists()


def test_on_linux_uv_keeps_the_normal_path(rig):
    done = rig.run("install.sh", f"{rig.overrides()}; nb_os=Linux; nb_main {END}")
    assert done.returncode == 0, done.stdout + done.stderr
    assert "/usr/bin" in uv_path(rig, "venv").split(":")


def test_the_launcher_runs_isolated_python_and_keeps_a_chosen_home(rig):
    assert rig.install(END).returncode == 0
    launcher = rig.launcher()
    rig.log.unlink()
    subprocess.run([str(launcher), "--port", "5"], env=rig.env(), check=True)
    assert f"python -I -m app.engine_cli --port 5 home={rig.nimbotics}" in rig.logged()
    subprocess.run([str(launcher)], env=rig.env({"NIMBOTICS_HOME": "/elsewhere"}), check=True)
    assert "home=/elsewhere" in rig.logged()


def test_a_successful_update_removes_older_versions(rig):
    rig.make_previous_install("0.0.9")
    done = rig.install(END)
    assert done.returncode == 0, done.stderr
    assert rig.versions() == [VERSION]
    assert [p.name for p in (rig.nimbotics / "engine" / "uv").iterdir()] == ["0.13.6"]
    assert f"/versions/{VERSION}/" in rig.launcher().read_text(encoding="utf-8")


def test_an_engine_using_the_home_on_another_port_keeps_the_old_copies(rig):
    # The port check only sees 17860; an engine started with --port holds <home>/engine.lock instead.
    rig.make_previous_install("0.0.9")
    done = rig.install(END, extra={"FAKE_HOME_LOCK": "busy"})
    assert done.returncode == 0, done.stderr
    assert f"/versions/{VERSION}/" in rig.launcher().read_text(encoding="utf-8")
    assert rig.versions() == ["0.0.9", VERSION]
    assert (rig.nimbotics / "engine" / "uv" / "0.0.1").exists()
    assert "still running" in done.stdout


def test_a_failed_lock_probe_also_keeps_the_old_copies(rig):
    rig.make_previous_install("0.0.9")
    done = rig.install(END, extra={"FAKE_HOME_LOCK": "Traceback: something odd"})
    assert done.returncode == 0, done.stderr
    assert rig.versions() == ["0.0.9", VERSION]


def test_the_lock_probe_sees_a_real_engine_lock(rig, tmp_path):
    # The probe's Python code, run by a real Python against a real flock like the one engine_cli holds.
    venv = tmp_path / "real-venv"
    (venv / "bin").mkdir(parents=True)
    (venv / "bin" / "python").symlink_to(sys.executable)
    lock = rig.nimbotics / "engine.lock"
    probe = f"nb_home={shlex.quote(str(rig.nimbotics))}; nb_venv={shlex.quote(str(venv))}; nb_home_lock"
    assert rig.run("install.sh", probe).stdout.strip() == "free"  # no lock file yet
    lock.parent.mkdir(parents=True)
    with lock.open("a+", encoding="utf-8") as held:
        fcntl.flock(held.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        assert rig.run("install.sh", probe).stdout.strip() == "busy"
        fcntl.flock(held.fileno(), fcntl.LOCK_UN)
        assert rig.run("install.sh", probe).stdout.strip() == "free"


def test_temporary_folders_left_by_an_interrupted_install_are_removed(rig):
    leftover = rig.nimbotics / "engine" / "tmp.AbC123"
    leftover.mkdir(parents=True)
    (leftover / "uv.tar.gz").write_text("half", encoding="utf-8")
    (leftover.parent / ".nimbotics-engine").write_text("", encoding="utf-8")  # the killed install made the folder
    done = rig.install(END)
    assert done.returncode == 0, done.stderr
    assert not leftover.exists()


def test_closing_the_terminal_mid_install_cleans_up(rig):
    # Closing the window sends SIGHUP; the temporary folder must not be left behind and nothing is switched.
    lib = rig.library("install.sh")
    started = subprocess.Popen([rig.shell, "-c", f'. "$0"; {rig.overrides()}; nb_main {END}', str(lib)],
                               env=rig.env({"FAKE_PIP_SLEEP": "2"}), cwd=rig.root, stdout=subprocess.DEVNULL,
                               stderr=subprocess.PIPE, text=True)
    engine = rig.nimbotics / "engine"
    deadline = time.monotonic() + 20
    while "uv pip" not in rig.logged() and time.monotonic() < deadline:
        time.sleep(0.05)
    assert "uv pip" in rig.logged()
    started.send_signal(signal.SIGHUP)
    started.wait(timeout=20)
    assert started.returncode != 0
    assert not [p for p in engine.iterdir() if p.name.startswith("tmp")]
    assert not rig.launcher().exists()


def test_a_failed_self_check_leaves_the_previous_engine_working(rig):
    old = rig.make_previous_install("0.0.9").read_text(encoding="utf-8")
    cached = rig.nimbotics / "engine" / "cache" / "a-download"
    cached.parent.mkdir()
    cached.write_text("x", encoding="utf-8")
    done = rig.install(END, extra={"FAKE_CHECK_EXIT": "1"})
    assert done.returncode != 0
    assert "self-check" in done.stderr
    assert rig.launcher().read_text(encoding="utf-8") == old
    assert not (rig.nimbotics / "engine" / "versions" / VERSION / ".complete").exists()
    assert "0.0.9" in rig.versions()
    # The download cache is kept so running the installer again after a fix is quick.
    assert cached.exists()


def test_a_failed_package_install_leaves_the_previous_engine_working(rig):
    old = rig.make_previous_install("0.0.9").read_text(encoding="utf-8")
    done = rig.install(END, extra={"FAKE_PIP_EXIT": "1"})
    assert done.returncode != 0
    assert rig.launcher().read_text(encoding="utf-8") == old
    assert rig.versions() == ["0.0.9"]


def test_a_lock_with_the_wrong_hash_installs_nothing(tmp_path):
    rig = Rig(tmp_path, lock_sha="0" * 64)
    old = rig.make_previous_install("0.0.9").read_text(encoding="utf-8")
    done = rig.install(END)
    assert done.returncode != 0
    assert "checksum" in done.stderr
    assert "uv pip" not in rig.logged()
    assert rig.versions() == ["0.0.9"]
    assert rig.launcher().read_text(encoding="utf-8") == old


def test_a_uv_download_with_the_wrong_hash_installs_nothing(rig):
    rig.uv_sha = "0" * 64
    done = rig.install(END)
    assert done.returncode != 0
    assert "checksum" in done.stderr
    assert not (rig.nimbotics / "engine" / "uv" / "0.13.6").exists()
    assert rig.logged() == ""


def test_a_running_engine_is_refused_before_anything_is_written(rig):
    with fake_engine("engine") as port:
        rig.port = port
        done = rig.install(END)
    assert done.returncode != 0
    assert "running" in done.stderr
    assert tree(rig.nimbotics) == []


def test_running_it_again_reuses_the_install_and_checks_again(rig):
    assert rig.install(END).returncode == 0
    rig.log.unlink()
    done = rig.install(END)
    assert done.returncode == 0, done.stderr
    assert "already installed" in done.stdout
    assert "uv pip" not in rig.logged()
    assert "--check" in rig.logged()


def test_a_download_cut_short_does_nothing(rig):
    done = rig.install()
    assert done.returncode != 0
    assert "cut short" in done.stderr
    assert tree(rig.nimbotics) == []


def test_an_unknown_option_is_refused(rig):
    done = rig.install("--frobnicate", END)
    assert done.returncode != 0
    assert "--frobnicate" in done.stderr
    assert tree(rig.nimbotics) == []


@pytest.mark.parametrize("home,refusal", [("relative/path", "absolute"), ("SAME", "home folder itself"),
                                          ("/", "home folder itself")])
def test_a_dangerous_nimbotics_home_is_refused(rig, home, refusal):
    chosen = str(rig.home) if home == "SAME" else home
    done = rig.install(END, extra={"NIMBOTICS_HOME": chosen})
    assert done.returncode != 0
    assert refusal in done.stderr


def test_a_chosen_nimbotics_home_is_used_for_everything(rig):
    chosen = rig.root / "elsewhere" / "nb"
    done = rig.install(END, extra={"NIMBOTICS_HOME": str(chosen)})
    assert done.returncode == 0, done.stderr
    assert (chosen / "engine" / "versions" / VERSION / ".complete").exists()
    assert (chosen / "bin" / "nimbotics-engine").exists()
    assert not rig.nimbotics.exists()


def test_without_a_terminal_it_does_not_start_the_engine(rig):
    done = rig.install(END)
    assert "Starting the engine" not in done.stdout
    assert "app.engine_cli --check" in rig.logged()
    assert "app.engine_cli home" not in rig.logged()


# ------------------------------------------------------------------------------------------------- review fixes


def test_an_engine_folder_the_installer_did_not_make_is_refused_and_not_marked(rig):
    # A home that already held a folder called engine: the installer must not claim it, or uninstall would delete it.
    chosen = rig.root / "work"
    (chosen / "engine" / "src").mkdir(parents=True)
    (chosen / "engine" / "src" / "main.c").write_text("int main;", encoding="utf-8")
    done = rig.install(END, extra={"NIMBOTICS_HOME": str(chosen)})
    assert done.returncode != 0
    assert "not made by this installer" in done.stderr
    assert tree(chosen / "engine") == ["src", "src/main.c"]
    assert rig.logged() == ""


def test_an_empty_engine_folder_is_taken_over(rig):
    # What a kill between making the folder and marking it leaves: nothing in it to lose.
    (rig.nimbotics / "engine").mkdir(parents=True)
    done = rig.install(END)
    assert done.returncode == 0, done.stderr
    assert (rig.nimbotics / "engine" / ".nimbotics-engine").exists()


@pytest.mark.parametrize("spelling", ["{home}/.", "{home}//", "{home}/./", "//", "/."])
def test_the_home_folder_or_root_spelled_another_way_is_refused(rig, spelling):
    done = rig.install(END, extra={"NIMBOTICS_HOME": spelling.format(home=rig.home)})
    assert done.returncode != 0
    assert "home folder itself" in done.stderr
    assert sorted(p.name for p in rig.home.iterdir()) == []


@pytest.mark.parametrize("extra", [{}, {"SUDO_USER": "jane"}])
def test_root_installing_into_another_users_home_is_refused(rig, extra):
    # `curl ... | sudo sh` on a Mac keeps HOME: everything made would belong to root, and the person is locked out.
    rig.fake_user(0, "root")
    done = rig.install(END, extra=extra)
    assert done.returncode != 0
    assert "without sudo" in done.stderr
    assert not rig.nimbotics.exists()


def test_a_home_that_belongs_to_someone_else_is_refused_with_the_fix(rig):
    rig.nimbotics.mkdir()
    rig.fake_user(4242, "jane")
    done = rig.install(END)
    assert done.returncode != 0
    assert "chown" in done.stderr and "jane" in done.stderr
    assert tree(rig.nimbotics) == []


def test_a_damaged_install_is_rebuilt_by_running_the_installer_again(rig):
    # A renamed home or account breaks the install's Python; the next run must rebuild it, not check it forever.
    assert rig.install(END).returncode == 0
    (rig.nimbotics / "engine" / "versions" / VERSION / "bin" / "python").unlink()
    rig.log.unlink()
    done = rig.install(END)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "installing it again" in done.stdout
    assert "uv pip install" in rig.logged()
    assert (rig.nimbotics / "engine" / "versions" / VERSION / ".complete").exists()


def test_an_install_that_imports_cleanly_is_reused(rig):
    assert rig.install(END).returncode == 0
    rig.log.unlink()
    done = rig.install(END)
    assert "already installed" in done.stdout
    assert "import app" in rig.logged()
    assert "uv pip" not in rig.logged()


def test_a_second_install_while_one_runs_is_refused(rig):
    rig.install_lock(os.getpid())  # this test's own process: alive
    done = rig.install(END)
    assert done.returncode != 0
    assert "another Nimbotics install is already running" in done.stderr
    assert rig.logged() == ""
    assert (rig.nimbotics / ".install-lock").exists()  # the other install's lock is not touched


def test_a_lock_left_by_a_killed_install_is_cleared(rig):
    gone = subprocess.Popen(["true"])
    gone.wait()
    rig.install_lock(gone.pid)
    done = rig.install(END)
    assert done.returncode == 0, done.stderr
    assert not (rig.nimbotics / ".install-lock").exists()


def test_two_installs_at_once_one_waits_out_the_other(rig):
    lib = rig.library("install.sh")
    first = subprocess.Popen([rig.shell, "-c", f'. "$0"; {rig.overrides()}; nb_main {END}', str(lib)],
                             env=rig.env({"FAKE_PIP_SLEEP": "2"}), cwd=rig.root, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, text=True)
    deadline = time.monotonic() + 20
    while "uv pip" not in rig.logged() and time.monotonic() < deadline:
        time.sleep(0.05)
    second = rig.install(END)
    out, err = first.communicate(timeout=60)
    assert first.returncode == 0, out + err
    assert second.returncode != 0
    assert "another Nimbotics install is already running" in second.stderr
    assert not (rig.nimbotics / ".install-lock").exists()
    assert (rig.nimbotics / "engine" / "versions" / VERSION / ".complete").exists()


def test_a_lock_with_no_number_yet_is_another_install_starting_unless_it_is_old(rig):
    lock = rig.nimbotics / ".install-lock"
    lock.mkdir(parents=True)
    done = rig.install(END)
    assert done.returncode != 0 and "already running" in done.stderr
    old = time.time() - 11 * 60
    os.utime(lock, (old, old))
    done = rig.install(END)
    assert done.returncode == 0, done.stderr
