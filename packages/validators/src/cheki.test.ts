import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { outcome, type ChekiAnswer } from './cheki.ts';

const data = JSON.parse(readFileSync(new URL('../fixtures/cheki.json', import.meta.url), 'utf8')) as {
  items: { key: string; critical: boolean }[];
  cases: { answers: Record<string, ChekiAnswer>; identity_match: boolean; grade: string; result: string }[];
};

test('outcome rules agree with the backend on the shared fixture', () => {
  for (const c of data.cases) assert.deepEqual(outcome(data.items, c.answers, c.identity_match), { grade: c.grade, result: c.result });
});
