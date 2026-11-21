import { instrumentLine, kindLabel, limbLine, wheelLine } from "@/lib/profileWords";
import type { RobotProfile } from "@/lib/types";

const DRIVE_WORDS: Record<NonNullable<RobotProfile["drive"]>, string> = {
  differential: "two driven wheels on one axle (differential drive)",
  multi_wheel: "three or more driven wheels, no steering joint",
  omni: "three or more driven wheels that can move it sideways (omni or mecanum)",
  steered: "steered wheels",
  unknown: "drive layout not known from the model",
};

const BASE_WORDS: Record<RobotProfile["base"]["mobility"], string> = {
  fixed: "fixed to the world",
  floating: "free to move",
  planar: "slides across the floor",
};

const MOTOR_LIMIT = 8;
/** The backend's base body when a URDF's base link was merged into the world; its mass is then not in the total. */
const MERGED_BASE = "world";

interface ProfileSummaryProps {
  profile: RobotProfile;
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <>
      <dt className="text-ink-3">{label}</dt>
      <dd className="min-w-0 break-words">{children}</dd>
    </>
  );
}

/** What a robot is and what it carries, as read from its model: base, wheels, motors and instruments. */
export function ProfileSummary({ profile }: ProfileSummaryProps) {
  const { base, wheels, limbs, actuators, instruments } = profile;
  const motors = actuators.slice(0, MOTOR_LIMIT);
  return (
    <div className="space-y-2 text-xs text-ink-2">
      <dl className="grid grid-cols-[5.5rem_1fr] gap-x-3 gap-y-1.5">
        <Row label="Kind"><span title={profile.kind_reasons.join(" ")}>{kindLabel(profile.kind)}</span></Row>
        <Row label="Base"><span className="font-mono">{base.body}</span> · {BASE_WORDS[base.mobility]}</Row>
        {profile.drive && <Row label="Drive">{DRIVE_WORDS[profile.drive]}</Row>}
        {wheels.length > 0 && (
          <Row label="Wheels">
            <ul className="space-y-0.5">
              {wheels.map((w) => <li key={w.joint}><span className="font-mono">{w.joint}</span> · {wheelLine(w)}</li>)}
            </ul>
          </Row>
        )}
        {limbs.length > 0 && (
          <Row label="Limbs">
            {limbs.map(limbLine).join(", ")}
          </Row>
        )}
        <Row label="Motors">
          {actuators.length === 0 ? "none in the model" : (
            <>
              {motors.map((a) => `${a.name} (${a.kind})`).join(", ")}
              {actuators.length > motors.length && ` and ${actuators.length - motors.length} more`}
            </>
          )}
        </Row>
        <Row label="Instruments">
          {instruments.length === 0 ? "none in the model" : (
            <ul className="space-y-0.5">
              {instruments.map((i) => <li key={`${i.source}:${i.kind}:${i.name}`}>{instrumentLine(i)}</li>)}
            </ul>
          )}
        </Row>
        <Row label="Mass">
          {profile.mass_kg.toFixed(1)} kg in the model
          {base.body === MERGED_BASE && " (moving parts only: the base was merged into the world)"}
        </Row>
      </dl>
      {profile.read_from === "prepared_model" && (
        <p className="text-ink-3">Read from the simplified copy that runs tasks, so parts that were held still are missing. Upload it again to capture the whole robot.</p>
      )}
      {profile.notes.length > 0 && (
        <ul className="list-disc space-y-0.5 pl-5 text-ink-3">{profile.notes.map((n) => <li key={n}>{n}</li>)}</ul>
      )}
    </div>
  );
}
