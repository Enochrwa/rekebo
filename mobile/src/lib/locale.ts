import { getLocales } from 'expo-localization';
import { defaultLocale, isLocale, messages, type Locale } from '@rekebo/i18n';

/** Device language → supported locale (Kinyarwanda is the default). */
export function pickLocale(deviceCodes: (string | null | undefined)[]): Locale {
  for (const code of deviceCodes) {
    const base = code?.toLowerCase().split('-')[0];
    const mapped = base === 'kin' ? 'rw' : base;
    if (isLocale(mapped)) return mapped;
  }
  return defaultLocale;
}

export function deviceLocale(): Locale {
  return pickLocale(getLocales().map((l) => l.languageCode));
}

export const t = (locale: Locale) => messages[locale];
