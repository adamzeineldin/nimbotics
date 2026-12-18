"use client";

import { instrumentLine } from "@/lib/profileWords";
import { observationGuidance, summarizeSensors } from "@/lib/sensorWiring";
import type { RobotSummary } from "@/lib/types";
import { Badge } from "../ui";

interface SensorBarProps {
  robot: RobotSummary;
}

/**
 * Quiet strip in the Lab showing what onboard sensors and cameras the selected arm actually carries in its model,
 * and whether those observations are simulated for recording vs missing for closed-loop policy deployment.
 */
export function SensorBar({ robot }: SensorBarProps) {
  const summary = summarizeSensors(robot.instruments);
  const guidance = observationGuidance(robot.instruments);
  return (
    <section aria-label={`${robot.short_name} sensors and recording`} className="rounded-[var(--radius)] border border-line bg-panel/70 px-4 py-3 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-medium text-ink">{robot.short_name} sensors</span>
          <Badge tone={guidance.status === "ready" ? "good" : "warn"}>{guidance.headline}</Badge>
        </div>
        <span className="text-ink-3">
          {summary.simulated.length > 0
            ? `${summary.simulated.length} simulated · recorded every run`
            : "Joint state, commands & observer camera recorded"}
        </span>
      </div>
      {(summary.simulated.length > 0 || summary.declaredOnly.length > 0) && (
        <ul className="mt-2 flex flex-wrap gap-1.5" aria-label="Onboard instruments">
          {summary.simulated.map((i) => (
            <li key={`sim:${i.kind}:${i.name}`} className="rounded-full bg-panel-2 px-2.5 py-0.5 font-mono text-[11px] text-ink-2">
              {instrumentLine(i)}
            </li>
          ))}
          {summary.declaredOnly.map((i) => (
            <li key={`dec:${i.kind}:${i.name}`} className="rounded-full border border-dashed border-line-strong px-2.5 py-0.5 font-mono text-[11px] text-ink-3">
              {instrumentLine(i)}
            </li>
          ))}
        </ul>
      )}
      <p className="mt-2 text-ink-3">{guidance.detail}</p>
    </section>
  );
}
