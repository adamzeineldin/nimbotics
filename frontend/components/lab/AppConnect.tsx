"use client";

import { useCallback, useEffect, useState } from "react";
import { claimPairing, startPairing, waitingPairing } from "@/lib/api";
import { useBase } from "@/lib/backend";
import type { EnginePairing } from "@/lib/types";
import { ErrorNote } from "../ui";

const POLL_MS = 2000;
const words = (e: unknown) => (e as Error).message.replace(/^\d+: /, "");

/**
 * In the app: connect this computer to a Library account (DECISIONS.md D125). The app cannot hold the site's
 * sign-in, so the person approves on the site in their browser; the code shown here must match the one shown there.
 */
export function AppConnect({ onConnected, pending }: { onConnected: () => void; pending: boolean }) {
  const base = useBase();
  const [pairing, setPairing] = useState<EnginePairing | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const begin = useCallback(async () => {
    setBusy(true);
    setError(null);
    try {
      const started = await startPairing(base);
      setPairing(started);
      window.open(started.url, "_blank", "noopener"); // the app hands this to the browser
    } catch (e) {
      setError(words(e));
    } finally {
      setBusy(false);
    }
  }, [base]);

  // The Lab was reloaded while a request waited: show it again instead of starting another.
  useEffect(() => {
    if (!pending) return;
    let cancelled = false;
    waitingPairing(base).then((found) => { if (!cancelled) setPairing((now) => now ?? found); }, () => null);
    return () => { cancelled = true; };
  }, [pending, base]);

  useEffect(() => {
    if (!pairing) return;
    let stopped = false;
    const id = setInterval(() => {
      claimPairing(base).then(
        (status) => {
          if (stopped || !status.connected) return;
          setPairing(null);
          onConnected();
        },
        (e) => {
          if (stopped) return;
          setPairing(null);
          setError(words(e));
        },
      );
    }, POLL_MS);
    return () => {
      stopped = true;
      clearInterval(id);
    };
  }, [pairing, base, onConnected]);

  if (pairing) {
    return (
      <span className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <span className="text-ink-2">
          Finish in your browser. It should show the code <strong className="font-mono tracking-wider text-ink">{pairing.code}</strong>.
        </span>
        <a href={pairing.url} target="_blank" rel="noreferrer" className="text-accent hover:underline">Open the page again</a>
        <button type="button" onClick={() => setPairing(null)} className="text-ink-3 hover:underline">Cancel</button>
      </span>
    );
  }
  return (
    <span className="flex flex-wrap items-center gap-x-3 gap-y-1">
      <button type="button" disabled={busy} onClick={() => void begin()} className="pill text-xs disabled:opacity-50">
        {busy ? "Opening your browser…" : "Connect to my account"}</button>
      {error && <ErrorNote message={error} />}
    </span>
  );
}
