import { MORPH_PITCH, MORPH_ROBOTS, MORPH_SIDE, MORPH_SPARKLES } from "./morphData";

const LABEL_SPACE = 44;
const DOT = 2;
const DESCRIPTION =
  `A grid of squares forms one robot, flashes, and re-forms as the next: ${MORPH_ROBOTS.map((r) => r.label.toLowerCase()).join(", ")}.`;

/** The hero drawing. The motion is all CSS (globals.css, `.morph-*`), so it also runs before any script loads. */
export function RobotMorph() {
  const dotOffset = MORPH_PITCH / 2 - DOT / 2;
  return (
    <svg viewBox={`0 0 ${MORPH_SIDE} ${MORPH_SIDE + LABEL_SPACE}`} role="img" aria-label={DESCRIPTION}
      className="block h-auto w-[560px] max-w-full">
      <defs>
        <pattern id="morph-dots" width={MORPH_PITCH} height={MORPH_PITCH} patternUnits="userSpaceOnUse">
          <rect x={dotOffset} y={dotOffset} width={DOT} height={DOT} fill="#243049" />
        </pattern>
      </defs>
      <rect width={MORPH_SIDE} height={MORPH_SIDE} fill="url(#morph-dots)" />
      {MORPH_SPARKLES.map((sparkle, index) => (
        <path key={index} className="morph-sparkle" style={{ animationDelay: `${sparkle.delay}s` }} d={sparkle.d} />
      ))}
      {MORPH_ROBOTS.map((robot, index) => {
        const first = index === 0 ? " morph-first" : "";
        return (
          <g key={robot.label}>
            {robot.parts.map((part, partIndex) => (
              <path key={partIndex} d={part.d} style={{ animationDelay: `${part.delay}s` }}
                className={`morph-part ${part.bright ? "morph-bright" : "morph-dim"}${first}`} />
            ))}
            <text x={MORPH_SIDE / 2} y={MORPH_SIDE + 28} style={{ animationDelay: `${robot.delay}s` }}
              className={`morph-label${first}`}>{robot.label}</text>
          </g>
        );
      })}
    </svg>
  );
}
