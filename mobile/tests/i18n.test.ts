import { messages } from '@rekebo/i18n';
import { translate } from '../src/lib/i18n';

test('translate resolves dotted keys and interpolates {name}', () => {
  expect(translate(messages.en, 'auth.verify.subtitle', { phone: '+250788123456' })).toBe('We sent a 6-digit code to +250788123456.');
  expect(translate(messages.fr, 'auth.errors.otpInvalid', { remaining: 2 })).toBe('Ce code est incorrect. Tentatives restantes : 2.');
  expect(translate(messages.en, 'auth.verify.resendIn', { seconds: 12 })).toBe('Send a new code in 12s');
});

test('translate never throws: unknown keys echo the key, missing values stay visible', () => {
  expect(translate(messages.en, 'no.such.key')).toBe('no.such.key');
  expect(translate(messages.en, 'auth')).toBe('auth'); // a namespace is not a string
  expect(translate(messages.en, 'auth.verify.resendIn')).toBe('Send a new code in {seconds}s');
});
