// Run with `npm test` (node --test; Node strips the types). DECISIONS.md D110.
import assert from "node:assert/strict";
import { test } from "node:test";
import { stoppedEarly } from "./runOutcome.ts";

const run = (status: string, last: string, error: string | null = null) =>
  ({ status, error, events: [{ message: "Run queued" }, { message: last }] });

test("a run that failed the physics test is a physics result", () => {
  assert.equal(stoppedEarly(run("failed", "No candidate verified in physics")), null);
  assert.equal(stoppedEarly(run("failed", "Start pose unreachable or in collision")), null);
});

test("a crash, a missing renderer or a stopped engine is not blamed on physics", () => {
  assert.equal(stoppedEarly(run("failed", "Run crashed: KeyError", "'panda_01'")), "'panda_01'");
  const render = "This computer could not start OpenGL to record the run's video.";
  assert.equal(stoppedEarly(run("failed", "Run stopped: the video could not be recorded on this computer", render)), render);
  const stopped = "The engine stopped before this run finished";
  assert.equal(stoppedEarly(run("failed", stopped, stopped)), stopped);
  assert.equal(stoppedEarly(run("failed", "Run crashed: FatalError")), "Run crashed: FatalError");
});

test("a run that succeeded or is still going did not stop early", () => {
  assert.equal(stoppedEarly(run("succeeded", "Run crashed: odd but succeeded")), null);
  assert.equal(stoppedEarly({ status: "failed", error: null, events: [] }), null);
});
