// Run with `npm test` (node --test; Node strips the types). DECISIONS.md D105.
import assert from "node:assert/strict";
import { test } from "node:test";
import { engineAllowed, isLoopbackBase, pickWorkspace, resolveUrl, siteSimulates, type HealthLike } from "./workspacePick.ts";

const SITE = "https://nimbotics.net";
const ENGINE = "http://localhost:17860";
const full = { mode: "full", capabilities: { simulate: true } };
const library = { mode: "library", capabilities: { simulate: false } };
const engine = { mode: "engine", capabilities: { simulate: true } };
/** A server from before D104: its health has no mode or capabilities. */
const older = JSON.parse('{"status": "ok"}') as HealthLike;

test("a site that simulates keeps the Lab, even with an engine running", () => {
  assert.deepEqual(pickWorkspace(full, engine, SITE, ENGINE), { kind: "site", base: SITE });
});

test("an older server without capabilities is a full site", () => {
  assert.equal(siteSimulates(older), true);
  assert.deepEqual(pickWorkspace(older, null, SITE, ENGINE), { kind: "site", base: SITE });
});

test("the Library site hands the Lab to a running engine", () => {
  assert.deepEqual(pickWorkspace(library, engine, SITE, ENGINE), { kind: "engine", base: ENGINE });
});

test("an unreachable site still lets a running engine work", () => {
  assert.deepEqual(pickWorkspace(null, engine, SITE, ENGINE), { kind: "engine", base: ENGINE });
});

test("no engine, or something on the port that is not an engine, means none", () => {
  assert.deepEqual(pickWorkspace(library, null, SITE, ENGINE), { kind: "none" });
  assert.deepEqual(pickWorkspace(library, full, SITE, ENGINE), { kind: "none" });
  assert.deepEqual(pickWorkspace(library, { mode: "engine", capabilities: { simulate: false } }, SITE, ENGINE), { kind: "none" });
  assert.deepEqual(pickWorkspace(null, null, SITE, ENGINE), { kind: "none" });
});

test("only a loopback http address counts as an engine", () => {
  assert.equal(isLoopbackBase("http://localhost:7860"), true);
  assert.equal(isLoopbackBase("http://127.0.0.1:7860"), true);
  assert.equal(isLoopbackBase("https://evil.com"), false);
  assert.equal(isLoopbackBase("http://localhost.evil.com:7860"), false);
  assert.equal(isLoopbackBase("not a url"), false);
  assert.deepEqual(pickWorkspace(library, engine, SITE, "https://evil.com"), { kind: "none" });
});

test("a stored link stays on its own address, and anything else joins the backend's", () => {
  assert.equal(resolveUrl("/artifacts/a.mp4", ENGINE), `${ENGINE}/artifacts/a.mp4`);
  assert.equal(resolveUrl("artifacts/a.mp4", ENGINE), `${ENGINE}/artifacts/a.mp4`);
  assert.equal(resolveUrl(`${SITE}/artifacts/a.mp4`, ENGINE), `${SITE}/artifacts/a.mp4`);
  assert.equal(resolveUrl("javascript:alert(1)", ENGINE), `${ENGINE}/javascript:alert(1)`);
});

test("the public website never reaches for an engine: the Lab is in the app (D125)", () => {
  assert.equal(engineAllowed("https://nimbotics.net"), false);
  assert.equal(engineAllowed("https://www.nimbotics.net"), false);
  assert.equal(engineAllowed("http://nimbotics.net"), false);
});

test("the app's own pages, and a developer's local pages, may use the engine", () => {
  assert.equal(engineAllowed("http://127.0.0.1:17860"), true);
  assert.equal(engineAllowed("http://localhost:3000"), true);
});

test("an address that cannot be read may not use the engine", () => {
  assert.equal(engineAllowed(""), false);
});
