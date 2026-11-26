const WIDTH = 1248;
const HEIGHT = 400;
const AXIS_Y = 340;
const ALONE_Y = 96;
const SAVED_X = 150;
const ROBOT_TICKS = [{ x: SAVED_X, label: "1st robot" }, { x: 470, label: "2nd" }, { x: 760, label: "3rd" }, { x: 1050, label: "4th" }];
const DESCRIPTION =
  "A schematic graph of the work to get a skill, for the first, second, third and later robots that need the same task. "
  + "Learning alone stays high for every robot. With Nimbotics it is the same for the first robot, then drops and stays low.";

/**
 * A drawing of the idea, not data: it has no scale and no numbers, and the caption under it says so.
 * Nimbotics has not measured this, so nothing here may be given values unless they come from stored runs.
 */
export function EffectGraph() {
  return (
    <figure className="space-y-10">
      <div className="overflow-x-auto">
        <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} role="img" aria-label={DESCRIPTION} fill="none" className="block h-auto w-full min-w-[640px]">
          <path d={`M0 1H${WIDTH}M0 ${AXIS_Y}H${WIDTH}`} stroke="var(--line)" />
          <path d={`M0 ${ALONE_Y}H${WIDTH}`} stroke="var(--ink-3)" strokeWidth="2" strokeDasharray="6 7" />
          <path d={`M0 ${ALONE_Y}H${SAVED_X}C300 ${ALONE_Y} 300 268 470 280C760 296 1000 302 ${WIDTH} 306`}
            stroke="var(--accent)" strokeWidth="3" strokeLinecap="round" />
          <circle cx={SAVED_X} cy={ALONE_Y} r="5" fill="var(--bg)" stroke="var(--accent)" strokeWidth="2" />
          <g fontSize="15">
            <text x={WIDTH} y={ALONE_Y - 20} textAnchor="end" fill="var(--ink-2)">Every robot learning it alone</text>
            <text x={WIDTH} y="286" textAnchor="end" fill="var(--accent)" fontWeight="500">With Nimbotics</text>
          </g>
          <g fontSize="14" fill="var(--ink-3)">
            <text x={SAVED_X} y={ALONE_Y + 34} textAnchor="middle" fill="var(--ink-2)">skill saved</text>
            <text x="0" y="30">Work to get the skill</text>
            {ROBOT_TICKS.map((tick) => <text key={tick.label} x={tick.x} y={AXIS_Y + 28} textAnchor="middle">{tick.label}</text>)}
            <text x="0" y={HEIGHT - 6}>Robots that need the same task</text>
          </g>
        </svg>
      </div>
      <figcaption className="text-[13px] text-ink-3">A drawing of the idea, not measured results.</figcaption>
    </figure>
  );
}
