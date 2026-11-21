// Run with `npm test` (node --test; Node strips the types).
import assert from "node:assert/strict";
import { test } from "node:test";
import { readRecording, recordingHeadline, streamLine } from "./recordingWords.ts";

const summary = {
  samples: 216, rate_hz: 29.41, duration_s: 7.31, success: true, notes: [],
  streams: [
    { name: "Simulated time", kind: "time", width: 1, instrument_kind: null },
    { name: "Joint positions", kind: "joint_position", width: 6, instrument_kind: null },
    { name: "wrist_imu", kind: "sensor", width: 6, instrument_kind: "imu" },
  ],
  cameras: [
    { name: "observer", role: "observer", mounted_on: "world", width: 960, height: 540, frames: 216, url: "/artifacts/runs/r/motion.mp4" },
    { name: "wrist_cam", role: "robot_camera", mounted_on: "flange", width: 160, height: 120, frames: 216, url: "/artifacts/runs/r/camera_0_wrist_cam.mp4" },
  ],
};

test("a run's recording summary is read, and anything else is not a recording", () => {
  assert.deepEqual(readRecording({ recording: summary }), summary);
  assert.equal(readRecording({}), null);
  assert.equal(readRecording({ recording: "yes" }), null);
  assert.equal(readRecording({ recording: { ...summary, samples: "many" } }), null);
  assert.equal(readRecording({ recording: { ...summary, streams: [{ name: 3 }] } }), null);
  assert.equal(readRecording({ recording: { ...summary, cameras: [{ ...summary.cameras[0], url: "https://elsewhere.example/x.mp4" }] } }), null);
});

test("the headline says how much was recorded and that it is simulation data", () => {
  assert.equal(recordingHeadline(summary), "216 samples over 7.3 s (29 per second) · 3 streams · 2 cameras · simulation data");
  assert.equal(recordingHeadline({ ...summary, samples: 1, cameras: [summary.cameras[0]], streams: [summary.streams[0]] }),
    "1 sample over 7.3 s (29 per second) · 1 stream · 1 camera · simulation data");
});

test("a stream line names what it holds and how many values per sample", () => {
  assert.equal(streamLine(summary.streams[1]), "Joint positions · 6 values");
  assert.equal(streamLine(summary.streams[0]), "Simulated time · 1 value");
  assert.equal(streamLine(summary.streams[2]), "wrist_imu (IMU) · 6 values");
  assert.equal(streamLine({ name: "joint sensors", kind: "sensor", width: 1, instrument_kind: "joint_state" }), "joint sensors · 1 value");
});
