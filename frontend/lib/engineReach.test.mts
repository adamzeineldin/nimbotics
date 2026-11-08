// Run with `npm test` (node --test; Node strips the types). Why the Lab cannot reach the engine (DECISIONS.md D105, D110).
import assert from "node:assert/strict";
import { test } from "node:test";
import {
  ENGINE_REASONS, MIN_ENGINE_API, explainFailure, isSafariUserAgent, readEngineAnswer, reasonMessage,
  type FailureFacts,
} from "./engineReach.ts";

const ENGINE = "http://localhost:17860";
const current = { mode: "engine", capabilities: { simulate: true }, engine: { version: "0.1.0", api: MIN_ENGINE_API } };

const UA = {
  safariMac: "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/26.0 Safari/605.1.15",
  chromeMac: "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/157.0.0.0 Safari/537.36",
  edgeMac: "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/157.0.0.0 Safari/537.36 Edg/157.0.0.0",
  operaMac: "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36 OPR/125.0.0.0",
  firefoxMac: "Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:157.0) Gecko/20100101 Firefox/157.0",
  safariIphone: "Mozilla/5.0 (iPhone; CPU iPhone OS 26_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/26.0 Mobile/15E148 Safari/604.1",
  chromeIphone: "Mozilla/5.0 (iPhone; CPU iPhone OS 26_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) CriOS/157.0.0.0 Mobile/15E148 Safari/604.1",
  chromeAndroid: "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/157.0.0.0 Mobile Safari/537.36",
};

/** A failed reach from the hosted site in Chrome, unless a test says otherwise. */
const facts = (over: Partial<FailureFacts> = {}): FailureFacts =>
  ({ timedOut: false, permission: null, safari: false, siteSecure: true, siteLocal: false, answered: false, ...over });

test("an engine at or above the site's minimum API is used", () => {
  assert.deepEqual(readEngineAnswer(current), { health: current });
  const newer = { ...current, engine: { version: "0.4.0", api: MIN_ENGINE_API + 3 } };
  assert.deepEqual(readEngineAnswer(newer), { health: newer });
});

test("an engine from before the API number, or below the minimum, is too old", () => {
  assert.deepEqual(readEngineAnswer({ mode: "engine", capabilities: { simulate: true } }), { reason: "too-old" });
  assert.deepEqual(readEngineAnswer({ ...current, engine: { version: "0.0.1", api: MIN_ENGINE_API - 1 } }), { reason: "too-old" });
  assert.deepEqual(readEngineAnswer({ ...current, engine: { version: "0.1.0", api: "1" } }), { reason: "too-old" });
});

test("anything else that answers is the wrong service", () => {
  for (const body of [null, "hello", 7, [], { status: "ok" }, { mode: "full", capabilities: { simulate: true } },
    { mode: "library", capabilities: { simulate: false } }, { ...current, capabilities: { simulate: false } }]) {
    assert.deepEqual(readEngineAnswer(body), { reason: "wrong-service" }, JSON.stringify(body));
  }
});

test("Safari is blocked only from a secure site", () => {
  assert.equal(explainFailure(facts({ safari: true })), "blocked");
  assert.equal(explainFailure(facts({ safari: true, timedOut: true, permission: "prompt" })), "blocked");
  // Safari blocks an http address only from an https page; from an http page the engine is simply not there.
  assert.equal(explainFailure(facts({ safari: true, siteSecure: false })), "refused");
});

test("a pending browser prompt is waiting, a denied one is denied", () => {
  assert.equal(explainFailure(facts({ timedOut: true, permission: "prompt" })), "waiting");
  assert.equal(explainFailure(facts({ timedOut: true, permission: null })), "waiting");
  assert.equal(explainFailure(facts({ permission: "denied" })), "denied");
  assert.equal(explainFailure(facts({ timedOut: true, permission: "denied" })), "denied");
});

test("a site on this computer needs no permission, so the browser's answer is ignored there", () => {
  assert.equal(explainFailure(facts({ siteLocal: true, permission: "denied" })), "refused");
  assert.equal(explainFailure(facts({ siteLocal: true, timedOut: true, permission: "prompt" })), "no-answer");
});

test("a timeout with permission granted is no answer; a refused connection is refused", () => {
  assert.equal(explainFailure(facts({ timedOut: true, permission: "granted" })), "no-answer");
  assert.equal(explainFailure(facts()), "refused");
  assert.equal(explainFailure(facts({ permission: "granted" })), "refused");
});

test("something that answers but will not talk to this site is the wrong service", () => {
  assert.equal(explainFailure(facts({ answered: true })), "wrong-service");
  assert.equal(explainFailure(facts({ answered: true, permission: "granted" })), "wrong-service");
});

test("whether something answers changes only a refused reach, so the Lab asks only then (lib/backend.tsx)", () => {
  const flags = [false, true];
  for (const timedOut of flags) for (const safari of flags) for (const siteSecure of flags) for (const siteLocal of flags) {
    for (const permission of ["granted", "prompt", "denied", null] as const) {
      const quiet = facts({ timedOut, safari, siteSecure, siteLocal, permission, answered: false });
      if (explainFailure(quiet) === "refused") continue;
      assert.equal(explainFailure({ ...quiet, answered: true }), explainFailure(quiet), JSON.stringify(quiet));
    }
  }
});

test("only desktop Safari counts as Safari", () => {
  assert.equal(isSafariUserAgent(UA.safariMac), true);
  for (const ua of [UA.chromeMac, UA.edgeMac, UA.operaMac, UA.firefoxMac, UA.safariIphone, UA.chromeIphone, UA.chromeAndroid, ""]) {
    assert.equal(isSafariUserAgent(ua), false, ua);
  }
});

test("each reason has its own message", () => {
  const titles = ENGINE_REASONS.map((r) => reasonMessage(r, ENGINE).title);
  assert.equal(new Set(titles).size, ENGINE_REASONS.length);
  for (const reason of ENGINE_REASONS) {
    const message = reasonMessage(reason, ENGINE);
    assert.ok(message.title.length > 0 && message.text.length > 0, reason);
  }
});

test("the messages say what to do", () => {
  assert.match(reasonMessage("waiting", ENGINE).text, /Click Allow/);
  assert.match(reasonMessage("blocked", ENGINE).text, /Chrome or Firefox/);
  assert.match(reasonMessage("wrong-service", ENGINE).text, /port 17860/);
  assert.match(reasonMessage("wrong-service", "http://127.0.0.1:7862").text, /port 7862/);
  assert.equal(reasonMessage("too-old", ENGINE).command, "update");
  // The installer itself starts the engine again after an update (installer/install.sh.in, nb_start_engine).
  assert.match(reasonMessage("too-old", ENGINE).text, /run the install line again.*starts it/);
  assert.equal(reasonMessage("blocked", ENGINE).keepsLooking, false);
  assert.equal(reasonMessage("refused", ENGINE).keepsLooking, true);
  assert.equal(reasonMessage("refused", ENGINE).command, "start");
  assert.equal(reasonMessage("blocked", ENGINE).command, null);
  assert.equal(reasonMessage("waiting", ENGINE).command, null);
});
