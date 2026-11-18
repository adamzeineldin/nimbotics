"use client";

import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { openBillingPortal, startCheckout } from "@/lib/api";
import { authHref } from "@/lib/auth";
import { planLine, planState, priceLabel } from "@/lib/cloudPlan";
import { fmtDate } from "@/lib/format";
import type { BillingStatus } from "@/lib/types";
import { useApi } from "@/lib/useApi";
import { Badge, ErrorNote } from "./ui";

// Stripe's webhook usually lands within seconds of Checkout; watch for it this long after coming back.
const CONFIRM_POLL_MS = 2000;
const CONFIRM_WINDOW_MS = 60_000;

/** True for a while after coming back from Checkout: the page polls until Stripe's webhook has landed. */
function useConfirmWindow(returned: boolean): boolean {
  const [open, setOpen] = useState(returned);
  useEffect(() => {
    if (!returned) return;
    const stop = setTimeout(() => setOpen(false), CONFIRM_WINDOW_MS);
    return () => clearTimeout(stop);
  }, [returned]);
  return open;
}

interface ActionsProps {
  status: BillingStatus;
  onError: (message: string) => void;
}

function PlanActions({ status, onError }: ActionsProps) {
  const pathname = usePathname();
  const [busy, setBusy] = useState(false);
  // Back from Stripe can restore this page from the browser's cache with the button still busy.
  useEffect(() => {
    const restored = (e: PageTransitionEvent) => { if (e.persisted) setBusy(false); };
    window.addEventListener("pageshow", restored);
    return () => window.removeEventListener("pageshow", restored);
  }, []);
  const go = async (act: () => Promise<void>) => {
    setBusy(true);
    try {
      await act();
    } catch (e) {
      onError((e as Error).message.replace(/^\d+: /, ""));
      setBusy(false);
    }
  };
  const state = planState(status);
  if (state === "signed_out") {
    return <Link href={authHref("signin", pathname)} className="button-primary">Sign in to subscribe</Link>;
  }
  return (
    <div className="flex flex-wrap gap-2">
      {state === "none" && (
        <button type="button" disabled={busy} onClick={() => void go(startCheckout)} className="button-primary disabled:cursor-wait disabled:opacity-50">
          {busy ? "Opening Stripe…" : "Subscribe"}</button>
      )}
      {status.can_manage && (
        <button type="button" disabled={busy} onClick={() => void go(openBillingPortal)} className="button-secondary disabled:cursor-wait disabled:opacity-50">
          Manage billing</button>
      )}
    </div>
  );
}

/** The Nimbotics Cloud plan (DECISIONS.md D117). Payment happens only on Stripe's pages. Reads ?billing= on return. */
export function CloudPlan() {
  const params = useSearchParams();
  const returned = params.get("billing") === "success";
  const [error, setError] = useState<string | null>(null);
  const confirming = useConfirmWindow(returned);
  const billing = useApi<BillingStatus>("/api/billing/status", confirming ? CONFIRM_POLL_MS : undefined);
  const status = billing.data;

  if (billing.error) return <ErrorNote message={billing.error} />;
  if (!status) return null;
  if (!status.enabled) return <p>{planLine(status, fmtDate)}</p>;
  const price = priceLabel(status.price);
  return (
    <div id="cloud" className="space-y-3">
      <p>
        Browsing the Library and running the engine are free. A Nimbotics Cloud subscription lets your engine pull
        the Library&apos;s simulation-verified skills and share yours to it{price ? `, for ${price}` : ""}.
      </p>
      {status.test_mode && <Badge tone="warn">Stripe test mode: no real charges</Badge>}
      <p className="text-ink">{planLine(status, fmtDate)}</p>
      {confirming && !status.cloud_access && (
        <p className="animate-pulse text-ink-3">Waiting for Stripe to confirm your payment…</p>
      )}
      {params.get("billing") === "cancelled" && !status.cloud_access && <p className="text-ink-3">Checkout was cancelled; nothing was charged.</p>}
      <PlanActions status={status} onError={setError} />
      {error && <ErrorNote message={error} />}
    </div>
  );
}
