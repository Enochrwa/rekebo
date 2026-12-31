import en from './messages/en.json' with { type: 'json' };
import fr from './messages/fr.json' with { type: 'json' };
import rw from './messages/rw.json' with { type: 'json' };

const UNTRANSLATED = '[rw-todo]';

function merge(base: unknown, over: unknown): unknown {
  if (over === undefined) return base;
  if (typeof over === 'string') return over.startsWith(UNTRANSLATED) ? base : over;
  if (typeof over !== 'object' || over === null || typeof base !== 'object' || base === null) return over;
  const patch = over as Record<string, unknown>;
  // Lists stay lists (the slim catalogue may hold one as an object with number keys).
  if (Array.isArray(base)) return base.map((item, i) => merge(item, patch[i]));
  const out: Record<string, unknown> = { ...(base as Record<string, unknown>) };
  for (const [k, v] of Object.entries(patch)) out[k] = merge(out[k], v);
  return out;
}

/** `over` on top of `base`, key by key: a missing or untranslated entry shows the base text,
 *  never a raw key or a translator's marker. */
export function withFallback<T extends object>(base: T, over: object): T {
  return merge(base, over) as T;
}

export const locales = ['rw', 'en', 'fr'] as const; // 'sw' reserved (ADR-0012)
export type Locale = (typeof locales)[number];
export const defaultLocale: Locale = 'rw';

export type Messages = typeof en;
// Gaps are filled from English. (The app bundle also swaps rw.json for the smaller rw.slim.json.)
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
