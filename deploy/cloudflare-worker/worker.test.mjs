// node --test deploy/cloudflare-worker/   (Node 20+; no dependencies)
import assert from "node:assert/strict";
import { test } from "node:test";

import { forward } from "./worker.js";

const ENV = { ORIGIN_URL: "https://nimbotics-1.us-east4.run.app", ORIGIN_SECRET: "s3cret" };

function recorder(response = new Response("ok")) {
  const calls = [];
  const fetcher = async (request) => {
    calls.push(request);
    return response;
  };
  return { calls, fetcher };
}

test("forwards path and query to Cloud Run, with the secret and the visitor's address", async () => {
  const { calls, fetcher } = recorder();
  const incoming = new Request("https://nimbotics.net/api/skills?robot=ur5e_01&x=1", {
    headers: { "cf-connecting-ip": "203.0.113.9", cookie: "session=abc", "x-nimbotics-origin": "forged" },
  });
  await forward(incoming, ENV, fetcher);
  const sent = calls[0];
  assert.equal(sent.url, "https://nimbotics-1.us-east4.run.app/api/skills?robot=ur5e_01&x=1");
  assert.equal(sent.headers.get("x-nimbotics-origin"), "s3cret");
  assert.equal(sent.headers.get("x-nimbotics-client-ip"), "203.0.113.9");
  assert.equal(sent.headers.get("cookie"), "session=abc");
  assert.equal(sent.redirect, "manual");
});

test("a visitor cannot choose the address the server counts", async () => {
  const { calls, fetcher } = recorder();
  const incoming = new Request("https://nimbotics.net/api/auth/signin", {
    method: "POST",
    headers: { "x-nimbotics-client-ip": "198.51.100.1" },
    body: "{}",
  });
  await forward(incoming, ENV, fetcher);
  assert.equal(calls[0].headers.get("x-nimbotics-client-ip"), null);
});

test("keeps the method and body, e.g. a Stripe webhook", async () => {
  const { calls, fetcher } = recorder();
  const body = '{"id":"evt_1"}';
  const incoming = new Request("https://nimbotics.net/api/billing/webhook", {
    method: "POST",
    headers: { "stripe-signature": "t=1,v1=abc", "content-type": "application/json" },
    body,
  });
  await forward(incoming, ENV, fetcher);
  assert.equal(calls[0].method, "POST");
  assert.equal(calls[0].headers.get("stripe-signature"), "t=1,v1=abc");
  assert.equal(await calls[0].text(), body);
});

test("passes redirects and cookies back unchanged", async () => {
  const upstream = new Response(null, {
    status: 302,
    headers: { location: "https://accounts.google.com/o/oauth2/auth?x=1", "set-cookie": "state=1; HttpOnly" },
  });
  const { fetcher } = recorder(upstream);
  const answer = await forward(new Request("https://nimbotics.net/api/auth/login/google"), ENV, fetcher);
  assert.equal(answer.status, 302);
  assert.equal(answer.headers.get("location"), "https://accounts.google.com/o/oauth2/auth?x=1");
  assert.equal(answer.headers.get("set-cookie"), "state=1; HttpOnly");
});

test("refuses to forward without its settings rather than reach Cloud Run unmarked", async () => {
  const { calls, fetcher } = recorder();
  const answer = await forward(new Request("https://nimbotics.net/"), { ORIGIN_URL: ENV.ORIGIN_URL }, fetcher);
  assert.equal(answer.status, 503);
  assert.equal(calls.length, 0);
});
