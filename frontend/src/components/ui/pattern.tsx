import { PATTERN_BOX, patternScene } from '@rekebo/design-tokens';

/** Decorative imigongo pattern drawn from a seed. No hooks, so no-JavaScript pages can use it. */
export function Pattern({ seed, className = '' }: { seed: string; className?: string }) {
  return (
    <svg aria-hidden="true" focusable="false" viewBox={`0 0 ${PATTERN_BOX.width} ${PATTERN_BOX.height}`} preserveAspectRatio="xMidYMid slice" className={`rk-pattern ${className}`}>
      {patternScene(seed).map((d, i) => (
        <path key={i} className={`t${d.tone}`} d={`M${d.cx} ${d.cy - d.r}l${d.r} ${d.r}l-${d.r} ${d.r}l-${d.r}-${d.r}z`} />
      ))}
    </svg>
  );
}
