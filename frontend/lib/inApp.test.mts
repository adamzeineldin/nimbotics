// Run with `npm test` (node --test; Node strips the types).
import assert from "node:assert/strict";
import { test } from "node:test";
import { pairingLeft, servedByEngine, sitePage } from "./inApp.ts";

const ENGINE = "http://127.0.0.1:17860";

test("a page the app's engine serves is in the app", () => {
  assert.equal(servedByEngine("http://127.0.0.1:17860", ENGINE), true);
});

test("the website and local development are not the app", () => {
  assert.equal(servedByEngine("https://nimbotics.net", ENGINE), false);
  assert.equal(servedByEngine("http://localhost:3000", ENGINE), false);
  assert.equal(servedByEngine("http://127.0.0.1:3000", ENGINE), false);
});

test("an engine address that cannot be read is never the app", () => {
  assert.equal(servedByEngine("http://127.0.0.1:17860", ""), false);
  assert.equal(servedByEngine("http://127.0.0.1:17860", "not a url"), false);
});

test("in the app a site page is a full address on the Library, so it opens in the browser", () => {
  assert.equal(sitePage("/engine#cloud", true, "https://nimbotics.net"), "https://nimbotics.net/engine#cloud");
});

test("on the website a site page stays a path", () => {
  assert.equal(sitePage("/engine#cloud", false, "https://nimbotics.net"), "/engine#cloud");
});

test("time left on a pairing is in whole minutes, never below zero", () => {
  const now = Date.parse("2026-11-20T10:00:00Z");
  assert.equal(pairingLeft("2026-11-20T10:09:30Z", now), 10);
  assert.equal(pairingLeft("2026-11-20T10:00:20Z", now), 1);
  assert.equal(pairingLeft("2026-11-20T09:59:00Z", now), 0);
  assert.equal(pairingLeft("nonsense", now), 0);
});
