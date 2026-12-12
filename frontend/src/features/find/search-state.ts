export const TIERS = ['none', 'basic', 'verified', 'trusted'] as const;
export type Tier = (typeof TIERS)[number];
export type Sort = 'relevance' | 'distance';
export const PAGE_SIZE = 20;

export interface SearchState {
  q: string;
  district: string;
  categories: string[];
  minTier: Tier;
  sort: Sort;
  /** "Near me" was switched on; the coordinates themselves stay in memory, never in the URL. */
  near: boolean;
}

export const emptySearch: SearchState = { q: '', district: '', categories: [], minTier: 'none', sort: 'relevance', near: false };

type ParamSource = { get(name: string): string | null; getAll(name: string): string[] };

/** URL → state. Unknown / malformed values fall back to defaults so a hand-edited link never breaks. */
export function parseSearch(params: ParamSource): SearchState {
  const tier = params.get('tier') as Tier | null;
  const sort = params.get('sort');
  return {
    q: (params.get('q') ?? '').slice(0, 80),
    district: params.get('district') ?? '',
    categories: params.getAll('category').filter(Boolean),
    minTier: tier && (TIERS as readonly string[]).includes(tier) ? tier : 'none',
    sort: sort === 'distance' ? 'distance' : 'relevance',
    near: params.get('near') === '1',
  };
}

/** State → query string (defaults omitted so shared links stay short). */
export function serializeSearch(s: SearchState): string {
  const p = new URLSearchParams();
  if (s.q.trim()) p.set('q', s.q.trim());
  if (s.district) p.set('district', s.district);
  for (const c of s.categories) p.append('category', c);
  if (s.minTier !== 'none') p.set('tier', s.minTier);
  if (s.sort !== 'relevance') p.set('sort', s.sort);
  if (s.near) p.set('near', '1');
  return p.toString();
}

export interface Coords { lat: number; lng: number }

/**
 * State → API query. Distance sort and `near` only apply when we really have a position
 * (the API answers 422 `search.distance_needs_point` otherwise). Coordinates are rounded to
 * 3 decimals (~100 m): enough for ranking, and we never hold a precise home location.
 */
export function toApiQuery(s: SearchState, coords: Coords | null, cursor?: string | null, lang: 'rw' | 'en' | 'fr' = 'rw') {
  const hasPoint = s.near && coords !== null;
  return {
    ...(s.q.trim() ? { q: s.q.trim() } : {}),
    ...(s.district ? { district: s.district } : {}),
    ...(s.categories.length ? { category: s.categories } : {}),
    min_tier: s.minTier,
    sort: hasPoint && s.sort === 'distance' ? ('distance' as const) : ('relevance' as const),
    ...(hasPoint ? { lat: round3(coords!.lat), lng: round3(coords!.lng) } : {}),
    ...(cursor ? { cursor } : {}),
    limit: PAGE_SIZE,
    lang,
  };
}

const round3 = (n: number) => Math.round(n * 1000) / 1000;

/** True when the user asked for something the search can act on (a query or any filter). */
export const hasCriteria = (s: SearchState) => !!(s.q.trim() || s.district || s.categories.length || s.minTier !== 'none' || s.near);
