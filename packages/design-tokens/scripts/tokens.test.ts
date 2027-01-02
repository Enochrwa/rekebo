import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { color, patternScene, semantic, touchTarget, truthLabel } from '../src/index.ts';

test('touch target meets 48px rule', () => assert.equal(touchTarget, 48));
test('all five truth labels exist', () =>
  assert.deepEqual(Object.keys(truthLabel).sort(), [
    'estimated',
    'inspected',
    'manufacturer',
    'measured',
    'reported',
  ]));
test('theme.css is in sync (run `pnpm --filter @rekebo/design-tokens build:css`)', () => {
  const css = readFileSync(new URL('../theme.css', import.meta.url), 'utf8');
  assert.ok(css.includes(`--color-teal-600: ${color.teal[600]};`));
  assert.ok(css.includes('--color-truth-estimated-bg'));
});

const lum = (hex: string) => {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r! + 0.7152 * g! + 0.0722 * b!;
};
const ratio = (a: string, b: string) => {
  const [hi, lo] = [lum(a), lum(b)].sort((x, y) => y - x);
  return (hi! + 0.05) / (lo! + 0.05);
};

for (const mode of ['light', 'dark'] as const) {
  test(`${mode} theme text meets WCAG AA (4.5:1)`, () => {
    const c = semantic[mode];
    for (const bg of [c.surface, c.card, c.muted]) {
      for (const fg of [c.text, c.textMuted, c.accent])
        assert.ok(ratio(fg, bg) >= 4.5, `${fg} on ${bg}: ${ratio(fg, bg).toFixed(2)}`);
    }
    assert.ok(ratio(c.onFill, c.fill) >= 4.5);
  });
}

test('the pattern is repeatable, mirrored and differs between seeds', () => {
  assert.deepEqual(patternScene('kimironko'), patternScene('kimironko'));
  assert.notDeepEqual(patternScene('kimironko'), patternScene('remera'));
  const shapes = patternScene('kimironko');
  const key = (x: number, s: (typeof shapes)[number]) => `${x},${s.cy},${s.r},${s.tone}`;
  const drawn = new Set(shapes.slice(6).map((s) => key(s.cx, s)));
  assert.ok(shapes.slice(6).every((s) => drawn.has(key(400 - s.cx, s))));
});
