import type { TaskSpec, Vec3 } from "@/lib/types";

export interface Trace { points: Vec3[]; label: string; color: string; dashed?: boolean }

const W = 340;
const H = 200;
const PAD = 26;

function fit(points: [number, number][]) {
  const xs = points.map((p) => p[0]);
  const ys = points.map((p) => p[1]);
  const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
  const s = Math.min((W - 2 * PAD) / (x1 - x0 || 1), (H - 2 * PAD) / (y1 - y0 || 1));
  const ox = (W - (x1 - x0) * s) / 2;
  const oy = (H - (y1 - y0) * s) / 2;
  return { s, sx: (v: number) => ox + (v - x0) * s, sy: (v: number) => H - oy - (v - y0) * s };
}

/** A small top view for cards: the task and each robot's recorded hand path, without captions. */
export function MiniTopView({ task, traces }: { task: TaskSpec; traces: Trace[] }) {
  const corners = task.obstacles.flatMap((o) => [
    [o.center[1] - o.half_size[1], o.center[0] - o.half_size[0]], [o.center[1] + o.half_size[1], o.center[0] + o.half_size[0]],
  ] as [number, number][]);
  const pts: [number, number][] = [[task.start[1], task.start[0]], [task.target[1], task.target[0]], ...corners,
    ...traces.flatMap((t) => t.points.map((p) => [p[1], p[0]] as [number, number]))];
  const { s, sx, sy } = fit(pts);
  const poly = (ps: Vec3[]) => ps.map((p) => `${sx(p[1]).toFixed(1)},${sy(p[0]).toFixed(1)}`).join(" ");
  return (
    <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Top view of the task with each robot's hand path"
      className="w-full rounded-xl bg-panel-2/60">
      {task.obstacles.map((o) => (
        <rect key={o.name} x={sx(o.center[1] - o.half_size[1])} y={sy(o.center[0] + o.half_size[0])}
          width={2 * o.half_size[1] * s} height={2 * o.half_size[0] * s} rx={3} fill="var(--ink-3)" fillOpacity={0.3} />
      ))}
      {traces.map((t) => (
        <polyline key={t.label} points={poly(t.points)} fill="none" stroke={t.color} strokeWidth={3}
          strokeDasharray={t.dashed ? "6 5" : undefined} strokeLinecap="round" strokeLinejoin="round" />
      ))}
      <circle cx={sx(task.start[1])} cy={sy(task.start[0])} r={6} fill="var(--ink)" />
      <circle cx={sx(task.target[1])} cy={sy(task.target[0])} r={7} fill="none" stroke="var(--accent)" strokeWidth={3} />
    </svg>
  );
}
