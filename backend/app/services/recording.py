"""Record a run's execution as a training episode (models/recording.py).

The simulation loop hands each sample the live MjData (services/simulation.execute_path, at the video frame rate).
The recorder never reads sensors or renders from it. It copies the state into its own MjData and runs mj_forward
there, for two reasons: recording cannot change what the simulation does next, and every value in a sample (joints,
sensors, camera frames) belongs to the same instant. After mj_step the live data's sensor values are one step
older than its joint positions.

Recording is best effort and never decides a run. A sample that fails stops the recording and is logged; the run goes
on and finishes with its own verdict, and `record_outcome` reports the recording as missing with the reason. A
recording that cannot be written leaves no files behind. Camera frames go straight to their video files, so memory
does not grow with the length of a run.

Call it on the simulation worker thread: it owns MuJoCo data and, when the robot has cameras, OpenGL renderers.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from pathlib import Path

import imageio.v2 as iio
import mujoco
import numpy as np

from app.config import ARTIFACT_DIR, VIDEO_FPS
from app.models.recording import RecordedCamera, RecordedStream, RunRecording
from app.services.render import open_renderer
from app.services.robot_adapter import RobotAdapter
from app.services.robot_instruments import SensorGroup, SensorReading, body_name, sensor_groups

DATA_FILE = "recording.npz"
MANIFEST_FILE = "recording.json"
MAX_CAMERAS = 4
CAMERA_MAX_WIDTH = 320
DEFAULT_CAMERA_SIZE = (320, 240)  # a camera whose model sets no resolution
UNSET_RESOLUTION = 1
ENCODER_BLOCK = 4  # H.264 frame sides are kept multiples of this so the encoder never resizes
MIN_CAMERA_SIDE = 16
MAX_SENSOR_COLUMNS = 4096
MAX_SAMPLES = 18_000  # ten minutes at the video frame rate; far beyond any run's settle limit
HINGE, SLIDE = int(mujoco.mjtJoint.mjJNT_HINGE), int(mujoco.mjtJoint.mjJNT_SLIDE)
AXES = ("x", "y", "z")
CLIP_NOTE = (f"Clips are encoded at {VIDEO_FPS} frames per second, which can differ slightly from the sample rate: "
             "match a frame to a sample by index, not by clip time.")

log = logging.getLogger(__name__)

_SENSOR_UNITS = {
    "accelerometer": "m/s^2", "gyro": "rad/s", "velocimeter": "m/s", "rangefinder": "m", "force": "N",
    "torque": "N m", "touch": "N", "framepos": "m", "framelinvel": "m/s", "frameangvel": "rad/s",
    "framelinacc": "m/s^2", "frameangacc": "rad/s^2", "subtreecom": "m", "subtreelinvel": "m/s", "clock": "s",
}
# (hinge unit, slide unit); a ball joint's quaternion or a free joint's pose has no single unit.
_JOINT_SENSOR_UNITS = {"jointpos": {HINGE: "rad", SLIDE: "m"}, "jointvel": {HINGE: "rad/s", SLIDE: "m/s"}}


class RecordingFailed(RuntimeError):
    """The episode could not be recorded or written. Never a physics result: the run keeps its own verdict."""


@dataclass(frozen=True)
class ObserverClip:
    """The run's own video, listed with the recording so each frame can be matched to a sample."""

    url: str
    width: int
    height: int
    frames: int


