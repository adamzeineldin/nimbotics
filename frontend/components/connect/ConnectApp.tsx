"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useState, type ReactNode } from "react";
import { approvePairing, getPairing } from "@/lib/api";
import { authHref, useAuth } from "@/lib/auth";
import { pairingLeft } from "@/lib/inApp";
import type { PairingView } from "@/lib/types";
import { ErrorNote, Loading } from "../ui";

const PAIRING_ID = /^[0-9a-f]{32}$/;
const words = (e: unknown) => (e instanceof Error ? e.message.replace(/^\d+:\s*/, "") : "Something went wrong; try again.");

function Card({ eyebrow, title, children }: { eyebrow: string; title: string; children: ReactNode }) {
  return (
    <section aria-label={title} className="soft-card mx-auto max-w-xl space-y-5 p-8 text-center">
      <p className="eyebrow">{eyebrow}</p>
      <h1 className="text-[28px] font-light tracking-[-0.02em]">{title}</h1>
      {children}
    </section>
  );
}

/**
 * The page the Nimbotics app opens in the browser to connect itself to an account (DECISIONS.md D125). The person
 * is signed in here, not in the app; they check that the code matches the one the app shows, then approve.
 */
export function ConnectApp() {
  const { config, user } = useAuth();
  const raw = useSearchParams().get("pairing") ?? "";
  const pairingId = PAIRING_ID.test(raw) ? raw : null;
  const [pairing, setPairing] = useState<PairingView | null>(null);
  // Minutes left when the request was loaded; the Library refuses a late approval whatever this says.
  const [minutes, setMinutes] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);

  useEffect(() => {
    if (!user || !pairingId) return;
    let cancelled = false;
    getPairing(pairingId).then(
      (found) => {
        if (cancelled) return;
        setPairing(found);
        setMinutes(pairingLeft(found.expires_at, Date.now()));
      },
      (e) => { if (!cancelled) setError(words(e)); },
    );
    return () => { cancelled = true; };
  }, [user, pairingId]);

  const approve = useCallback(async () => {
    if (!pairingId) return;
    setBusy(true);
    setError(null);
    try {
      await approvePairing(pairingId);
      setDone(true);
    } catch (e) {
      setError(words(e));
    } finally {
      setBusy(false);
    }
  }, [pairingId]);

  if (!pairingId) {
    return (
      <Card eyebrow="Connect the app" title="This link is not complete">
        <p className="text-sm text-ink-2">Go back to the Nimbotics app and choose Connect to my account again.</p>
      </Card>
    );
  }
  if (!config) return <Loading label="Checking sign-in…" />;
  if (!user) {
    const here = `/connect?pairing=${pairingId}`;
    return (
      <Card eyebrow="Connect the app" title="Sign in to connect the Nimbotics app">
        <p className="text-sm text-ink-2">You sign in here, in your browser. The app never sees your password.</p>
        <div className="mx-auto flex max-w-sm flex-col gap-2 sm:flex-row">
          <Link href={authHref("signin", here)} className="button-primary flex-1">Sign in</Link>
          <Link href={authHref("signup", here)} className="button-secondary flex-1">Create an account</Link>
        </div>
      </Card>
    );
  }
  if (done) {
    return (
      <Card eyebrow="Connected" title="The app is connected to your account">
        <p className="text-sm text-ink-2">Go back to the Nimbotics app. You can close this page.</p>
        <p className="text-xs text-ink-3">
          To disconnect it later, open <Link href="/engine" className="text-accent hover:underline">your connected computers</Link>.
        </p>
      </Card>
    );
  }
  if (error && !pairing) {
    return <Card eyebrow="Connect the app" title="This request cannot be used"><ErrorNote message={error} /></Card>;
  }
  if (!pairing) return <Loading label="Finding the request…" />;
  return (
    <Card eyebrow="Connect the app" title={`Connect the Nimbotics app to ${user.name}?`}>
      <p className="text-sm text-ink-2">Check that the app on your computer shows this same code:</p>
      <p className="font-mono text-3xl tracking-[0.2em] text-ink" aria-label="Connection code">{pairing.code}</p>
      <p className="text-xs text-ink-3">
        Only connect if you started this from the app yourself and the codes match. If someone sent you this link, close the page.
      </p>
      <div className="mx-auto flex max-w-sm flex-col gap-2">
        <button type="button" disabled={busy || minutes === 0} onClick={() => void approve()} className="button-primary disabled:opacity-50">
          {busy ? "Connecting…" : "The codes match: connect"}</button>
      </div>
      <p className="text-xs text-ink-3">
        {minutes === 0 ? "This request has ended. Start again from the app." : `This request ends in about ${minutes} min.`}
      </p>
      {error && <ErrorNote message={error} />}
    </Card>
  );
}
