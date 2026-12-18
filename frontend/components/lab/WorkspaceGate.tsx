"use client";

import type { ReactNode } from "react";
import { BackendProvider, useWorkspace } from "@/lib/backend";
import { Loading } from "../ui";
import { EngineNeeded, EngineNeededNote } from "./EngineNeeded";
import { LabInApp, LabInAppNote } from "./LabInApp";

interface WorkspaceGateProps {
  children: ReactNode;
  /** Inside another page: a small note instead of the full start steps when no engine is running. */
  compact?: boolean;
}

/**
 * Work that needs simulation sits under this (D105, D106): on a site that simulates, the children run as usual; else
 * they talk to the engine on the visitor's computer; with neither, this says how to start one and keeps looking.
 * On the public website nothing runs: the Lab is in the Nimbotics app (D125), and this says so without looking for
 * an engine. Elsewhere, mount it only once the visitor has asked for work, because it may contact the engine.
 */
export function WorkspaceGate({ children, compact = false }: WorkspaceGateProps) {
  const { workspace, reason, appOnly, recheck } = useWorkspace();
  if (!workspace) return <Loading label="Finding where this can run…" />;
  if (appOnly) return compact ? <LabInAppNote /> : <LabInApp />;
  if (workspace.kind === "none") {
    return compact ? <EngineNeededNote reason={reason} onRecheck={recheck} />
      : <EngineNeeded reason={reason} onRecheck={recheck} />;
  }
  if (workspace.kind === "engine") return <BackendProvider base={workspace.base}>{children}</BackendProvider>;
  return <>{children}</>;
}
