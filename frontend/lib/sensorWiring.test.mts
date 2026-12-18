import assert from "node:assert/strict";
import { describe, it } from "node:test";
import type { InstrumentLike } from "./profileWords.ts";
import type { RecordingSummary } from "./recordingWords.ts";
import {
  hasRobotSensorData,
  observationGuidance,
  robotMenuDetail,
  summarizeSensors,
  transferSensorNote,
} from "./sensorWiring.ts";

function inst(overrides: Partial<InstrumentLike> = {}): InstrumentLike {
  return {
    kind: "imu",
    name: "wrist_imu",
    mounted_on: "flange",
    targets: [],
    simulated: true,
    details: {},
    ...overrides,
  };
}

describe("summarizeSensors & robotMenuDetail", () => {
  it("groups cameras, sensors, and declared-only URDF sensors", () => {
    const summary = summarizeSensors([
      inst({ kind: "camera", name: "wrist_cam" }),
      inst({ kind: "imu", name: "wrist_imu" }),
      inst({ kind: "force_torque", name: "wrist_ft" }),
      inst({ kind: "range", name: "urdf_lidar", simulated: false }),
    ]);
    assert.equal(summary.cameras.length, 1);
    assert.equal(summary.otherSensors.length, 2);
    assert.equal(summary.declaredOnly.length, 1);
    assert.equal(summary.hasPerception, true);
    assert.equal(summary.hasContactSensing, true);
    assert.equal(robotMenuDetail(6, [
      inst({ kind: "camera", name: "wrist_cam" }),
      inst({ kind: "imu", name: "wrist_imu" }),
      inst({ kind: "force_torque", name: "wrist_ft" }),
    ]), "6 joints · 1 camera · 2 sensors");
  });

  it("handles bare arms and declared-only URDF arms honestly", () => {
    assert.equal(robotMenuDetail(7, []), "7 joints · no onboard sensors");
    assert.equal(robotMenuDetail(6, [inst({ kind: "camera", name: "c", simulated: false })]),
      "6 joints · 1 declared sensor (not sim)");
  });
});

describe("observationGuidance", () => {
  it("marks arms with simulated camera or range sensors as ready", () => {
    const cam = observationGuidance([inst({ kind: "camera", name: "wrist_cam" })]);
    assert.equal(cam.status, "ready");
    assert.match(cam.detail, /camera/);

    const lidar = observationGuidance([inst({ kind: "range", name: "flange" })]);
    assert.equal(lidar.status, "ready");
  });

  it("flags arms without onboard perception even when they have IMU or URDF-only cameras", () => {
    const bare = observationGuidance([]);
    assert.equal(bare.status, "no_perception");
    assert.match(bare.detail, /camera or range sensor/);

    const imuOnly = observationGuidance([
      inst({ kind: "imu", name: "wrist_imu" }),
      inst({ kind: "camera", name: "gazebo_cam", simulated: false }),
    ]);
    assert.equal(imuOnly.status, "no_perception");
    assert.match(imuOnly.detail, /IMU/);
    assert.match(imuOnly.detail, /does not simulate/);
  });
});

describe("transferSensorNote", () => {
  it("flags missing source sensor streams on a bare target", () => {
    const note = transferSensorNote(
      "Sensed arm",
      [inst({ kind: "camera", name: "wrist_cam" }), inst({ kind: "imu", name: "wrist_imu" })],
      "UR5e",
      [],
    );
    assert.ok(note);
    assert.match(note, /Sensor mismatch/);
    assert.match(note, /camera, IMU/);
  });

  it("notes new sensors on the target when transferring from a bare arm", () => {
    const note = transferSensorNote("Panda", [], "Gen3", [inst({ kind: "camera", name: "wrist" })]);
    assert.ok(note);
    assert.match(note, /Gen3 carries camera/);
  });

  it("returns null when both arms carry the same simulated sensor kinds", () => {
    assert.equal(transferSensorNote("Panda", [], "UR5e", []), null);
  });
});

describe("hasRobotSensorData", () => {
  const base: RecordingSummary = {
    samples: 50,
    rate_hz: 30,
    duration_s: 1.6,
    success: true,
    streams: [{ name: "Joint positions", kind: "joint_position", width: 6, instrument_kind: null }],
    cameras: [{ name: "observer", role: "observer", mounted_on: "world", width: 960, height: 540, frames: 50, url: "/artifacts/x.mp4" }],
    notes: [],
  };

  it("is false for observer-only joint-state recordings and true when robot cameras or sensors are present", () => {
    assert.equal(hasRobotSensorData(null), false);
    assert.equal(hasRobotSensorData(base), false);
    assert.equal(hasRobotSensorData({
      ...base,
      cameras: [...base.cameras, { name: "wrist", role: "robot_camera", mounted_on: "flange", width: 320, height: 240, frames: 50, url: "/artifacts/cam.mp4" }],
    }), true);
    assert.equal(hasRobotSensorData({
      ...base,
      streams: [...base.streams, { name: "wrist_imu", kind: "sensor", width: 6, instrument_kind: "imu" }],
    }), true);
  });
});
