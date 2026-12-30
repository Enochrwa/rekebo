import { test } from 'node:test';
import assert from 'node:assert/strict';
import { status, cell } from './sw-prep.ts';
import { isLocale } from '../src/index.ts';

test('whatever Kiswahili exists matches English keys and placeholders', () => {
  const { unknown, broken } = status();
  assert.deepEqual(unknown, []);
  assert.deepEqual(broken, []);
});
test('sw is prepared but not offered to anyone yet', () => assert.equal(isLocale('sw'), false));
test('translator export cannot carry formulas', () => assert.equal(cell('=1'), `"'=1"`));
