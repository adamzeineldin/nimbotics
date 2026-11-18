// Run with `npm test`. The Nimbotics Cloud plan card's words (DECISIONS.md D117).
import assert from "node:assert/strict";
import { test } from "node:test";
import { isStripePage, planLine, planState, priceLabel } from "./cloudPlan.ts";
import type { BillingStatus } from "./types.ts";

const base: BillingStatus = {
  enabled: true, test_mode: true, signed_in: true, cloud_access: false, status: null, current_period_end: null,
  cancel_at_period_end: false, can_manage: false, price: null,
};
const when = (iso: string): string => iso.slice(0, 10);

test("prices come from Stripe's amount in cents", () => {
  assert.equal(priceLabel({ unit_amount: 1500, currency: "usd", interval: "month" }, "en-US"), "$15 / month");
  assert.equal(priceLabel({ unit_amount: 1999, currency: "usd", interval: null }, "en-US"), "$19.99");
  assert.equal(priceLabel({ unit_amount: null, currency: "usd", interval: "month" }), null);
  assert.equal(priceLabel(null), null);
  assert.equal(priceLabel({ unit_amount: 1500, currency: "jpy", interval: "month" }, "en-US"), "¥1,500 / month");
});

test("only Stripe's own pages are followed", () => {
  assert.ok(isStripePage("https://checkout.stripe.com/c/pay/cs_test_1"));
  assert.ok(isStripePage("https://billing.stripe.com/p/session/x"));
  assert.ok(!isStripePage("http://checkout.stripe.com/c/pay/cs_test_1"));
  assert.ok(!isStripePage("https://checkout.stripe.com.evil.test/x"));
  assert.ok(!isStripePage("javascript:alert(1)"));
  assert.ok(!isStripePage("not a url"));
});

test("each state says where the account stands", () => {
  assert.equal(planState({ ...base, enabled: false, cloud_access: true }), "free_site");
  assert.equal(planState({ ...base, signed_in: false }), "signed_out");
  assert.equal(planLine({ ...base, signed_in: false }, when), "Subscribing needs an account. Browsing the Library stays free.");
  assert.equal(planState(base), "none");
  const live = { ...base, cloud_access: true, status: "active", current_period_end: "2026-12-17T00:00:00Z" };
  assert.equal(planLine(live, when), "Active. Renews 2026-12-17.");
  assert.equal(planLine({ ...live, cancel_at_period_end: true }, when), "Active until 2026-12-17; it will not renew.");
  assert.equal(planState({ ...live, status: "past_due" }), "past_due");
  assert.equal(planLine({ ...base, status: "incomplete_expired" }, when), "Not active (Stripe says: incomplete expired).");
  assert.equal(planLine(base, when), "You are not subscribed.");
});
