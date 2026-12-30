import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { slim, source, target } from './slim-rw.ts';
import { messages, withFallback } from '../src/index.ts';

test('rw.slim.json is up to date (pnpm --filter @rekebo/i18n slim)', () => {
  assert.deepEqual(JSON.parse(readFileSync(target, 'utf8')), slim(source()));
});
test('what the slim file leaves out reads as English', () => {
  const filled = withFallback(messages.en, slim(source()));
  assert.deepEqual(Object.keys(filled).sort(), Object.keys(messages.en).sort());
  assert.equal(withFallback({ a: { b: 'x', c: 'y' } }, { a: { b: 'z' } }).a.c, 'y');
});
