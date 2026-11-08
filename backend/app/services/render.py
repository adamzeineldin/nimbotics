"""Offscreen rendering of real MuJoCo states to PNG frames and MP4 clips.

A Renderer owns an OpenGL context, so create and use it on one thread (the
simulation worker) and close it when done.
"""

from __future__ import annotations

import ctypes
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import imageio.v3 as iio
import mujoco
import numpy as np
from PIL import Image

from app.config import MODE, RENDER_EFFECTS, RENDER_HEIGHT, RENDER_WIDTH, VIDEO_FPS

FrameSink = Callable[[np.ndarray], None]
# How a missing or broken OpenGL shows up when a Renderer is made (seen in the audit on Linux without GL libraries).
# A frame larger than the model's offscreen buffer raises ValueError instead, and stays a programming error.
GL_FAILURES = (mujoco.FatalError, AttributeError, ImportError, OSError, RuntimeError, ctypes.ArgumentError)


class RenderUnavailable(RuntimeError):
    """OpenGL could not be started, so no video can be recorded. Not a physics result (D110)."""


def render_unavailable_message(exc: BaseException, mode: str) -> str:
    """The run's error when no Renderer can be made. Only an engine runs on the reader's own computer."""
    cause = f"{type(exc).__name__}: {exc}"
    if mode == "engine":
        return (f"This computer could not start OpenGL to record the run's video ({cause}). Nothing was simulated "
                "wrongly. Stop the engine and start it again: it checks OpenGL when it starts and says what to "
                "install.")
    return (f"The server could not record this run's video, because OpenGL would not start there ({cause}). This is "
            "not a physics result.")


def _open_renderer(model: mujoco.MjModel, height: int, width: int) -> mujoco.Renderer:
    try:
        return mujoco.Renderer(model, height, width)
    except GL_FAILURES as exc:
        raise RenderUnavailable(render_unavailable_message(exc, MODE)) from exc


@dataclass(frozen=True)
class CameraView:
    lookat: tuple[float, float, float] = (0.3, 0.0, 0.35)
    distance: float = 1.9
    azimuth: float = 145.0
    elevation: float = -22.0


DEFAULT_VIEW = CameraView()


class FrameRecorder:
    """Captures frames for a clip; `on_frame` also sees each frame (e.g. the live view)."""

    def __init__(
        self,
        model: mujoco.MjModel,
        view: CameraView = DEFAULT_VIEW,
        width: int = RENDER_WIDTH,
        height: int = RENDER_HEIGHT,
        on_frame: FrameSink | None = None,
    ) -> None:
        self.model = model
        self.renderer = _open_renderer(model, height, width)
        self.camera = mujoco.MjvCamera()
        self.camera.lookat[:] = view.lookat
        self.camera.distance = view.distance
        self.camera.azimuth = view.azimuth
        self.camera.elevation = view.elevation
        self.option = mujoco.MjvOption()
        self.option.sitegroup[:] = [1, 1, 1, 0, 0, 0]
        self.on_frame = on_frame
        self.frames: list[np.ndarray] = []

    def capture(self, data: mujoco.MjData) -> np.ndarray:
        self.renderer.update_scene(data, self.camera, self.option)
        if not RENDER_EFFECTS:
            self.renderer.scene.flags[mujoco.mjtRndFlag.mjRND_SHADOW] = 0
            self.renderer.scene.flags[mujoco.mjtRndFlag.mjRND_REFLECTION] = 0
        frame = self.renderer.render().copy()
        self.frames.append(frame)
        if self.on_frame is not None:
            self.on_frame(frame)
        return frame

    def new_clip(self) -> None:
        """Start a new clip with the same renderer (one GL context for several clips)."""
        self.frames = []

    def save_png(self, frame: np.ndarray, path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        Image.fromarray(frame).save(path)
        return path

    def save_mp4(self, path: Path, fps: int = VIDEO_FPS) -> Path:
        if not self.frames:
            raise ValueError("No frames captured")
        path.parent.mkdir(parents=True, exist_ok=True)
        # 540 px is even (fine for H.264 yuv420) but not a multiple of 8; avoid a resize that would stretch frames.
        iio.imwrite(path, np.stack(self.frames), fps=fps, codec="libx264", macro_block_size=4)
        return path

    def close(self) -> None:
        self.renderer.close()

    def __enter__(self) -> FrameRecorder:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
