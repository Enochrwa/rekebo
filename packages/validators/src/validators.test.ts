import { test } from 'node:test';
import assert from 'node:assert/strict';
import { isValidImei, normalisePhone } from './index.ts';
import { moneySchema, publicCodeSchema, slugSchema } from './schemas.ts';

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

import { readFileSync } from 'node:fs';
import { normaliseOtpCode } from './index.ts';

test('phone normalisation agrees with the shared fixture used by the backend tests', () => {
  const cases = JSON.parse(
    readFileSync(new URL('../fixtures/phone-cases.json', import.meta.url), 'utf8'),
  ) as { input: string; e164: string | null }[];
  for (const c of cases) assert.equal(normalisePhone(c.input), c.e164, c.input);
});

test('otp codes tolerate pasted separators but nothing else', () => {
  assert.equal(normaliseOtpCode('123 456'), '123456');
  assert.equal(normaliseOtpCode('123-456'), '123456');
  assert.equal(normaliseOtpCode('12345'), null);
  assert.equal(normaliseOtpCode('12345a'), null);
});
