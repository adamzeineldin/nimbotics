"use client";

import { useEffect, useRef, useState } from "react";
import { apiFetch, startMotionCheck, subscribeRun } from "@/lib/api";
import { useBase } from "@/lib/backend";
import type { Health, RunEvent, RunRecord } from "@/lib/types";
import { useApi } from "@/lib/useApi";
import { siteSimulates } from "@/lib/workspacePick";
import { WorkspaceGate } from "./lab/WorkspaceGate";
import { EventLog, RunEvidence } from "./RunEvidence";
import { ErrorNote, Panel } from "./ui";

/**
 * The motion check where simulation runs. On a site that simulates it is just there; on the Library it starts with a
 * button, because this sits on every robot's page and looking at a robot must not reach for the engine (D106).
 */
export function LiveMotionCheck({ robotId, robotName }: { robotId: string; robotName: string }) {
  const site = useApi<Health>("/api/health");
  const [asked, setAsked] = useState(false);
  if (site.loading) return null;
  if (siteSimulates(site.data)) return <MotionCheckPanel robotId={robotId} robotName={robotName} />;
  if (asked) return <WorkspaceGate compact><MotionCheckPanel robotId={robotId} robotName={robotName} /></WorkspaceGate>;
  return (
    <Panel title="Live motion check" right={
      <button type="button" onClick={() => setAsked(true)}
        className="border border-accent-dim bg-accent/15 px-3 py-1.5 text-sm font-medium text-accent transition-colors hover:bg-accent/25">
        Run on my computer
      </button>
    }>
      <p className="text-xs text-ink-3">Runs in the Nimbotics engine on your computer, on the {robotName} there.</p>
    </Panel>
  );
}

export function MotionCheckPanel({ robotId, robotName, onFinished }: {
  robotId: string; robotName: string; onFinished?: () => void;
}) {
  const base = useBase();
  const [events, setEvents] = useState<RunEvent[]>([]);
  const [run, setRun] = useState<RunRecord | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const unsubscribe = useRef<(() => void) | null>(null);

  useEffect(() => () => unsubscribe.current?.(), []);

  async function start() {
    setBusy(true);
    setError(null);
    setRun(null);
    setEvents([]);
    try {
      const queued = await startMotionCheck(robotId, undefined, base);
      unsubscribe.current = subscribeRun(
        queued.run_id,
        (ev) => setEvents((prev) => [...prev, ev]),
        async () => {
          try {
            setRun(await apiFetch<RunRecord>(`/api/runs/${queued.run_id}`, undefined, base));
            onFinished?.();
          } catch (e) {
            setError((e as Error).message);
          } finally {
            setBusy(false);
          }
        },
        base,
      );
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  }

  return (
    <Panel title="Live motion check" right={
      <button onClick={start} disabled={busy}
        className="border border-accent-dim bg-accent/15 px-3 py-1.5 text-sm font-medium text-accent transition-colors hover:bg-accent/25 disabled:cursor-wait disabled:opacity-50">
        {busy ? "Running in MuJoCo…" : `Run on ${robotName}`}
      </button>
    }>
      <p className="mb-3 text-xs text-ink-3">
        Jogs the first arm joint, returns home, solves position IK to a fixed target, executes through the
        robot&apos;s own position servos in MuJoCo, and verifies endpoint error, contacts and joint limits.
        No obstacle: this is a capability check, not a skill.
      </p>
      {error && <ErrorNote message={error} />}
      {events.length > 0 && <div className="mb-4"><EventLog events={events} /></div>}
      {run && <RunEvidence run={run} />}
    </Panel>
  );
}
