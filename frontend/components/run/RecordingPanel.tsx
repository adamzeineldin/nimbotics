"use client";

import { useApiUrl } from "@/lib/backend";
import { readRecording, recordingHeadline, streamLine } from "@/lib/recordingWords";
import type { RunRecord } from "@/lib/types";
import { Disclosure } from "../ui";

interface RecordingPanelProps {
  run: RunRecord;
  /** Open the recording drawer immediately (used in the Lab when the arm recorded onboard sensor or camera streams). */
  defaultOpen?: boolean;
}

/**
 * What was recorded while the run executed: the robot's state, the commands sent to it, its sensors and its own
 * cameras, one sample per video frame. Read from the stored run record; nothing is shown for a run with no recording.
 */
export function RecordingPanel({ run, defaultOpen = false }: RecordingPanelProps) {
  const apiUrl = useApiUrl();
  const recording = readRecording(run.results);
  const error = typeof run.results.recording_error === "string" ? run.results.recording_error : null;
  if (!recording) {
    return error ? <p className="text-xs text-ink-3">Episode data was not recorded: {error}</p> : null;
  }
  const robotCameras = recording.cameras.filter((c) => c.role === "robot_camera");
  const { recording: manifestUrl, recording_data: dataUrl } = run.artifacts;
  return (
    <Disclosure summary="Recorded data" hint={recordingHeadline(recording)} open={defaultOpen || undefined}>
      <div className="space-y-3 text-xs text-ink-2">
        <p>
          One sample per video frame, labelled {recording.success ? "as a run that passed its checks" : "as a run that failed its checks"}.
          Every value was read from the simulated state; none of it is from a physical robot.
        </p>
        <ul className="grid gap-x-6 gap-y-0.5 sm:grid-cols-2">
          {recording.streams.map((s) => <li key={`${s.kind}:${s.name}`}>{streamLine(s)}</li>)}
        </ul>
        {robotCameras.length > 0 && (
          <div className="grid gap-3 sm:grid-cols-2">
            {robotCameras.map((c) => (
              <figure key={c.name} className="space-y-1">
                <video src={apiUrl(c.url)} controls muted playsInline className="w-full border border-line bg-black"
                  style={{ aspectRatio: `${c.width} / ${c.height}` }} />
                <figcaption><span className="font-mono">{c.name}</span> on {c.mounted_on} · {c.width}×{c.height} · {c.frames} frames</figcaption>
              </figure>
            ))}
          </div>
        )}
        {recording.notes.length > 0 && (
          <ul className="list-disc space-y-0.5 pl-5 text-ink-3">{recording.notes.map((n) => <li key={n}>{n}</li>)}</ul>
        )}
        <p className="flex flex-wrap gap-x-4 gap-y-1">
          {dataUrl && <a href={apiUrl(dataUrl)} download className="text-accent hover:underline">Download the numbers (.npz)</a>}
          {manifestUrl && <a href={apiUrl(manifestUrl)} download className="text-accent hover:underline">Download the description (.json)</a>}
        </p>
      </div>
    </Disclosure>
  );
}
