import { HILL_BOX, HILL_STRETCH, hillScene } from '@rekebo/design-tokens';

/** Decorative horizon drawn from a seed. No hooks, so the no-JavaScript public pages can use it. */
export function Hills({ seed, className = '' }: { seed: string; className?: string }) {
  const { sun, layers, trail } = hillScene(seed);
  return (
    <svg aria-hidden="true" focusable="false" viewBox={`0 0 ${HILL_BOX.width} ${HILL_BOX.height}`} preserveAspectRatio="xMidYMax slice" className={`rk-hills ${className}`}>
      <circle className="sun" cx={sun.cx} cy={sun.cy} r={sun.r} />
      {layers.map((l, i) => (
        <g key={i} className={`h${i + 1}`}>
          {l.hills.map((h) => <ellipse key={h.cx} cx={h.cx} cy={h.cy} rx={h.r * HILL_STRETCH} ry={h.r} />)}
          <rect x="0" y={l.base} width={HILL_BOX.width} height={HILL_BOX.height - l.base} />
        </g>
      ))}
      <path className="trail" d={`M${trail.map((p) => p.join(' ')).join('L')}`} />
    </svg>
  );
}
