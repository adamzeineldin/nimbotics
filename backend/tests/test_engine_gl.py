"""Choosing an OpenGL backend for the engine before MuJoCo is imported (app/engine_gl.py, DECISIONS.md D110)."""

from __future__ import annotations

import subprocess
import sys

import pytest

from app.engine_gl import (
    GlUnavailable, ProbeResult, choose_gl, gl_candidates, gl_environment, is_software_renderer, linux_package_advice,
    probe_backend,
)

DEBIAN = 'PRETTY_NAME="Debian GNU/Linux 12 (bookworm)"\nID=debian\n'
UBUNTU = 'NAME="Ubuntu"\nID=ubuntu\nID_LIKE=debian\n'
FEDORA = 'NAME="Fedora Linux"\nID=fedora\n'


class FakeProbe:
    """Answers from a table and records which backends were tried, in order."""

    def __init__(self, answers: dict[str, ProbeResult]) -> None:
        self.answers = answers
        self.tried: list[str] = []

    def __call__(self, backend: str, environ) -> ProbeResult:  # noqa: ANN001 - a Mapping
        self.tried.append(backend)
        return self.answers.get(backend, ProbeResult(ok=False, why="not installed"))


def test_candidates_per_platform():
    assert gl_candidates("Darwin", {}) == ("cgl",)
    assert gl_candidates("Windows", {}) == ("glfw",)
    # GLFW only with a display: it segfaulted on a headless Wayland session in the audit.
    assert gl_candidates("Linux", {}) == ("egl", "osmesa")
    assert gl_candidates("Linux", {"DISPLAY": ":0"}) == ("egl", "glfw", "osmesa")
    assert gl_candidates("Linux", {"WAYLAND_DISPLAY": "wayland-0"}) == ("egl", "glfw", "osmesa")


def test_linux_tries_egl_first_and_stops_at_the_first_that_draws():
    probe = FakeProbe({"egl": ProbeResult(ok=True, renderer="llvmpipe (LLVM 19.1.7, 128 bits)"),
                       "osmesa": ProbeResult(ok=True, renderer="softpipe")})
    choice = choose_gl({"DISPLAY": ":0"}, system="Linux", probe=probe, os_release=DEBIAN)
    assert probe.tried == ["egl"]
    assert choice.backend == "egl" and choice.renderer.startswith("llvmpipe") and choice.software


def test_linux_falls_back_to_osmesa_when_egl_fails():
    probe = FakeProbe({"osmesa": ProbeResult(ok=True, renderer="softpipe")})
    choice = choose_gl({}, system="Linux", probe=probe, os_release=DEBIAN)
    assert probe.tried == ["egl", "osmesa"] and choice.backend == "osmesa"


def test_mac_uses_cgl_only():
    probe = FakeProbe({"cgl": ProbeResult(ok=True, renderer="Apple M4 Max")})
    choice = choose_gl({}, system="Darwin", probe=probe, os_release="")
    assert probe.tried == ["cgl"] and choice.backend == "cgl" and not choice.software


@pytest.mark.parametrize(("os_release", "command"), [
    (DEBIAN, "sudo apt-get install -y libegl1 libgl1"),
    (UBUNTU, "sudo apt-get install -y libegl1 libgl1"),
    (FEDORA, "sudo dnf install -y mesa-libEGL mesa-libGL mesa-dri-drivers"),
])
def test_no_backend_on_linux_names_the_exact_package_command(os_release: str, command: str):
    probe = FakeProbe({})
    with pytest.raises(GlUnavailable) as caught:
        choose_gl({}, system="Linux", probe=probe, os_release=os_release)
    message = str(caught.value)
    assert command in message
    assert "egl" in message and "osmesa" in message and "Traceback" not in message
    assert linux_package_advice(os_release) == command


def test_unknown_linux_gets_generic_words_not_an_untested_command():
    advice = linux_package_advice('ID=gentoo\n')
    assert "sudo" not in advice and "EGL" in advice


