import en from './messages/en.json' with { type: 'json' };
import fr from './messages/fr.json' with { type: 'json' };
import rw from './messages/rw.json' with { type: 'json' };

export const locales = ['rw', 'en', 'fr'] as const; // 'sw' reserved (ADR-0012)
export type Locale = (typeof locales)[number];
export const defaultLocale: Locale = 'rw';

export type Messages = typeof en;
export const messages: Record<Locale, Messages> = { rw, en, fr };

export function isLocale(value: string | null | undefined): value is Locale {
  return !!value && (locales as readonly string[]).includes(value);
}

/** Pick the best supported locale from an Accept-Language header (default: Kinyarwanda). */
export function negotiateLocale(acceptLanguage: string | null | undefined): Locale {
  if (!acceptLanguage) return defaultLocale;
  const ranked = acceptLanguage
    .split(',')
    .map((part) => {
      const [tag = '', q] = part.trim().split(';q=');
      return { lang: tag.toLowerCase().split('-')[0] ?? '', q: q ? Number(q) : 1 };
    })
    .filter((x) => !Number.isNaN(x.q))
    .sort((a, b) => b.q - a.q);
  const wanted = ranked.map((x) => (x.lang === 'kin' ? 'rw' : x.lang));
  return wanted.find(isLocale) ?? defaultLocale;
}

export { relativeTime } from './format.ts';
