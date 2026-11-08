// Why a run ended (DECISIONS.md D110). No imports, so `node --test` can load it without the Next toolchain.

/** The parts of a run record this needs. */
export interface RunOutcomeLike {
  status: string;
  error: string | null;
  events: { message: string }[];
}

/** How the backend words a run's last event when the physics test never gave its answer (services/jobs.py):
 * an error in the code, a computer that cannot record video, or an engine that stopped mid-run. */
const STOPPED_EARLY = ["Run crashed", "Run stopped:", "The engine stopped before this run finished"];

/** Why a failed run stopped before the physics test answered, or null when its failure is a physics result. */
export function stoppedEarly(run: RunOutcomeLike): string | null {
  if (run.status !== "failed" || run.events.length === 0) return null;
  const last = run.events[run.events.length - 1].message;
  return STOPPED_EARLY.some((prefix) => last.startsWith(prefix)) ? run.error ?? last : null;
}