def artifact_url(path: Path) -> str:
    """The address a stored file is served at; a file outside the artifact folder (a script, a test) keeps its path."""
    try:
        return "/artifacts/" + path.resolve().relative_to(ARTIFACT_DIR.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def observer_clip(url: str, frames: list[np.ndarray]) -> ObserverClip:
    height, width = frames[0].shape[:2]
    return ObserverClip(url=url, width=int(width), height=int(height), frames=len(frames))


def _fit(width: int, height: int, limit_w: int, limit_h: int) -> tuple[int, int]:
    """The size scaled down to fit the limits, each side a multiple of ENCODER_BLOCK."""
    scale = min(1.0, limit_w / width, limit_h / height)
    return tuple(max(MIN_CAMERA_SIDE, int(side * scale) // ENCODER_BLOCK * ENCODER_BLOCK) for side in (width, height))


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_") or "camera"


class _CameraTap:
    """Renders one of the robot's own cameras at each sample, straight into its video file."""

    def __init__(self, model: mujoco.MjModel, camera: int, out_dir: Path) -> None:
        self.camera = camera
        self.name = model.camera(camera).name or f"camera_{camera}"
        self.mounted_on = body_name(model, int(model.cam_bodyid[camera]))
        declared = tuple(int(v) for v in model.cam_resolution[camera])
        wanted = declared if min(declared) > UNSET_RESOLUTION else DEFAULT_CAMERA_SIZE
        self.width, self.height = _fit(*wanted, min(CAMERA_MAX_WIDTH, int(model.vis.global_.offwidth)),
                                       int(model.vis.global_.offheight))
        self.resized = (self.width, self.height) != declared
        self.path = out_dir / f"camera_{camera}_{_slug(self.name)}.mp4"
        self.frames = 0
        self._writer = None
        self._renderer: mujoco.Renderer | None = open_renderer(model, self.height, self.width)

    def capture(self, data: mujoco.MjData) -> None:
        if self._renderer is None:
            raise RecordingFailed(f"Camera {self.name!r} was closed before this sample")
        self._renderer.update_scene(data, camera=self.camera)
        if self._writer is None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self._writer = iio.get_writer(self.path, fps=VIDEO_FPS, codec="libx264", macro_block_size=ENCODER_BLOCK)
        self._writer.append_data(self._renderer.render())
        self.frames += 1

    def finish(self) -> None:
        """Close the video file so it can be read."""
        if self._writer is not None:
            self._writer.close()
            self._writer = None

    def discard(self) -> None:
        self.finish()
        self.path.unlink(missing_ok=True)

    def close(self) -> None:
        """Release the OpenGL renderer; the video file stays for `save`."""
        if self._renderer is not None:
            self._renderer.close()
            self._renderer = None


def _joint_units(model: mujoco.MjModel, joint_ids: list[int], hinge: str, slide: str) -> list[str]:
    return [slide if int(model.jnt_type[j]) == SLIDE else hinge for j in joint_ids]


def _reading_units(model: mujoco.MjModel, reading: SensorReading) -> list[str]:
    by_joint = _JOINT_SENSOR_UNITS.get(reading.sensor_type)
    if by_joint is not None:
        joint = int(model.sensor_objid[reading.index])
        return [by_joint.get(int(model.jnt_type[joint]), "") if joint >= 0 else ""] * reading.width
    return [_SENSOR_UNITS.get(reading.sensor_type, "")] * reading.width


def _reading_labels(reading: SensorReading) -> list[str]:
    return [reading.name] if reading.width == 1 else [f"{reading.name}[{i}]" for i in range(reading.width)]


class EpisodeRecorder:
    """Collects one episode into out_dir: `sample` once per video frame, then `save` when the outcome is known."""

    def __init__(self, adapter: RobotAdapter, out_dir: Path) -> None:
        self.adapter = adapter
        self.out_dir = out_dir
        model = adapter.model
        self._scratch = mujoco.MjData(model)
        self._notes: list[str] = []
        self._failure: str | None = None
        self._groups = self._kept_groups(sensor_groups(model))
        self._state: dict[str, list[np.ndarray]] = {
            "time": [], "joint_position": [], "joint_velocity": [], "joint_target": [], "command": [],
            "end_effector_position": []}
        self._sensors: list[list[np.ndarray]] = [[] for _ in self._groups]
        self._taps: list[_CameraTap] = []
        if model.ncam > MAX_CAMERAS:
            self._notes.append(f"The robot has {model.ncam} cameras; the first {MAX_CAMERAS} are recorded.")
        try:
            for camera in range(min(model.ncam, MAX_CAMERAS)):
                self._taps.append(_CameraTap(model, camera, out_dir))
        except Exception:
            self.close()
            raise
        self._notes.extend(f"Camera {t.name!r} is recorded at {t.width} x {t.height}, not its model's size."
                           for t in self._taps if t.resized)

    def _kept_groups(self, groups: list[SensorGroup]) -> list[SensorGroup]:
        kept, columns = [], 0
        for group in groups:
            width = sum(r.width for r in group.sensors)
            if columns + width > MAX_SENSOR_COLUMNS:
                self._notes.append(f"Sensor values past the first {columns} are not recorded "
                                   f"(the limit is {MAX_SENSOR_COLUMNS} per sample).")
                break
            kept.append(group)
            columns += width
        return kept

    @property
    def samples(self) -> int:
        return len(self._state["time"])

    def sample(self, data: mujoco.MjData, q_target: np.ndarray) -> None:
        """Record the instant held in `data`. q_target is the joint setpoint the path asks for at this step.

        Never raises: a failure stops the recording (kept for `save` to report) and the run goes on untouched.
        """
        if self._failure is not None:
            return
        if self.samples >= MAX_SAMPLES:
            self._failure = f"The run is longer than {MAX_SAMPLES} samples"
            return
        try:
            self._take(data, q_target)
        except Exception as exc:  # noqa: BLE001 - a recording problem must not become the run's result
            self._failure = f"{type(exc).__name__}: {exc}"
            log.exception("Recording stopped at sample %d", self.samples)

    def _take(self, data: mujoco.MjData, q_target: np.ndarray) -> None:
        adapter, scratch = self.adapter, self._scratch
        mujoco.mj_copyData(scratch, adapter.model, data)
        mujoco.mj_forward(adapter.model, scratch)
        row = {
            "time": np.array([scratch.time]),
            "joint_position": scratch.qpos[adapter.qpos_idx].copy(),
            "joint_velocity": scratch.qvel[adapter.dof_idx].copy(),
            "joint_target": np.array(q_target, dtype=float),
            "command": scratch.ctrl[adapter.actuator_idx].copy(),
            "end_effector_position": scratch.site_xpos[adapter.ee_site_id].copy(),
        }
        sensors = [np.concatenate([scratch.sensordata[r.address:r.address + r.width] for r in group.sensors])
                   for group in self._groups]
        for tap in self._taps:
            tap.capture(scratch)
        # Stored only once every part of the sample exists, so the streams and the clips never differ in length.
        for key, values in row.items():
            self._state[key].append(values)
        for rows, values in zip(self._sensors, sensors, strict=True):
            rows.append(values)

    # ------------------------------------------------------------------ saving
    def _state_streams(self) -> list[RecordedStream]:
        adapter, model = self.adapter, self.adapter.model
        joints = [j.name for j in adapter.joints]
        ids = [j.joint_id for j in adapter.joints]
        position, velocity = _joint_units(model, ids, "rad", "m"), _joint_units(model, ids, "rad/s", "m/s")
        return [
            RecordedStream(key="time", kind="time", name="Simulated time", labels=["t"], units=["s"]),
            RecordedStream(key="joint_position", kind="joint_position", name="Joint positions", labels=joints,
                           units=position),
            RecordedStream(key="joint_velocity", kind="joint_velocity", name="Joint velocities", labels=joints,
                           units=velocity),
            RecordedStream(key="joint_target", kind="joint_target", name="Joint targets the path asked for",
                           labels=joints, units=position),
            RecordedStream(key="command", kind="command", name="Commands sent to the motors",
                           labels=[a.name for a in adapter.actuators], units=position),
            RecordedStream(key="end_effector_position", kind="end_effector_position",
                           name="End-effector position in the world frame", labels=list(AXES), units=["m"] * 3),
        ]

    def _sensor_streams(self) -> list[RecordedStream]:
        model = self.adapter.model
        return [RecordedStream(
            key=f"sensor_{i}", kind="sensor", name=group.name, instrument_kind=group.kind,
            labels=[label for r in group.sensors for label in _reading_labels(r)],
            units=[unit for r in group.sensors for unit in _reading_units(model, r)],
        ) for i, group in enumerate(self._groups)]

    def _cameras(self, observer: ObserverClip | None) -> list[RecordedCamera]:
        own = [RecordedCamera(name=t.name, role="robot_camera", mounted_on=t.mounted_on, width=t.width,
                              height=t.height, frames=t.frames, fps=VIDEO_FPS, url=artifact_url(t.path))
               for t in self._taps]
        if observer is None:
            return own
        return [RecordedCamera(name="observer", role="observer", mounted_on="world", width=observer.width,
                               height=observer.height, frames=observer.frames, fps=VIDEO_FPS, url=observer.url), *own]

    def discard(self) -> None:
        """Remove everything this recorder wrote (after a failure, or for a run that keeps no recording)."""
        for tap in self._taps:
            tap.discard()
        for name in (DATA_FILE, MANIFEST_FILE):
            (self.out_dir / name).unlink(missing_ok=True)

    def save(self, run_id: str, success: bool, observer: ObserverClip | None = None) -> RunRecording:
        """Write the arrays and the manifest beside the camera clips; returns the manifest.

        Raises RecordingFailed, leaving no files, if sampling failed, nothing was sampled or a file cannot be written.
        """
        try:
            if self._failure is not None:
                raise RecordingFailed(self._failure)
            if self.samples == 0:
                raise RecordingFailed("No samples recorded")
            return self._write(run_id, success, observer)
        except RecordingFailed:
            self.discard()
            raise
        except Exception as exc:  # noqa: BLE001 - reported as a missing recording, never as the run's result
            self.discard()
            raise RecordingFailed(f"{type(exc).__name__}: {exc}") from exc

    def _write(self, run_id: str, success: bool, observer: ObserverClip | None) -> RunRecording:
        self.out_dir.mkdir(parents=True, exist_ok=True)
        for tap in self._taps:
            tap.finish()
        arrays = {key: np.stack(rows) for key, rows in self._state.items()}
        arrays.update({f"sensor_{i}": np.stack(rows) for i, rows in enumerate(self._sensors)})
        np.savez_compressed(self.out_dir / DATA_FILE, **arrays)
        cameras = self._cameras(observer)
        stamps = arrays["time"][:, 0]
        gaps = np.diff(stamps)
        manifest = RunRecording(
            run_id=run_id, robot_id=self.adapter.decl.robot_id, success=success,
            simulator=f"MuJoCo {mujoco.__version__}", timestep_s=float(self.adapter.model.opt.timestep),
            samples=self.samples, duration_s=float(stamps[-1] - stamps[0]),
            rate_hz=round(float(1.0 / np.median(gaps)), 2) if len(gaps) else 0.0,
            streams=[*self._state_streams(), *self._sensor_streams()], cameras=cameras,
            data_url=artifact_url(self.out_dir / DATA_FILE),
            notes=[*self._notes, *([CLIP_NOTE] if cameras else [])])
        (self.out_dir / MANIFEST_FILE).write_text(manifest.model_dump_json(indent=1), encoding="utf-8")
        log.info("Run %s: recorded %d samples, %d streams, %d cameras", run_id, manifest.samples,
                 len(manifest.streams), len(cameras))
        return manifest

    def close(self) -> None:
        """Release the cameras' renderers. What was sampled stays, so `save` may come after."""
        for tap in self._taps:
            tap.close()

    def __enter__(self) -> EpisodeRecorder:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


def record_outcome(episode: EpisodeRecorder, run_id: str, success: bool,
                   observer: ObserverClip | None = None) -> tuple[dict, dict]:
    """(entries for the run's results, entries for its artifacts) after saving the episode with the run's verdict.

    A recording that failed adds `recording_error` to the results and no artifact; the run itself is unaffected.
    """
    try:
        manifest = episode.save(run_id, success, observer)
    except RecordingFailed as exc:
        log.error("Run %s has no recording: %s", run_id, exc)
        return {"recording_error": str(exc)}, {}
    return ({"recording": manifest.summary()},
            {"recording": artifact_url(episode.out_dir / MANIFEST_FILE), "recording_data": manifest.data_url})
