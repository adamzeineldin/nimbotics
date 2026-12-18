"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { API_BASE, ApiError, PAYMENT_REQUIRED, connectEngine, disconnectEngine, pullLibrary, shareSkill } from "@/lib/api";
import { authHref, useAuth } from "@/lib/auth";
import { useBase } from "@/lib/backend";
import { sitePage } from "@/lib/inApp";
import type { LinkStatus, PullResult, SkillDetail } from "@/lib/types";
import { useApi } from "@/lib/useApi";
import { useInApp } from "@/lib/useInApp";
import { AppConnect } from "./AppConnect";
import { ErrorNote } from "../ui";

interface LinkState {
  status: LinkStatus | null;
  reloadStatus: () => void;
  /** Counts finished pulls: whatever depends on what the engine knows reloads when it changes. */
  pulls: number;
  pull: PullResult | null;
  pullError: string | null;
  /** The Library charges for its cloud feed and this account has no subscription (D117). */
  pullNeedsPlan: boolean;
}

const needsPlan = (e: unknown): boolean => e instanceof ApiError && e.status === PAYMENT_REQUIRED;

const CLOUD_PAGE = "/engine#cloud";

/** Where to subscribe: the site's /engine page. From the app it opens in the browser, where the person is signed in. */
function SubscribeLink() {
  const inApp = useInApp();
  const cls = "ml-1 text-accent hover:underline";
  if (inApp) return <a href={sitePage(CLOUD_PAGE, true, API_BASE)} target="_blank" rel="noreferrer" className={cls}>See Nimbotics Cloud</a>;
  return <Link href={CLOUD_PAGE} className={cls}>See Nimbotics Cloud</Link>;
}

const LinkContext = createContext<LinkState | null>(null);

/** Under the Lab on an engine: copies public work from the Library as soon as the Lab opens (DECISIONS.md D107). */
export function LibraryLinkProvider({ children, onPulled }: { children: ReactNode; onPulled: () => void }) {
  const base = useBase();
  const status = useApi<LinkStatus>("/api/link/status");
  const [pull, setPull] = useState<PullResult | null>(null);
  const [pullError, setPullError] = useState<string | null>(null);
  const [pullNeedsPlan, setPullNeedsPlan] = useState(false);
  const [pulls, setPulls] = useState(0);

  useEffect(() => {
    let cancelled = false;
    pullLibrary(base).then(
      (result) => {
        if (cancelled) return;
        setPull(result);
        setPulls((n) => n + 1);
        onPulled();
      },
      (e: Error) => {
        if (cancelled) return;
        setPullError(e.message.replace(/^\d+: /, ""));
        setPullNeedsPlan(needsPlan(e));
      },
    );
    return () => { cancelled = true; };
  }, [base, onPulled]);

  return (
    <LinkContext.Provider value={{ status: status.data, reloadStatus: status.reload, pulls, pull, pullError, pullNeedsPlan }}>
      {children}
    </LinkContext.Provider>
  );
}

/** Null outside the engine's Lab. */
export function useLibraryLink(): LinkState | null {
  return useContext(LinkContext);
}

interface PullNoteProps {
  pull: PullResult | null;
  error: string | null;
  needsPlan: boolean;
}

function PullNote({ pull, error, needsPlan: paid }: PullNoteProps) {
  if (error) {
    return <span className="text-ink-3">{error} Showing only what is on this computer.{paid && <SubscribeLink />}</span>;
  }
  if (!pull) return <span className="animate-pulse text-ink-3">Checking the Library for new skills…</span>;
  const added = pull.skills_added === 1 ? "1 new skill" : `${pull.skills_added} new skills`;
  return (
    <span className="text-ink-2">
      {pull.skills_added > 0 ? `Copied ${added} from the Library.` : "Up to date with the Library."}
      {pull.skills_removed > 0 && ` Removed ${pull.skills_removed} it no longer offers.`}
      {pull.skipped.length > 0 && (
        <span title={pull.skipped.map((s) => `${s.skill_id}: ${s.reason}`).join("\n")} className="ml-1 text-ink-3 underline decoration-dotted">
          {pull.skipped.length} could not be used here
        </span>
      )}
    </span>
  );
}

/** The Lab's line about the Library: what was copied, and whether this computer can share to the visitor's account. */
export function LibraryBar() {
  const link = useLibraryLink();
  const base = useBase();
  const { user } = useAuth();
  const inApp = useInApp();
  const pathname = usePathname();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const change = useCallback(async (act: () => Promise<unknown>) => {
    setBusy(true);
    setError(null);
    try {
      await act();
      link?.reloadStatus();
    } catch (e) {
      setError((e as Error).message.replace(/^\d+: /, ""));
    } finally {
      setBusy(false);
    }
  }, [link]);
  if (!link) return null;
  const { status } = link;
  return (
    <div className="space-y-2">
      <section aria-label="The Library" className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 rounded-[var(--radius)] border border-line px-4 py-2 text-xs">
        <PullNote pull={link.pull} error={link.pullError} needsPlan={link.pullNeedsPlan} />
        {status?.connected && (
          <span className="flex items-center gap-3">
            <span className="text-good">Connected as {status.user_name}</span>
            <button type="button" disabled={busy} onClick={() => void change(() => disconnectEngine(base))} className="text-ink-3 hover:underline">
              Disconnect</button>
          </span>
        )}
        {status && !status.connected && inApp && <AppConnect onConnected={link.reloadStatus} pending={status.pending === true} />}
        {status && !status.connected && !inApp && user && (
          <button type="button" disabled={busy} onClick={() => void change(() => connectEngine(base))} className="pill text-xs disabled:opacity-50">
            {busy ? "Connecting…" : "Connect to my account"}</button>
        )}
        {status && !status.connected && !inApp && !user && (
          <Link href={authHref("signin", pathname)} className="text-accent hover:underline">Sign in to share what you make</Link>
        )}
      </section>
      {error && <ErrorNote message={error} />}
    </div>
  );
}

/** Send one saved skill to the visitor's Library, where it stays private until they make it public. */
export function ShareToLibrary({ skillId }: { skillId: string }) {
  const link = useLibraryLink();
  const base = useBase();
  const skill = useApi<SkillDetail>(`/api/skills/${encodeURIComponent(skillId)}`);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [paid, setPaid] = useState(false);
  const capsule = skill.data?.capsule;
  if (!link || !capsule) return null;
  if (capsule.pulled_from) return <p className="text-xs text-ink-3">This skill came from the Library.</p>;
  if (capsule.shared_at) {
    return (
      <p className="text-sm text-good">
        ✓ Shared to <Link href="/library?who=mine" className="underline">your Library</Link>. Only you see it until you make it public there.
      </p>
    );
  }
  if (!link.status?.connected) return <p className="text-xs text-ink-3">Connect this computer to your account above to share it.</p>;
  async function send() {
    setBusy(true);
    setError(null);
    try {
      await shareSkill(skillId, base);
      skill.reload();
    } catch (e) {
      setError((e as Error).message.replace(/^\d+: /, ""));
      setPaid(needsPlan(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="space-y-2">
      <button type="button" disabled={busy} onClick={() => void send()} className="button-secondary disabled:cursor-wait disabled:opacity-50">
        {busy ? "Sharing…" : "Share to the Library"}</button>
      {error && <ErrorNote message={error} />}
      {paid && <p className="text-xs"><SubscribeLink /></p>}
    </div>
  );
}
