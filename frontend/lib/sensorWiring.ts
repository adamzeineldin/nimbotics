// Pure helpers for arm sensor wiring and observation readiness in the Lab. No imports, so `node --test` can load
// it directly without the Next toolchain.

import type { InstrumentLike } from "./profileWords";
import type { RecordingSummary } from "./recordingWords";

const PERCEPTION_KINDS = new Set(["camera", "range"]);
const CONTACT_KINDS = new Set(["force_torque", "contact"]);

const KIND_WORD: Record<string, string> = {
  imu: "IMU",
  range: "range sensor",
  camera: "camera",
  joint_state: "joint sensors",
  force_torque: "force/torque",
  contact: "touch",
  pose: "pose",
  gps: "GPS",
  other: "sensor",
};

export interface SensorSummary {
  simulated: InstrumentLike[];
  declaredOnly: InstrumentLike[];
  cameras: InstrumentLike[];
  otherSensors: InstrumentLike[];
  hasPerception: boolean;
  hasContactSensing: boolean;
}

export interface ObservationGuidance {
  status: "ready" | "no_perception";
  headline: string;
  detail: string;
}

function count(n: number, one: string, many: string = `${one}s`): string {
  return `${n} ${n === 1 ? one : many}`;
}

function uniqueKinds(list: InstrumentLike[]): string[] {
  return [...new Set(list.map((i) => i.kind))].sort();
}

function formatKinds(kinds: string[]): string {
  return kinds.map((k) => KIND_WORD[k] ?? KIND_WORD.other).join(", ");
}

/** Group an arm's model instruments into simulated vs declared-only, cameras vs other sensors, and perception status. */
export function summarizeSensors(instruments: InstrumentLike[] | undefined): SensorSummary {
  const all = instruments ?? [];
  const simulated = all.filter((i) => i.simulated);
  const declaredOnly = all.filter((i) => !i.simulated);
  const cameras = simulated.filter((i) => i.kind === "camera");
  const otherSensors = simulated.filter((i) => i.kind !== "camera");
  return {
    simulated,
    declaredOnly,
    cameras,
    otherSensors,
    hasPerception: simulated.some((i) => PERCEPTION_KINDS.has(i.kind)),
    hasContactSensing: simulated.some((i) => CONTACT_KINDS.has(i.kind)),
  };
}

/** Quiet second line for a robot in the Lab menu: joints plus what onboard cameras/sensors it carries. */
export function robotMenuDetail(dof: number, instruments: InstrumentLike[] | undefined): string {
  const s = summarizeSensors(instruments);
  const parts = [count(dof, "joint")];
  if (s.cameras.length > 0) parts.push(count(s.cameras.length, "camera"));
  if (s.otherSensors.length > 0) parts.push(count(s.otherSensors.length, "sensor"));
  if (s.cameras.length === 0 && s.otherSensors.length === 0) {
    parts.push(s.declaredOnly.length > 0 ? `${count(s.declaredOnly.length, "declared sensor")} (not sim)` : "no onboard sensors");
  }
  return parts.join(" · ");
}

/** Honest observation status for the picked arm in the Lab: what simulation records vs what a real policy needs. */
export function observationGuidance(instruments: InstrumentLike[] | undefined): ObservationGuidance {
  const s = summarizeSensors(instruments);
  const declaredNote = s.declaredOnly.length > 0
    ? ` Also declares ${count(s.declaredOnly.length, "URDF sensor")} that MuJoCo does not simulate.`
    : "";
  if (s.hasPerception) {
    const names = formatKinds(uniqueKinds(s.simulated));
    return {
      status: "ready",
      headline: "Onboard perception wired",
      detail: `Runs record joint state, motor commands, the observer camera, and this arm's simulated ${names}.${declaredNote}`,
    };
  }
  if (s.otherSensors.length > 0) {
    const names = formatKinds(uniqueKinds(s.otherSensors));
    return {
      status: "no_perception",
      headline: "No onboard camera or range sensor",
      detail: `Records joint state, motor commands, ${names}, and the observer camera. Simulation plans from task geometry; a closed-loop policy on varying layouts would still need a camera or range sensor.${declaredNote}`,
    };
  }
  return {
    status: "no_perception",
    headline: "No onboard sensors or cameras",
    detail: `Simulation plans from task geometry and records joint state, motor commands, and the observer camera. A closed-loop policy running on varying layouts would need a camera or range sensor.${declaredNote}`,
  };
}

/** Plain comparison of teacher vs learner onboard sensors before an adapt run; null when there is no difference to flag. */
export function transferSensorNote(
  sourceName: string,
  sourceInstruments: InstrumentLike[] | undefined,
  targetName: string,
  targetInstruments: InstrumentLike[] | undefined,
): string | null {
  const srcKinds = uniqueKinds(summarizeSensors(sourceInstruments).simulated);
  const tgtKinds = uniqueKinds(summarizeSensors(targetInstruments).simulated);
  const tgtSet = new Set(tgtKinds);
  const srcSet = new Set(srcKinds);
  const missing = srcKinds.filter((k) => !tgtSet.has(k));
  const gained = tgtKinds.filter((k) => !srcSet.has(k));
  if (missing.length > 0) {
    return `Sensor mismatch: the ${sourceName} carries ${formatKinds(srcKinds)}, while the ${targetName} lacks ${formatKinds(missing)}. Simulation adapts from task geometry, but a policy trained on ${sourceName}'s observations would miss those streams here.`;
  }
  if (gained.length > 0) {
    return `The ${targetName} carries ${formatKinds(gained)} that the ${sourceName} did not; those streams will be recorded when the ${targetName} runs.`;
  }
  return null;
}

/** True when a run's recording captured at least one onboard robot camera or model sensor stream. */
export function hasRobotSensorData(recording: RecordingSummary | null): boolean {
  if (!recording) return false;
  return recording.cameras.some((c) => c.role === "robot_camera")
    || recording.streams.some((s) => s.kind === "sensor");
}
