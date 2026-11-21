// Read and word a run's recording summary (backend models/recording.py, RunRecording.summary). No imports, so
// `node --test` can load it without the Next toolchain.

export interface RecordedStreamSummary {
  name: string;
  kind: string;
  width: number;
  instrument_kind: string | null;
}

export interface RecordedCameraSummary {
  name: string;
  role: string;
  mounted_on: string;
  width: number;
  height: number;
  frames: number;
  url: string;
}

export interface RecordingSummary {
  samples: number;
  rate_hz: number;
  duration_s: number;
  success: boolean;
  streams: RecordedStreamSummary[];
  cameras: RecordedCameraSummary[];
  notes: string[];
}

const ARTIFACT_PREFIX = "/artifacts/";
const INSTRUMENT_NAMES: Record<string, string> = {
  imu: "IMU", range: "range sensor", camera: "camera", joint_state: "joint sensors", force_torque: "force and torque",
  contact: "touch", pose: "position tracking", gps: "GPS", other: "sensor",
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isCount(value: unknown): value is number {
  return typeof value === "number" && Number.isFinite(value) && value >= 0;
}

function isStream(value: unknown): value is RecordedStreamSummary {
  return isRecord(value) && typeof value.name === "string" && typeof value.kind === "string" && isCount(value.width)
    && (value.instrument_kind === null || typeof value.instrument_kind === "string");
}

/** A camera clip is only shown from this engine's own artifact folder, never from an address the record names. */
function isCamera(value: unknown): value is RecordedCameraSummary {
  return isRecord(value) && typeof value.name === "string" && typeof value.role === "string"
    && typeof value.mounted_on === "string" && isCount(value.width) && isCount(value.height) && isCount(value.frames)
    && typeof value.url === "string" && value.url.startsWith(ARTIFACT_PREFIX);
}

/** The recording summary stored in a run's results, or null when the run has none (or it is not shaped like one). */
export function readRecording(results: Record<string, unknown>): RecordingSummary | null {
  const r = results.recording;
  if (!isRecord(r) || !isCount(r.samples) || !isCount(r.rate_hz) || !isCount(r.duration_s) || typeof r.success !== "boolean") return null;
  if (!Array.isArray(r.streams) || !r.streams.every(isStream) || !Array.isArray(r.cameras) || !r.cameras.every(isCamera)) return null;
  const notes = Array.isArray(r.notes) ? r.notes.filter((n): n is string => typeof n === "string") : [];
  return {
    samples: r.samples, rate_hz: r.rate_hz, duration_s: r.duration_s, success: r.success,
    streams: r.streams, cameras: r.cameras, notes,
  };
}

function count(n: number, one: string, many: string = `${one}s`): string {
  return `${n} ${n === 1 ? one : many}`;
}

/** "216 samples over 7.3 s (29 per second) · 9 streams · 2 cameras · simulation data". */
export function recordingHeadline(recording: RecordingSummary): string {
  return [
    `${count(recording.samples, "sample")} over ${recording.duration_s.toFixed(1)} s (${Math.round(recording.rate_hz)} per second)`,
    count(recording.streams.length, "stream"),
    count(recording.cameras.length, "camera"),
    "simulation data",
  ].join(" · ");
}

/** "wrist_imu (IMU) · 6 values". */
export function streamLine(stream: RecordedStreamSummary): string {
  const label = stream.instrument_kind ? INSTRUMENT_NAMES[stream.instrument_kind] ?? INSTRUMENT_NAMES.other : "";
  // The joint-sensor group is already named for what it is.
  const instrument = label && label.toLowerCase() !== stream.name.toLowerCase() ? ` (${label})` : "";
  return `${stream.name}${instrument} · ${count(stream.width, "value")}`;
}
