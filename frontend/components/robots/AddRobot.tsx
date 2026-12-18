"use client";

import Link from "next/link";
import { useState } from "react";
import { enableRobot } from "@/lib/api";
import { useBase, useOnEngine } from "@/lib/backend";
import type { CatalogEntry } from "@/lib/types";
import { useApi } from "@/lib/useApi";
import { ActButton } from "../auth/SignIn";
import { ErrorNote } from "../ui";
import { UploadRobot } from "./UploadRobot";

function Catalog({ entries, onAdded }: { entries: CatalogEntry[]; onAdded: (entry: CatalogEntry) => void }) {
  const base = useBase();
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const available = entries.filter((e) => !e.in_fleet);
  if (available.length === 0) return null;
  async function add(entry: CatalogEntry) {
    setBusy(entry.robot_id);
    setError(null);
    try {
      await enableRobot(entry.robot_id, base);
      onAdded(entry);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(null);
    }
  }
  return (
    <div className="space-y-3">
      {error && <ErrorNote message={error} />}
      <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {available.map((e) => (
          <li key={e.robot_id} className="soft-card flex items-center justify-between gap-3 p-4">
            <div className="min-w-0">
              <div className="font-medium">{e.display_name}</div>
              <div className="truncate text-xs text-ink-3" title={e.model_source}>{e.maker}</div>
            </div>
            <ActButton onClick={() => void add(e)} disabled={busy !== null} aria-label={`Add ${e.short_name} to the fleet`}
              className="pill shrink-0 text-xs disabled:opacity-50">
              {busy === e.robot_id ? "Measuring…" : "+ Add"}
            </ActButton>
          </li>
        ))}
      </ul>
    </div>
  );
}

interface AddRobotProps {
  /** A catalog arm joined the active fleet. */
  onCatalogAdded: (robotId: string) => void;
  /** An uploaded robot joined the active fleet (or was stored as a model). */
  onUploaded: (robotId: string) => void;
  /** True when mounted inside the Lab itself, which already talks to the active engine. */
  inLab?: boolean;
}

/**
 * Add a catalog arm or upload a robot, on the backend this part of the page uses. On the engine outside the Lab
 * (e.g. from the Library page), the robot joins the visitor's own computer rather than the Library behind it, so it
 * says so and points to the Lab (D106). Inside the Lab it updates and selects the arm immediately.
 */
export function AddRobot({ onCatalogAdded, onUploaded, inLab = false }: AddRobotProps) {
  const onEngine = useOnEngine();
  const catalog = useApi<CatalogEntry[]>("/api/robots/catalog");
  const [ready, setReady] = useState<CatalogEntry | null>(null);
  const added = (entry: CatalogEntry) => {
    catalog.reload();
    if (onEngine && !inLab) setReady(entry);
    else onCatalogAdded(entry.robot_id);
  };
  return (
    <div className="space-y-3">
      {catalog.error && <ErrorNote message={catalog.error} />}
      {ready && (
        <p role="status" className="rounded-xl border border-good/40 bg-panel px-4 py-3 text-sm text-good">
          ✓ The {ready.short_name} is ready on your computer.{" "}
          <Link href={`/lab?robot=${encodeURIComponent(ready.robot_id)}`} className="underline">Use it in the Lab</Link>
        </p>
      )}
      {catalog.data && <Catalog entries={catalog.data} onAdded={added} />}
      <UploadRobot onAdded={onUploaded} inLab={inLab} />
    </div>
  );
}
