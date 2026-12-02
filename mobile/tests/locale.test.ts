jest.mock('expo-localization', () => ({ getLocales: () => [{ languageCode: 'fr' }] }));
import { pickLocale } from '../src/lib/locale';

test('pickLocale maps device languages and defaults to Kinyarwanda', () => {
  expect(pickLocale(['fr'])).toBe('fr');
  expect(pickLocale(['de', 'en'])).toBe('en');
  expect(pickLocale(['kin'])).toBe('rw');
  expect(pickLocale(['de'])).toBe('rw');
  expect(pickLocale([null, undefined])).toBe('rw');
});
