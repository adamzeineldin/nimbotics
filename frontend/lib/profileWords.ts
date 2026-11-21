// Plain words for a robot profile (backend models/robot_profile.py). No imports, so `node --test` can load it
// without the Next toolchain.

/** The parts of a wheel these words need. */
export interface WheelLike {
  radius_m: number | null;
  driven: boolean;
  swivel_joint: string | null;
  steer_joint: string | null;
  /** Free rollers round the rim (an omni or mecanum wheel); absent from an engine older than this field. */
  rollers?: number;
}

/** The parts of a limb these words need. */
export interface LimbLike {
  tool_body: string;
  joints: string[];
  /** The limb this one hangs from (a torso's arms, a hand's fingers). */
  carried_by?: string | null;
}

/** The parts of an instrument these words need. */
export interface InstrumentLike {
  kind: string;
  name: string;
  mounted_on: string;
  targets: string[];
  simulated: boolean;
  details: Record<string, number | string>;
}

/** The parts of a profile the headline needs. */
export interface ProfileLike {
  kind: string;
  moving_joints: number;
  wheels: WheelLike[];
  instruments: InstrumentLike[];
}

const KIND_LABELS: Record<string, string> = {
  arm: "Arm",
  multi_limb: "Several limbs",
  mobile_base: "Mobile base",
  mobile_manipulator: "Mobile base with an arm",
  legged: "Legged robot",
  aerial: "Flying robot",
  other: "Other robot",
};

const INSTRUMENT_LABELS: Record<string, string> = {
  imu: "IMU",
  range: "Range sensor (lidar)",
  camera: "Camera",
  joint_state: "Joint sensors",
  force_torque: "Force and torque",
  contact: "Touch",
  pose: "Position tracking",
  gps: "GPS",
  other: "Other sensor",
};

const NO_ARM_STATUS = 422;
const NO_ARM_START = "No arm of";
const NO_ARM_OFFER = "model only";

function count(n: number, one: string, many: string = `${one}s`): string {
  return `${n} ${n === 1 ? one : many}`;
}

/** "mobile_base" → "Mobile base"; a kind this page does not know yet is just a "Robot". */
export function kindLabel(kind: string): string {
  return KIND_LABELS[kind] ?? "Robot";
}

/** One line for a card: what it is, how it moves, what it carries. */
export function profileHeadline(profile: ProfileLike): string {
  const driven = profile.wheels.filter((w) => w.driven).length;
  const moves = profile.wheels.length > 0
    ? `${count(profile.wheels.length, "wheel")} (${driven} driven)`
    : count(profile.moving_joints, "joint");
  const carries = profile.instruments.length > 0 ? [count(profile.instruments.length, "instrument")] : [];
  return [kindLabel(profile.kind), moves, ...carries].join(" · ");
}

/** "driven · radius 0.30 m", "caster · radius 0.07 m". */
export function wheelLine(wheel: WheelLike): string {
  const role = wheel.swivel_joint ? "caster" : wheel.driven ? "driven" : "free-rolling";
  const steered = wheel.steer_joint ? ", steered" : "";
  const size = wheel.radius_m === null ? "radius not known" : `radius ${wheel.radius_m.toFixed(2)} m`;
  const rollers = wheel.rollers ? [count(wheel.rollers, "roller")] : [];
  return [`${role}${steered}`, size, ...rollers].join(" · ");
}

/** "torso_5 (6 joints)", "left_hand (7 joints, on torso_5)". */
export function limbLine(limb: LimbLike): string {
  const carried = limb.carried_by ? `, on ${limb.carried_by}` : "";
  return `${limb.tool_body} (${count(limb.joints.length, "joint")}${carried})`;
}

function instrumentSize(instrument: InstrumentLike): string | null {
  const { beams, width, height } = instrument.details;
  if (instrument.kind === "range" && typeof beams === "number") return count(beams, "beam");
  if (instrument.kind === "camera" && typeof width === "number" && typeof height === "number") return `${width}×${height}`;
  if (instrument.kind === "joint_state") return count(instrument.targets.length, "joint");
  return null;
}

/** "Camera · front_cam on chassis · 640×480"; a declared one says it is not simulated. */
export function instrumentLine(instrument: InstrumentLike): string {
  const label = INSTRUMENT_LABELS[instrument.kind] ?? INSTRUMENT_LABELS.other;
  const mount = instrument.mounted_on && instrument.mounted_on !== instrument.name ? ` on ${instrument.mounted_on}` : "";
  const where = instrument.kind === "joint_state" ? [] : [`${instrument.name}${mount}`];
  const size = instrumentSize(instrument);
  const declared = instrument.simulated ? [] : ["declared in the URDF, not simulated"];
  return [label, ...where, ...(size ? [size] : []), ...declared].join(" · ");
}

/** The engine refused an upload only because the robot has no arm: it can still be stored as a model. */
export function isNoArmRefusal(status: number, message: string): boolean {
  return status === NO_ARM_STATUS && message.startsWith(NO_ARM_START) && message.includes(NO_ARM_OFFER);
}
