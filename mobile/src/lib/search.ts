import type { paths } from '@rekebo/api-client';
import { relativeTime, type Locale } from '@rekebo/i18n';

export const TIERS = ['none', 'basic', 'verified', 'trusted'] as const;
export type Tier = (typeof TIERS)[number];
export const SORTS = ['relevance', 'distance'] as const;
export type Sort = (typeof SORTS)[number];

export interface Coords {
  lat: number;
  lng: number;
}

export interface SearchFilters {
  q: string;
  districtId: string | null;
  categoryId: string | null;
  minTier: Tier;
  sort: Sort;
  /** Set only after the user granted location and tapped "near me". */
  coords: Coords | null;
}

export const emptyFilters: SearchFilters = { q: '', districtId: null, categoryId: null, minTier: 'none', sort: 'relevance', coords: null };

export type SearchQuery = NonNullable<paths['/v1/public/search']['get']['parameters']['query']>;

/** ~11 m precision is plenty for "near me" and keeps exact positions off the wire and out of logs. */
const round4 = (n: number): number => Math.round(n * 1e4) / 1e4;

/** UI filters → the exact query object GET /v1/public/search expects. Empty values are omitted. */
export function buildSearchQuery(f: SearchFilters, lang: Locale, cursor?: string | null, limit = 20): SearchQuery {
  const q = f.q.replace(/\s+/g, ' ').trim().slice(0, 80);
  const query: SearchQuery = { lang: lang === 'rw' || lang === 'en' || lang === 'fr' ? lang : 'rw', limit };
  if (q) query.q = q;
  if (f.districtId) query.district = f.districtId;
  if (f.categoryId) query.category = [f.categoryId];
  if (f.minTier !== 'none') query.min_tier = f.minTier;
  if (f.coords) {
    query.lat = round4(f.coords.lat);
    query.lng = round4(f.coords.lng);
  }
  // Distance sorting is meaningless without a position; never ask the server for it.
  query.sort = f.coords && f.sort === 'distance' ? 'distance' : 'relevance';
  if (cursor) query.cursor = cursor;
  return query;
}

export function activeFilterCount(f: SearchFilters): number {
  return [f.districtId, f.categoryId, f.minTier !== 'none' ? 1 : null, f.coords ? 1 : null].filter(Boolean).length;
}

/** "85 m", "1.2 km", "14 km". Distances under 100 m are shown as "< 100 m" (we never claim more precision than the pin has). */
export function formatDistance(meters: number | null | undefined, locale: Locale = 'en'): string | null {
  if (meters == null || !Number.isFinite(meters) || meters < 0) return null;
  const dec = locale === 'fr' ? ',' : '.';
  if (meters < 100) return '< 100 m';
  if (meters < 1000) return `${Math.round(meters / 10) * 10} m`;
  if (meters < 10_000) return `${(meters / 1000).toFixed(1).replace('.', dec)} km`;
  return `${Math.round(meters / 1000)} km`;
}

/** 12500 → "12,500" (fr: narrow no-break space). */
export function groupThousands(n: number, locale: Locale = 'en'): string {
  return String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, locale === 'fr' ? ' ' : ',');
}

/** "5,000 RWF", "5,000–8,000 RWF", or null when the shop gave no price (screens say "ask for price"). */
export function formatPrice(min: number | null | undefined, max: number | null | undefined, currency = 'RWF', locale: Locale = 'en'): string | null {
  if (min == null) return null;
  if (max == null || max === min) return `${groupThousands(min, locale)} ${currency}`;
  return `${groupThousands(min, locale)}–${groupThousands(max, locale)} ${currency}`;
}

export type Freshness = 'fresh' | 'ok' | 'stale';

export interface FreshnessInfo {
  level: Freshness;
  /** i18n key of the chip label. */
  key: string;
  /** "3 days ago" in the user's language; null when we do not know when it was confirmed. */
  ago: string | null;
}

export function freshnessInfo(level: Freshness, lastConfirmedAt: string | null | undefined, now: Date, locale: Locale): FreshnessInfo {
  const known = lastConfirmedAt && !Number.isNaN(new Date(lastConfirmedAt).getTime());
  return {
    level,
    key: `mobile.freshness.${level}`,
    ago: known ? relativeTime(lastConfirmedAt, now, locale) : null,
  };
}

const digits = (s: string): string => s.replace(/\D/g, '');

/** E.164-ish for wa.me: "0788 123 456" → 250788123456; "+250 788…" → 250788…; null if it cannot be a phone. */
export function whatsappDigits(phone: string | null | undefined, defaultCountry = '250'): string | null {
  if (!phone) return null;
  let d = digits(phone);
  if (d.startsWith('00')) d = d.slice(2);
  else if (d.startsWith('0') && !phone.trim().startsWith('+')) d = defaultCountry + d.slice(1);
  return d.length >= 9 && d.length <= 15 ? d : null;
}

export const whatsappUrl = (phone: string | null | undefined, text?: string): string | null => {
  const d = whatsappDigits(phone);
  return d ? `https://wa.me/${d}${text ? `?text=${encodeURIComponent(text)}` : ''}` : null;
};

export const telUrl = (phone: string | null | undefined): string | null => {
  const d = whatsappDigits(phone);
  return d ? `tel:+${d}` : null;
};
