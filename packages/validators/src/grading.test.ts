import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { supportedGrade, type DeviceChecks } from './grading.ts';

const cases: { checks: DeviceChecks; grade: string }[] = JSON.parse(
  readFileSync(new URL('../fixtures/grading.json', import.meta.url), 'utf8'),
);

test('the grade preview matches the server on every shared case', () => {
  for (const c of cases) assert.equal(supportedGrade(c.checks), c.grade, JSON.stringify(c.checks));
});
