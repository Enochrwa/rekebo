import { test } from 'node:test';
import assert from 'node:assert/strict';
import { isValidImei, moneySchema, normalisePhone, publicCodeSchema, slugSchema } from './index.ts';

test('phone normalisation', () => {
  assert.equal(normalisePhone('0788 123 456'), '+250788123456');
  assert.equal(normalisePhone('+250788123456'), '+250788123456');
  assert.equal(normalisePhone('250788123456'), '+250788123456');
  assert.equal(normalisePhone('00250788123456'), '+250788123456');
  assert.equal(normalisePhone('12'), null);
  assert.equal(normalisePhone('abc'), null);
});
test('slug rules', () => {
  assert.equal(slugSchema.parse(' Akim-Electronics '), 'akim-electronics');
  for (const bad of ['ab', 'a--b', '-ab', 'ab-', 'has space', 'x'.repeat(33), 'admin', 'rw', 'api'])
    assert.equal(slugSchema.safeParse(bad).success, false, bad);
});
test('money has no floats', () => {
  assert.equal(moneySchema.safeParse({ amount: 35000, currency: 'RWF' }).success, true);
  assert.equal(moneySchema.safeParse({ amount: 350.5, currency: 'RWF' }).success, false);
  assert.equal(moneySchema.safeParse({ amount: 1, currency: 'rwf' }).success, false);
});
test('public code alphabet', () => {
  assert.equal(publicCodeSchema.safeParse('0123456789AB').success, true);
  assert.equal(publicCodeSchema.safeParse('0123456789AU').success, false);
});
test('imei luhn', () => {
  assert.equal(isValidImei('356938035643809'), true);
  assert.equal(isValidImei('356938035643808'), false);
});
