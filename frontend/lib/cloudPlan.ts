/**
 * Words for the Nimbotics Cloud plan card (DECISIONS.md D117). Every amount and date comes from the site's
 * /api/billing/status, which reads them from Stripe; nothing here is a price of its own.
 */
import type { BillingStatus, PlanPrice } from "./types";

/** "$15 / month", or null when Stripe gave no amount. */
export function priceLabel(price: PlanPrice | null, locale?: string): string | null {
  if (!price || price.unit_amount === null) return null;
  const format = new Intl.NumberFormat(locale, { style: "currency", currency: price.currency.toUpperCase() });
  // Stripe counts in the currency's smallest unit: cents for USD, whole yen for JPY.
  const digits = format.resolvedOptions().maximumFractionDigits ?? 2;
  const amount = format.format(price.unit_amount / 10 ** digits).replace(/\.00$/, "");
  return price.interval ? `${amount} / ${price.interval}` : amount;
}

/** Only Stripe's own pages may receive the browser from Subscribe or Manage billing. */
export const STRIPE_HOSTS: readonly string[] = ["checkout.stripe.com", "billing.stripe.com"];

export function isStripePage(url: string): boolean {
  try {
    const parsed = new URL(url);
    return parsed.protocol === "https:" && STRIPE_HOSTS.includes(parsed.hostname);
  } catch {
    return false;
  }
}

export type PlanState = "free_site" | "signed_out" | "active" | "ending" | "past_due" | "none";

export function planState(status: BillingStatus): PlanState {
  if (!status.enabled) return "free_site";
  if (!status.signed_in) return "signed_out";
  if (!status.cloud_access) return "none";
  if (status.status === "past_due") return "past_due";
  return status.cancel_at_period_end ? "ending" : "active";
}

/** One line about where the account stands; `when` formats a date. */
export function planLine(status: BillingStatus, when: (iso: string) => string): string {
  const end = status.current_period_end ? when(status.current_period_end) : null;
  switch (planState(status)) {
    case "free_site": return "This site does not charge: pulling skills and sharing are free here.";
    case "signed_out": return "Subscribing needs an account. Browsing the Library stays free.";
    case "active": return end ? `Active. Renews ${end}.` : "Active.";
    case "ending": return end ? `Active until ${end}; it will not renew.` : "Active; it will not renew.";
    case "past_due": return "Your last payment did not go through. Update your card to keep access.";
    case "none":
      return status.status ? `Not active (Stripe says: ${status.status.replace(/_/g, " ")}).` : "You are not subscribed.";
  }
}
