"use client";

import Link from "next/link";
import { ENGINE_BASE } from "@/lib/api";

const REPO_URL = "https://github.com/adamzeineldin/agentnet.git";

/** How to get the engine running today: from the source, until there is an installer (DECISIONS.md D104 slice 4). */
export const ENGINE_STEPS: { what: string; command: string }[] = [
  { what: "Get the code (needs git and Python 3.11 or newer)", command: `git clone ${REPO_URL} && cd agentnet` },
  { what: "Install the engine and the robot models (a few minutes, once)", command: "make backend-deps models PYTHON=python3" },
  { what: "Start it, and leave it running while you use the Lab", command: "make engine" },
];

export function EngineSteps() {
  return (
    <ol className="space-y-3 text-left">
      {ENGINE_STEPS.map((s, i) => (
        <li key={s.command} className="space-y-1">
          <p className="text-sm text-ink-2">{i + 1}. {s.what}</p>
          <pre className="overflow-x-auto rounded-md bg-panel-2 px-3 py-2 font-mono text-xs text-ink">{s.command}</pre>
        </li>
      ))}
    </ol>
  );
}

/** Shown in the Lab when this site does not simulate and no engine answers on this computer. */
export function EngineNeeded({ onRecheck }: { onRecheck: () => void }) {
  return (
    <section aria-label="Start the Nimbotics engine" className="soft-card mx-auto max-w-xl space-y-5 p-8">
      <div className="space-y-2 text-center">
        <p className="eyebrow">Runs happen on your computer</p>
        <h1 className="text-[28px] font-light tracking-[-0.02em]">Start the Nimbotics engine</h1>
        <p className="text-sm text-ink-3">
          The Lab simulates every motion in MuJoCo before it trusts it. That work runs in the engine on your own
          computer, and your runs stay there.
        </p>
      </div>
      <EngineSteps />
      <div className="flex flex-col items-center gap-2">
        <p className="animate-pulse text-xs text-ink-3">
          Looking for the engine at <span className="font-mono">{ENGINE_BASE}</span>…
        </p>
        <button type="button" onClick={onRecheck} className="button-secondary">Check again</button>
        <Link href="/engine" className="text-xs text-accent hover:underline">More about the engine →</Link>
      </div>
    </section>
  );
}

/** The same, in a small space: work asked for inside another page, such as adding a robot in the Library. */
export function EngineNeededNote({ onRecheck }: { onRecheck: () => void }) {
  return (
    <div role="status" className="soft-card space-y-2 p-5 text-sm">
      <p>
        This runs in the Nimbotics engine on your computer, and none is running yet at{" "}
        <span className="font-mono text-xs">{ENGINE_BASE}</span>.
      </p>
      <p className="flex flex-wrap items-center gap-3 text-xs">
        <Link href="/engine" className="text-accent hover:underline">How to start the engine →</Link>
        <button type="button" onClick={onRecheck} className="text-ink-3 hover:underline">Check again</button>
      </p>
    </div>
  );
}

/** Next to the Lab's title while it runs on the engine. */
export function EngineBadge() {
  return (
    <span title={`Runs on the Nimbotics engine at ${ENGINE_BASE}`}
      className="inline-flex items-center gap-1.5 rounded-full border border-line px-2.5 py-0.5 font-mono text-[11px] text-good">
      <span aria-hidden className="h-1.5 w-1.5 rounded-full bg-good" /> on your computer
    </span>
  );
}
