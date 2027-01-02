import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';

/** Guards for docs/architecture/design-system.md that a machine can check. */
const root = new URL('../../../', import.meta.url).pathname;
const sources = ['frontend/src', 'mobile/src', 'mobile/app'].flatMap((dir) =>
  (readdirSync(join(root, dir), { recursive: true }) as string[])
    .filter((f) => /\.(tsx?|css)$/.test(f) && !/\.test\./.test(f))
    .map((f) => join(dir, f)),
);
const offenders = (pattern: RegExp) =>
  sources.filter((f) => pattern.test(readFileSync(join(root, f), 'utf8')));

test('no blur or gradients (light on data)', () =>
  assert.deepEqual(offenders(/backdrop-blur|bg-gradient-|bg-linear-|linear-gradient\(/), []));
test('the thread colour is only used by the shared brand parts', () =>
  assert.deepEqual(offenders(/(bg|text|border)-thread-/), []));
