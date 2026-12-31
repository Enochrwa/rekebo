import { test } from 'node:test';
import assert from 'node:assert/strict';
import { messages, resolveLocale, translate } from '../src/index.ts';

test('translate: dotted keys, interpolation, never throws', () => {
  assert.equal(translate(messages.en, 'auth.verify.subtitle', { phone: '+250788123456' }), 'We sent a 6-digit code to +250788123456.');
  assert.equal(translate(messages.fr, 'duka.opensAt', { day: 'lun.', time: '08:00' }), 'ouvre lun. à 08:00');
  assert.equal(translate(messages.en, 'no.such.key'), 'no.such.key');
  assert.equal(translate(messages.en, 'auth'), 'auth'); // a namespace is not a string
  assert.equal(translate(messages.en, 'auth.verify.resendIn'), 'Send a new code in {seconds}s');
  assert.equal(translate(undefined, 'x.y'), 'x.y');
});

test('resolveLocale: cookie beats Accept-Language beats default', () => {
  assert.equal(resolveLocale('a=1; NEXT_LOCALE=fr; b=2', 'en'), 'fr');
  assert.equal(resolveLocale('NEXT_LOCALE=xx', 'fr-FR,fr;q=0.9'), 'fr'); // invalid cookie ignored
  assert.equal(resolveLocale(undefined, 'en-GB,en;q=0.8'), 'en');
  assert.equal(resolveLocale(null, 'rw'), 'rw');
  assert.equal(resolveLocale('', 'de'), 'rw'); // unsupported → default
  assert.equal(resolveLocale('xNEXT_LOCALE=fr', null), 'rw'); // not a cookie boundary
});

test('rw fallback keeps lists as lists and never shows the translator marker', () => {
  assert.ok(Array.isArray(messages.rw.legal.terms.sections));
  assert.ok(Array.isArray(messages.rw.legal.privacy.sections));
  assert.ok(!JSON.stringify(messages.rw).includes('[rw-todo]'));
});
