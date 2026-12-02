import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { color, touchTarget, truthLabel } from '../src/index.ts';

test('touch target meets 48px rule', () => assert.equal(touchTarget, 48));
test('all five truth labels exist', () =>
  assert.deepEqual(Object.keys(truthLabel).sort(), ['estimated', 'inspected', 'manufacturer', 'measured', 'reported']));
test('theme.css is in sync (run `pnpm --filter @rekebo/design-tokens build:css`)', () => {
  const css = readFileSync(new URL('../theme.css', import.meta.url), 'utf8');
  assert.ok(css.includes(`--color-teal-600: ${color.teal[600]};`));
  assert.ok(css.includes('--color-truth-estimated-bg'));
});
