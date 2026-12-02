import { test } from 'node:test';
import assert from 'node:assert/strict';
import { parity } from './check-parity.ts';
import { negotiateLocale } from '../src/index.ts';

test('all locales have identical keys', () => assert.deepEqual(parity().missing, []));
test('negotiateLocale', () => {
  assert.equal(negotiateLocale(undefined), 'rw');
  assert.equal(negotiateLocale('fr-FR,fr;q=0.9,en;q=0.8'), 'fr');
  assert.equal(negotiateLocale('en-US,en;q=0.9'), 'en');
  assert.equal(negotiateLocale('kin'), 'rw');
  assert.equal(negotiateLocale('de,es'), 'rw');
  assert.equal(negotiateLocale('en;q=0.5,fr;q=0.9'), 'fr');
});
