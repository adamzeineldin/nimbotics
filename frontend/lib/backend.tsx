"use client";

import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { API_BASE, ENGINE_BASE, apiUrl } from "./api";
import { markEngineSeen, type SeenStorage } from "./engineInstall";
import { explainFailure, isSafariUserAgent, readEngineAnswer, type AccessPermission, type EngineReason } from "./engineReach";
import { engineAllowed, isLoopbackBase, pickWorkspace, siteSimulates, type HealthLike, type Workspace } from "./workspacePick";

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
// Chrome names the permission for reaching this computer "loopback-network" from version 145, "local-network-access"
// before; other browsers know neither and throw.
const ACCESS_PERMISSIONS = ["loopback-network", "local-network-access"];

async function health(base: string): Promise<HealthLike | null> {
  try {
    const res = await fetch(`${base}/api/health`, { cache: "no-store", signal: AbortSignal.timeout(HEALTH_TIMEOUT_MS) });
    return res.ok ? ((await res.json()) as HealthLike) : null;
  } catch {
    return null;
  }
}

async function accessPermission(): Promise<AccessPermission> {
  for (const name of ACCESS_PERMISSIONS) {
    try {
      return (await navigator.permissions.query({ name: name as PermissionName })).state;
    } catch {
      // Not a permission this browser knows: try the next name.
    }
  }
  return null;
}

/** An opaque request resolves whenever anything answers, even a program that never lets this site read it. */
async function somethingAnswers(base: string): Promise<boolean> {
  try {
    await fetch(`${base}/api/health`, { mode: "no-cors", cache: "no-store", signal: AbortSignal.timeout(HEALTH_TIMEOUT_MS) });
    return true;
  } catch {
    return false;
  }
}

interface EngineProbe {
  health: HealthLike | null;
  reason: EngineReason | null;
}

/** The engine's health, or why there is none this site can use (one message per reason, lib/engineReach.ts). */
async function probeEngine(base: string): Promise<EngineProbe> {
  try {
    const res = await fetch(`${base}/api/health`, { cache: "no-store", signal: AbortSignal.timeout(HEALTH_TIMEOUT_MS) });
    const answer = readEngineAnswer(res.ok ? await res.json().catch(() => null) : null);
    return "health" in answer ? { health: answer.health as HealthLike, reason: null } : { health: null, reason: answer.reason };
  } catch (e) {
    const known = {
      timedOut: e instanceof DOMException && e.name === "TimeoutError",
      permission: await accessPermission(),
      safari: isSafariUserAgent(navigator.userAgent),
      siteSecure: window.location.protocol === "https:",
      siteLocal: isLoopbackBase(window.location.origin),
      answered: false,
    };
    // A second, opaque request only when its answer can change the reason (refused against wrong service).
    const first = explainFailure(known);
    if (first !== "refused") return { health: null, reason: first };
    return { health: null, reason: explainFailure({ ...known, answered: await somethingAnswers(base) }) };
  }
}

export interface WorkspaceState {
  /** null while the first check runs. */
  workspace: Workspace | null;
  /** Why no engine can be used, when the workspace is none because of the engine; null otherwise. */
  reason: EngineReason | null;
  /** Nothing can run here because this is the public website: the Lab is in the Nimbotics app (D125). */
  appOnly: boolean;
  recheck: () => void;
}

/**
 * Where work runs: the site, the engine on this computer, or nowhere yet (checked again every few seconds). The
 * engine is contacted only when the site cannot simulate and `enabled` says the visitor asked for work: browsers may
 * ask permission before a website reaches localhost, so nobody who is only browsing should ever see that question.
 */
export function useWorkspace(enabled = true): WorkspaceState {
  const [found, setFound] = useState<{ workspace: Workspace; reason: EngineReason | null; appOnly: boolean } | null>(null);
  const [tick, setTick] = useState(0);
  const recheck = useCallback(() => setTick((t) => t + 1), []);
  const workspace = found?.workspace ?? null;

  useEffect(() => {
    if (!enabled) return;
    let cancelled = false;
    void (async () => {
      const site = await health(API_BASE);
      // The public website never contacts an engine (D125): only the app's pages and local development do.
      const mayUseEngine = engineAllowed(window.location.origin);
      const engine = siteSimulates(site) || !mayUseEngine ? { health: null, reason: null } : await probeEngine(ENGINE_BASE);
      const picked = pickWorkspace(site, engine.health, API_BASE, ENGINE_BASE);
      if (picked.kind === "engine") markEngineSeen(browserStorage());
      const appOnly = picked.kind === "none" && !mayUseEngine;
      if (!cancelled) setFound({ workspace: picked, reason: picked.kind === "none" ? engine.reason : null, appOnly });
    })();
    return () => { cancelled = true; };
  }, [tick, enabled]);

  const appOnly = found?.appOnly ?? false;
  // Keep looking while nothing can run, so starting the engine is enough: no reload needed.
  useEffect(() => {
    if (!enabled || workspace?.kind !== "none" || appOnly) return;
    const id = setTimeout(recheck, RECHECK_MS);
    return () => clearTimeout(id);
  }, [enabled, workspace, appOnly, recheck]);

  return { workspace, reason: found?.reason ?? null, appOnly, recheck };
}

/** This browser's localStorage, or null where reading it throws (blocked site data, some private windows). */
export function browserStorage(): SeenStorage | null {
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}
