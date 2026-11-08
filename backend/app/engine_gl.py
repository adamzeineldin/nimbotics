"""Choose the engine's OpenGL backend in a throwaway child process, before anything imports MuJoCo (D110).

Every run records its video through render.FrameRecorder, so an engine that cannot draw would look healthy and then
fail every run. The engine therefore tries each backend in a child process and stops with the exact fix if none
draws. A child process is the only safe way: EGL and OSMesa fail while MuJoCo is imported, MuJoCo fixes its backend
at first import, and GLFW can kill the whole process (a segfault on a headless Wayland session in the audit).

Standard library only: engine_cli imports this before the environment is set up, so it must not load app.config.
"""

from __future__ import annotations

import json
import platform
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

GL_PROBE_TIMEOUT_S = 45
GL_PROBE_SIZE = 64
MAX_REASON_CHARS = 160
OS_RELEASE = Path("/etc/os-release")
# Words in GL_RENDERER that mean the CPU draws: shadows and reflections then cost most of each frame (D110).
SOFTWARE_RENDERER_WORDS = ("llvmpipe", "softpipe", "swrast", "software", "lavapipe")
DEBIAN_PACKAGES = "sudo apt-get install -y libegl1 libgl1"
FEDORA_PACKAGES = "sudo dnf install -y mesa-libEGL mesa-libGL mesa-dri-drivers"
GENERIC_PACKAGES = "install your Linux distribution's Mesa EGL and OpenGL libraries (libEGL and libGL)"

# Draws one lit red sphere on a worker thread, as the engine does, and reports the renderer. Run with `python -I -c`.
PROBE_SCRIPT = f"""
import concurrent.futures, json, mujoco
XML = '<mujoco><worldbody><light pos="0 0 3"/><geom pos="0 0 .3" size=".2" rgba="1 0 0 1"/></worldbody></mujoco>'
def draw():
    model = mujoco.MjModel.from_xml_string(XML)
    data = mujoco.MjData(model)
    mujoco.mj_forward(model, data)
    renderer = mujoco.Renderer(model, {GL_PROBE_SIZE}, {GL_PROBE_SIZE})
    try:
        renderer.update_scene(data)
        brightest = int(renderer.render().max())
        try:
            from OpenGL import GL
            name = GL.glGetString(GL.GL_RENDERER)
            name = name.decode(errors="replace") if isinstance(name, bytes) else None
        except Exception:
            name = None
        return brightest, name
    finally:
        renderer.close()
with concurrent.futures.ThreadPoolExecutor(1) as pool:
    brightest, name = pool.submit(draw).result()
if brightest == 0:
    raise SystemExit("it drew an all-black picture")
print(json.dumps({{"renderer": name}}))
"""


@dataclass(frozen=True)
class ProbeResult:
    ok: bool
    renderer: str | None = None
    why: str = ""


@dataclass(frozen=True)
class GlChoice:
    backend: str
    renderer: str | None

    @property
    def software(self) -> bool:
        return is_software_renderer(self.renderer)


class GlUnavailable(Exception):
    """No backend could draw. The text says what to do, for a person who is not a programmer."""


Probe = Callable[[str, Mapping[str, str]], ProbeResult]


def is_software_renderer(renderer: str | None) -> bool:
    return renderer is not None and any(word in renderer.lower() for word in SOFTWARE_RENDERER_WORDS)


def gl_candidates(system: str, environ: Mapping[str, str]) -> tuple[str, ...]:
    """Backends to try, best first. macOS pins cgl: MuJoCo's fallback from CGL to GLFW crashes on a worker thread."""
    if system == "Darwin":
        return ("cgl",)
    if system == "Windows":
        return ("glfw",)
    has_display = bool(environ.get("DISPLAY") or environ.get("WAYLAND_DISPLAY"))
    return ("egl", "glfw", "osmesa") if has_display else ("egl", "osmesa")


def _last_line(text: str) -> str:
    lines = [line.strip() for line in text.strip().splitlines() if line.strip()]
    return lines[-1][:MAX_REASON_CHARS] if lines else ""