def test_a_backend_the_user_set_is_the_only_one_tried_and_is_named():
    probe = FakeProbe({"egl": ProbeResult(ok=True, renderer="x")})
    with pytest.raises(GlUnavailable) as caught:
        choose_gl({"MUJOCO_GL": "osmesa"}, system="Linux", probe=probe, os_release=DEBIAN)
    assert probe.tried == ["osmesa"]
    message = str(caught.value)
    assert "MUJOCO_GL=osmesa" in message and "unset MUJOCO_GL" in message
    # The audit's prototype wrongly advised apt here: the user's own choice is the thing to change first.
    assert "apt-get" not in message


def test_mac_failure_does_not_suggest_linux_packages():
    with pytest.raises(GlUnavailable) as caught:
        choose_gl({}, system="Darwin", probe=FakeProbe({}), os_release="")
    assert "apt-get" not in str(caught.value) and "dnf" not in str(caught.value)


def test_environment_sets_the_backend_and_drops_a_conflicting_pyopengl_platform():
    choice = choose_gl({}, system="Linux", probe=FakeProbe({"egl": ProbeResult(ok=True, renderer="Mesa Intel")}),
                       os_release=DEBIAN)
    before = {"PYOPENGL_PLATFORM": "osmesa", "HOME": "/h"}
    env = gl_environment(before, choice)
    assert env["MUJOCO_GL"] == "egl" and "PYOPENGL_PLATFORM" not in env and env["HOME"] == "/h"
    assert env["NIMBOTICS_GL_RENDERER"] == "Mesa Intel"
    assert "NIMBOTICS_RENDER_EFFECTS" not in env  # a hardware renderer keeps shadows and reflections
    assert before == {"PYOPENGL_PLATFORM": "osmesa", "HOME": "/h"}  # pure: the input is unchanged


def test_software_rendering_turns_effects_off_unless_the_user_chose():
    choice = choose_gl({}, system="Linux", probe=FakeProbe({"egl": ProbeResult(ok=True, renderer="llvmpipe")}),
                       os_release=DEBIAN)
    assert gl_environment({}, choice)["NIMBOTICS_RENDER_EFFECTS"] == "0"
    assert gl_environment({"NIMBOTICS_RENDER_EFFECTS": "1"}, choice)["NIMBOTICS_RENDER_EFFECTS"] == "1"


@pytest.mark.parametrize(("renderer", "software"), [
    ("llvmpipe (LLVM 19.1.7, 256 bits)", True), ("softpipe", True), ("Software Rasterizer", True),
    ("Apple M4 Max", False), ("Mesa Intel(R) UHD Graphics 620", False), (None, False),
])
def test_software_renderer_names(renderer: str | None, software: bool):
    assert is_software_renderer(renderer) is software


@pytest.mark.skipif(sys.platform != "darwin", reason="the real probe is checked on the Mac it was built on")
def test_real_probe_draws_a_frame_on_this_mac():
    result = probe_backend("cgl", {})
    assert result.ok, result.why
    assert result.renderer


@pytest.mark.skipif(sys.platform != "darwin", reason="cgl is the only backend this Mac's MuJoCo accepts")
def test_real_probe_reports_a_bad_backend_without_a_traceback():
    result = probe_backend("osmesa", {})
    assert not result.ok and result.why and "Traceback" not in result.why


def test_probe_reports_a_crash_and_a_hang(monkeypatch: pytest.MonkeyPatch):
    def crashed(*args, **kwargs):  # noqa: ANN002, ANN003, ANN202
        return subprocess.CompletedProcess(args, -11, "", "")

    def hung(*args, **kwargs):  # noqa: ANN002, ANN003, ANN202
        raise subprocess.TimeoutExpired(cmd="probe", timeout=1)

    monkeypatch.setattr(subprocess, "run", crashed)
    assert probe_backend("glfw", {}).why == "it crashed (signal 11)"
    monkeypatch.setattr(subprocess, "run", hung)
    assert "did not answer" in probe_backend("egl", {}, timeout=1).why


def test_engine_gl_imports_neither_mujoco_nor_settings():
    code = ("import sys, app.engine_gl; bad = [m for m in ('mujoco', 'app.config', 'dotenv') if m in sys.modules];"
            " print(bad); raise SystemExit(1 if bad else 0)")
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                          cwd=__import__("pathlib").Path(__file__).resolve().parents[1])
    assert done.returncode == 0, done.stdout + done.stderr
