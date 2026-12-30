import en from './messages/en.json' with { type: 'json' };
import fr from './messages/fr.json' with { type: 'json' };
import rw from './messages/rw.json' with { type: 'json' };

/** `over` on top of `base`, key by key, so a partial catalogue never shows a raw key. */
export function withFallback<T extends object>(base: T, over: object): T {
  const out: Record<string, unknown> = { ...(base as Record<string, unknown>) };
  for (const [k, v] of Object.entries(over)) {
    const under = out[k];
    out[k] = typeof v === 'object' && v && typeof under === 'object' && under ? withFallback(under, v) : v;
  }
  return out as T;
}

export const locales = ['rw', 'en', 'fr'] as const; // 'sw' reserved (ADR-0012)
export type Locale = (typeof locales)[number];
export const defaultLocale: Locale = 'rw';

export type Messages = typeof en;
// The app bundle swaps rw.json for rw.slim.json (no untranslated entries), so fill the gaps from English.
export const messages: Record<Locale, Messages> = { rw: withFallback<Messages>(en, rw), en, fr };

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

export type Values = Record<string, string | number>;

/** `translate(messages.en, 'auth.verify.subtitle', { phone })` — dotted keys, `{name}` interpolation.
 *  Never throws: an unknown key echoes the key, a missing value leaves `{name}` visible. */
export function translate(msgs: unknown, key: string, values?: Values): string {
  const raw = key.split('.').reduce<unknown>((node, part) => (node as Record<string, unknown> | undefined)?.[part], msgs);
  if (typeof raw !== 'string') return key;
  return raw.replace(/\{(\w+)\}/g, (_, name: string) => String(values?.[name] ?? `{${name}}`));
}

/** Locale for a request: `NEXT_LOCALE` cookie → Accept-Language → default. Locale is never in shop URLs. */
export function resolveLocale(cookieHeader: string | null | undefined, acceptLanguage: string | null | undefined): Locale {
  const m = /(?:^|;\s*)NEXT_LOCALE=([^;]+)/.exec(cookieHeader ?? '');
  const fromCookie = m?.[1] ? decodeURIComponent(m[1]) : undefined;
  return isLocale(fromCookie) ? fromCookie : negotiateLocale(acceptLanguage);
}