def probe_backend(backend: str, environ: Mapping[str, str], *, timeout: float = GL_PROBE_TIMEOUT_S,
                  python: str = sys.executable) -> ProbeResult:
    """Try one backend in a child process. Never raises: every failure becomes a reason a person can read."""
    env = {key: value for key, value in environ.items() if key != "PYOPENGL_PLATFORM"}
    try:
        done = subprocess.run([python, "-I", "-c", PROBE_SCRIPT], env={**env, "MUJOCO_GL": backend},
                              capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return ProbeResult(ok=False, why=f"it did not answer within {timeout:g} s")
    except OSError as exc:
        return ProbeResult(ok=False, why=f"the check could not start ({exc})")
    if done.returncode < 0:
        return ProbeResult(ok=False, why=f"it crashed (signal {-done.returncode})")
    if done.returncode != 0:
        return ProbeResult(ok=False, why=_last_line(done.stderr) or f"it stopped with exit code {done.returncode}")
    try:
        renderer = json.loads(_last_line(done.stdout))["renderer"]
    except (ValueError, KeyError, TypeError):
        return ProbeResult(ok=False, why="it gave an answer the engine could not read")
    return ProbeResult(ok=True, renderer=renderer)


def _read_os_release() -> str:
    try:
        return OS_RELEASE.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _os_ids(os_release: str) -> set[str]:
    ids: set[str] = set()
    for line in os_release.splitlines():
        key, _, value = line.partition("=")
        if key.strip() in ("ID", "ID_LIKE"):
            ids.update(value.strip().strip('"').lower().split())
    return ids


def linux_package_advice(os_release: str) -> str:
    """The packages the audit saw make MuJoCo draw, as one command, or plain words for an untested distribution."""
    ids = _os_ids(os_release)
    if ids & {"debian", "ubuntu"}:
        return DEBIAN_PACKAGES
    if ids & {"fedora", "rhel", "centos"}:
        return FEDORA_PACKAGES
    return GENERIC_PACKAGES


def _fix(system: str, user_choice: str | None, os_release: str) -> str:
    if user_choice:
        return (f"MUJOCO_GL={user_choice} is set in your environment. Run `unset MUJOCO_GL` and start the engine "
                "again so it can pick a backend that works.")
    if system == "Linux":
        return f"Install the OpenGL libraries, then start the engine again:\n    {linux_package_advice(os_release)}"
    if system == "Darwin":
        return ("Start the engine from the Terminal app while signed in to this Mac (not over SSH), "
                "and make sure macOS is up to date.")
    return ("Update your graphics driver and start the engine again. Virtual machines and remote desktop sessions "
            "may not offer the OpenGL that MuJoCo needs.")


def failure_message(system: str, tried: Sequence[tuple[str, str]], user_choice: str | None, os_release: str) -> str:
    attempts = "; ".join(f"{backend}: {why}" for backend, why in tried)
    return ("The engine cannot draw pictures on this computer, and every run records a video, so it will not start.\n"
            f"Tried {attempts}.\n{_fix(system, user_choice, os_release)}")


def choose_gl(environ: Mapping[str, str], *, system: str | None = None, probe: Probe = probe_backend,
              os_release: str | None = None) -> GlChoice:
    """The first backend that draws a non-black frame, or GlUnavailable naming the fix.

    A backend the user set in MUJOCO_GL is the only one tried, and the message names it.
    """
    system = system or platform.system()
    user_choice = (environ.get("MUJOCO_GL") or "").strip().lower() or None
    tried: list[tuple[str, str]] = []
    for backend in (user_choice,) if user_choice else gl_candidates(system, environ):
        result = probe(backend, environ)
        if result.ok:
            return GlChoice(backend=backend, renderer=result.renderer)
        tried.append((backend, result.why))
    release = _read_os_release() if os_release is None and system == "Linux" else (os_release or "")
    raise GlUnavailable(failure_message(system, tried, user_choice, release))


def gl_environment(environ: Mapping[str, str], choice: GlChoice) -> dict[str, str]:
    """A new environment that makes MuJoCo use `choice`. Pure: `environ` is not changed.

    PYOPENGL_PLATFORM is dropped because MuJoCo refuses one that disagrees with MUJOCO_GL and sets its own.
    On a software renderer, shadows and reflections are turned off unless the user chose (video only, never physics).
    """
    env = {key: value for key, value in environ.items() if key != "PYOPENGL_PLATFORM"}
    renderer = {"NIMBOTICS_GL_RENDERER": choice.renderer} if choice.renderer else {}
    effects = {"NIMBOTICS_RENDER_EFFECTS": "0"} \
        if choice.software and "NIMBOTICS_RENDER_EFFECTS" not in environ else {}
    return {**env, "MUJOCO_GL": choice.backend, **renderer, **effects}
