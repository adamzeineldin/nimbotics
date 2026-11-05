"use client";

import { useState } from "react";
import { useApiUrl } from "@/lib/backend";
import { useApi } from "@/lib/useApi";
import type { RobotSummary, StoredModel } from "@/lib/types";
import { WorkspaceGate } from "../lab/WorkspaceGate";
import { AddRobot } from "../robots/AddRobot";
import type { TaskGroup } from "../skills/grouping";
import { matchesSearch, type LibraryQuery, type LibrarySort } from "./query";
import { ModelCard } from "./ModelCard";
import { Paged } from "./Paged";
import { RobotPage } from "./RobotPage";
import { robotSkillCounts } from "./spread";
import { PrivateBadge } from "./Visibility";

const PAGE = 24;

/** Newest first, or the robots that know the most skills first. */
export function sortRobots(robots: RobotSummary[], groups: TaskGroup[], sort: LibrarySort): RobotSummary[] {
  const known = (id: string) => {
    const { own, learned } = robotSkillCounts(groups, id);
    return own + learned;
  };
  return [...robots].sort((a, b) => sort === "most"
    ? known(b.robot_id) - known(a.robot_id) || a.short_name.localeCompare(b.short_name)
    : b.created_at.localeCompare(a.created_at));
}

function FleetCard({ robot, skills, onOpen }: { robot: RobotSummary; skills: number; onOpen: () => void }) {
  const apiUrl = useApiUrl();
  return (
    <button type="button" onClick={onOpen} aria-label={`Open the ${robot.short_name}`} className="soft-card overflow-hidden text-left">
      {/* eslint-disable-next-line @next/next/no-img-element -- rendered by the backend from the loaded model */}
      <img src={apiUrl(robot.snapshot_url)} alt="" className="aspect-[4/3] w-full bg-panel-2 object-cover" />
      <div className="flex items-baseline justify-between gap-2 p-3.5">
        <div className="min-w-0">
          <div className="flex items-center gap-1.5">
            <span className="truncate font-medium">{robot.short_name}</span>
            {robot.visibility === "private" && <PrivateBadge />}
          </div>
          <div className="truncate text-xs text-ink-3">{robot.published_by ? `Shared by ${robot.mine ? "you" : robot.published_by}` : robot.maker}</div>
        </div>
        <span className="shrink-0 text-xs text-ink-3">{skills} {skills === 1 ? "skill" : "skills"}</span>
      </div>
    </button>
  );
}

interface RobotsViewProps {
  /** Every robot in the fleet (for the robot page). */
  robots: RobotSummary[];
  /** The robots that pass the search, sorted. */
  shown: RobotSummary[];
  groups: TaskGroup[];
  layoutName: (sceneId: string) => string;
  query: LibraryQuery;
  onChange: (patch: Partial<LibraryQuery>) => void;
  /** A robot joined the fleet: reload the shared robot list. */
  onFleetChanged: () => void;
  /** Only the viewer's own uploads ("Mine"). */
  mineOnly: boolean;
}

/** The fleet as paged cards; opening one shows the robot's page. Adding a robot sits behind one button. */
export function RobotsView({ robots, shown, groups, layoutName, query, onChange, onFleetChanged, mineOnly }: RobotsViewProps) {
  const [adding, setAdding] = useState(false);
  const models = useApi<StoredModel[]>("/api/robots/models");
  // Stored models know no skills, so a task filter hides them.
  const shownModels = query.task ? [] : (models.data ?? []).filter((m) => (!mineOnly || m.mine) && matchesSearch(query.q, [m.name]));
  const opened = query.open ? robots.find((r) => r.robot_id === query.open) : undefined;
  if (opened) {
    return <RobotPage robot={opened} robots={robots} groups={groups} layoutName={layoutName} onChange={onChange}
      onShared={onFleetChanged} />;
  }

  // A catalog arm opens its page; an upload stays put so its report (what Nimbotics completed) stays readable.
  const added = (id: string) => {
    onFleetChanged();
    setAdding(false);
    onChange({ open: id });
  };
  // A changed search or sort starts from the first page again.
  const listKey = `${query.q}|${query.sort}`;
  const count = (id: string) => {
    const { own, learned } = robotSkillCounts(groups, id);
    return own + learned;
  };

  return (
    <div className="space-y-6">
      <div className="flex justify-end">
        <button type="button" aria-expanded={adding} onClick={() => setAdding((a) => !a)} className="pill text-xs">
          {adding ? "Close" : "+ Add a robot"}
        </button>
      </div>
      {adding && (
        <section aria-label="Add a robot">
          {/* Adding measures the robot in MuJoCo, so it goes where simulation runs. */}
          <WorkspaceGate compact>
            <AddRobot onCatalogAdded={added} onUploaded={() => { onFleetChanged(); models.reload(); }} />
          </WorkspaceGate>
        </section>
      )}
      {shown.length === 0 && shownModels.length === 0 ? <p className="soft-card p-8 text-center text-sm text-ink-3">No robots match.</p> : shown.length > 0 && (
        <section aria-label="Fleet">
          <Paged key={listKey} items={shown} page={PAGE} className="grid grid-cols-[repeat(auto-fill,minmax(min(100%,200px),1fr))] gap-4"
            render={(r) => <FleetCard key={r.robot_id} robot={r} skills={count(r.robot_id)} onOpen={() => onChange({ open: r.robot_id })} />} />
        </section>
      )}
      {shownModels.length > 0 && (
        <section aria-label="Stored models">
          <h3 className="mb-1 text-sm font-medium">Stored models <span className="ml-1 font-normal text-ink-3">{shownModels.length}</span></h3>
          <p className="mb-3 text-xs text-ink-3">Uploaded robots kept as models: they are in the Library but cannot run tasks.</p>
          <Paged key={`models|${listKey}`} items={shownModels} page={PAGE}
            className="grid grid-cols-[repeat(auto-fill,minmax(min(100%,200px),1fr))] items-start gap-4"
            render={(m) => <ModelCard key={m.robot_id} model={m} onShared={models.reload} />} />
        </section>
      )}
    </div>
  );
}
