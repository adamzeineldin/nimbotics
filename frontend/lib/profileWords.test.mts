// Run with `npm test` (node --test; Node strips the types).
import assert from "node:assert/strict";
import { test } from "node:test";
import { instrumentLine, isNoArmRefusal, kindLabel, limbLine, profileHeadline, wheelLine } from "./profileWords.ts";

const instrument = (over: object) => ({
  kind: "imu", name: "imu", mounted_on: "chassis", channel_count: 2, targets: [], source: "model", simulated: true,
  details: {}, ...over,
});
const wheel = (over: object) => ({ radius_m: 0.3, driven: true, swivel_joint: null, steer_joint: null, ...over });
const chair = {
  kind: "mobile_base", drive: "differential", moving_joints: 6,
  wheels: [wheel({}), wheel({}), wheel({ radius_m: 0.07, driven: false, swivel_joint: "caster_left_swivel" }),
    wheel({ radius_m: 0.07, driven: false, swivel_joint: "caster_right_swivel" })],
  instruments: [instrument({}), instrument({ kind: "camera", name: "front_cam" })],
};

test("every kind has a plain name, and an unknown one is not shown raw", () => {
  assert.equal(kindLabel("mobile_base"), "Mobile base");
  assert.equal(kindLabel("mobile_manipulator"), "Mobile base with an arm");
  assert.equal(kindLabel("aerial"), "Flying robot");
  assert.equal(kindLabel("something_new"), "Robot");
});

test("the headline says what the robot is, how it drives and what it carries", () => {
  assert.equal(profileHeadline(chair), "Mobile base · 4 wheels (2 driven) · 2 instruments");
  assert.equal(profileHeadline({ kind: "arm", moving_joints: 7, wheels: [], instruments: [] }), "Arm · 7 joints");
});

test("a wheel line says its size and whether it is driven, a caster or steered", () => {
  assert.equal(wheelLine(wheel({})), "driven · radius 0.30 m");
  assert.equal(wheelLine(wheel({ radius_m: 0.07, driven: false, swivel_joint: "s" })), "caster · radius 0.07 m");
  assert.equal(wheelLine(wheel({ steer_joint: "steer" })), "driven, steered · radius 0.30 m");
  assert.equal(wheelLine(wheel({ radius_m: null, driven: false })), "free-rolling · radius not known");
});

test("an instrument line names the device, where it sits and its size", () => {
  assert.equal(instrumentLine(instrument({})), "IMU · imu on chassis");
  assert.equal(instrumentLine(instrument({ kind: "range", name: "lidar", mounted_on: "lidar", details: { beams: 8 } })),
    "Range sensor (lidar) · lidar · 8 beams");
  assert.equal(instrumentLine(instrument({ kind: "camera", name: "front_cam", details: { width: 640, height: 480 } })),
    "Camera · front_cam on chassis · 640×480");
  assert.equal(instrumentLine(instrument({ kind: "joint_state", name: "joint sensors", mounted_on: "", targets: ["a", "b"] })),
    "Joint sensors · 2 joints");
  assert.equal(instrumentLine(instrument({ kind: "gps", name: "fix", mounted_on: "base_link", source: "urdf_gazebo", simulated: false })),
    "GPS · fix on base_link · declared in the URDF, not simulated");
});

test("only the engine's no-arm refusal is taken as one", () => {
  assert.equal(isNoArmRefusal(422, "No arm of 3 to 10 joints was found (the longest limb has 2). You can keep it as a model only."), true);
  assert.equal(isNoArmRefusal(422, "MuJoCo could not load the model: bad mesh"), false);
  assert.equal(isNoArmRefusal(409, "No arm of 3 to 10 joints was found"), false);
  assert.equal(isNoArmRefusal(422, "No arm of 3 to 10 joints was found: every limb that long is a leg the robot stands on. You can keep it as a model only."), true);
});

test("a wheel with rollers says how many, and a limb says what carries it", () => {
  assert.equal(wheelLine({ radius_m: 0.035, driven: true, swivel_joint: null, steer_joint: null, rollers: 20 }), "driven · radius 0.04 m · 20 rollers");
  assert.equal(wheelLine({ radius_m: 0.3, driven: true, swivel_joint: null, steer_joint: null, rollers: 0 }), "driven · radius 0.30 m");
  assert.equal(limbLine({ tool_body: "torso_5", joints: ["a", "b", "c"] }), "torso_5 (3 joints)");
  assert.equal(limbLine({ tool_body: "left_hand", joints: ["a", "b", "c", "d"], carried_by: "torso_5" }), "left_hand (4 joints, on torso_5)");
  assert.equal(limbLine({ tool_body: "tool", joints: ["a"], carried_by: null }), "tool (1 joint)");
});
