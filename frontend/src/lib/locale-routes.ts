import { isLocale, locales } from '@rekebo/i18n';

/** Platform pages that have one address per language (S28-02). Shop pages never do (ADR-0009). */
export const LOCALISED_PATHS = ['/', '/find', '/pricing', '/legal/privacy', '/legal/terms'] as const;
export type LocalisedPath = (typeof LOCALISED_PATHS)[number];
export const LOCALE_HEADER = 'x-rekebo-locale';

export const localisedPath = (locale: string, path: LocalisedPath): string =>
  path === '/' ? `/${locale}` : `/${locale}${path}`;

/** `/fr/pricing` -> French `/pricing`; anything else is not a localised address. */
export function parseLocalised(pathname: string): { locale: string; path: LocalisedPath } | null {
  const [, first = '', ...rest] = pathname.replace(/\/+$/, '').split('/');
  if (!isLocale(first)) return null;
  const path = `/${rest.join('/')}`;
  const known = LOCALISED_PATHS.find((p) => p === path);
  return known ? { locale: first, path: known } : null;
}

/** Canonical and `hreflang` links. The unprefixed address negotiates a language: `x-default`. */
export function alternatesFor(site: string, path: LocalisedPath, current: string | null) {
  const unprefixed = `${site}${path === '/' ? '' : path}` || site;
  return {
    canonical: current ? `${site}${localisedPath(current, path)}` : unprefixed,
    languages: {
      ...Object.fromEntries(locales.map((l) => [l, `${site}${localisedPath(l, path)}`])),
      'x-default': unprefixed,
    },
  };
}
