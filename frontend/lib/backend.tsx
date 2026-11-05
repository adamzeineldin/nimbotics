"use client";

import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { API_BASE, ENGINE_BASE, apiUrl } from "./api";
import { pickWorkspace, siteSimulates, type HealthLike, type Workspace } from "./workspacePick";

/** The backend a part of the page talks to: the site unless an <BackendProvider> says otherwise (D105). */
const BackendContext = createContext<string>(API_BASE);

export function BackendProvider({ base, children }: { base: string; children: ReactNode }) {
  return <BackendContext.Provider value={base}>{children}</BackendContext.Provider>;
}

export function useBase(): string {
  return useContext(BackendContext);
}

/** True inside the engine's part of the page: the visitor's own computer, where no site sign-in is needed. */
export function useOnEngine(): boolean {
  return useBase() !== API_BASE;
}

/** `apiUrl` for this part of the page (videos, snapshots and thumbnails come from the backend that made them). */
export function useApiUrl(): (path: string) => string {
  const base = useBase();
  return useCallback((path: string) => apiUrl(path, base), [base]);
}

const HEALTH_TIMEOUT_MS = 2500;
const RECHECK_MS = 4000;

async function health(base: string): Promise<HealthLike | null> {
  try {
    const res = await fetch(`${base}/api/health`, { cache: "no-store", signal: AbortSignal.timeout(HEALTH_TIMEOUT_MS) });
    return res.ok ? ((await res.json()) as HealthLike) : null;
  } catch {
    return null;
  }
}

export interface WorkspaceState {
  /** null while the first check runs. */
  workspace: Workspace | null;
  recheck: () => void;
}

/**
 * Where work runs: the site, the engine on this computer, or nowhere yet (checked again every few seconds). The
 * engine is contacted only when the site cannot simulate and `enabled` says the visitor asked for work: browsers may
 * ask permission before a website reaches localhost, so nobody who is only browsing should ever see that question.
 */
export function useWorkspace(enabled = true): WorkspaceState {
  const [workspace, setWorkspace] = useState<Workspace | null>(null);
  const [tick, setTick] = useState(0);
  const recheck = useCallback(() => setTick((t) => t + 1), []);

  useEffect(() => {
    if (!enabled) return;
    let cancelled = false;
    void (async () => {
      const site = await health(API_BASE);
      const engine = siteSimulates(site) ? null : await health(ENGINE_BASE);
      if (!cancelled) setWorkspace(pickWorkspace(site, engine, API_BASE, ENGINE_BASE));
    })();
    return () => { cancelled = true; };
  }, [tick, enabled]);

  // Keep looking while nothing can run, so starting the engine is enough: no reload needed.
  useEffect(() => {
    if (!enabled || workspace?.kind !== "none") return;
    const id = setTimeout(recheck, RECHECK_MS);
    return () => clearTimeout(id);
  }, [enabled, workspace, recheck]);

  return { workspace, recheck };
}
