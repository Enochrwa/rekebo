'use client';

import { unwrap, type ApiClient } from '@rekebo/api-client';
import { useInfiniteQuery, useQuery } from '@tanstack/react-query';
import { useLocale, useTranslations } from 'next-intl';
import { lazy, Suspense, useMemo, useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { getPosition } from '@/lib/geo';
import { apiLang, publicClient } from '@/lib/public-client';
import { emptySearch, hasCriteria, serializeSearch, TIERS, toApiQuery, type Coords, type SearchState } from './search-state';
import { ResultCard } from './result-card';

// Dynamic import: MapLibre is fetched only when the map is opened, and never blocks the list.
const MapView = lazy(() => import('./map-view'));

type GeoStatus = 'idle' | 'asking' | 'granted' | 'denied' | 'unavailable';
interface Node { id: string; name: string; children?: Node[] }

function flatten(nodes: Node[], depth = 0): { id: string; name: string; depth: number }[] {
  return nodes.flatMap((n) => [{ id: n.id, name: n.name, depth }, ...flatten(n.children ?? [], depth + 1)]);
}

export function FindPage({
  initial = emptySearch, client = publicClient(), onChange, now = () => new Date(),
}: {
  initial?: SearchState;
  client?: ApiClient;
  /** Keeps the address bar in step (`/find?q=…`) so a search can be shared. */
  onChange?: (query: string) => void;
  now?: () => Date;
}) {
  const t = useTranslations();
  const locale = useLocale();
  const [draftQ, setDraftQ] = useState(initial.q);
  const [applied, setApplied] = useState<SearchState>(initial);
  const [coords, setCoords] = useState<Coords | null>(null);
  const [geo, setGeo] = useState<GeoStatus>('idle');
  const [mapOpen, setMapOpen] = useState(false);

  const districts = useQuery({
    queryKey: ['districts'],
    staleTime: 3_600_000,
    queryFn: async () => unwrap(await client.GET('/v1/admin-areas', { params: { query: { level: 'district', lang: apiLang() } } })),
  });
  const cats = useQuery({
    queryKey: ['categories'],
    staleTime: 3_600_000,
    queryFn: async () => unwrap(await client.GET('/v1/categories', { params: { query: { lang: apiLang() } } })),
  });
  const catOptions = useMemo(() => flatten((cats.data ?? []) as Node[]), [cats.data]);

  const apply = (patch: Partial<SearchState>) => {
    const next = { ...applied, q: draftQ, ...patch };
    setApplied(next);
    onChange?.(serializeSearch(next));
  };

  const queryKey = ['find', serializeSearch(applied), applied.near ? coords : null];
  const results = useInfiniteQuery({
    queryKey,
    initialPageParam: null as string | null,
    enabled: hasCriteria(applied) ? !applied.near || coords !== null || geo === 'denied' || geo === 'unavailable' : true,
    queryFn: async ({ pageParam }) =>
      unwrap(await client.GET('/v1/public/search', { params: { query: toApiQuery(applied, coords, pageParam, apiLang()) } })),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  });

  const shops = useMemo(() => results.data?.pages.flatMap((p) => p.shops) ?? [], [results.data]);
  const mappable = shops.filter((s) => s.location);

  async function locateMe() {
    setGeo('asking');
    const r = await getPosition({ enableHighAccuracy: false, timeout: 12_000, maximumAge: 120_000 });
    if (r.ok) {
      setCoords({ lat: r.lat, lng: r.lng });
      setGeo('granted');
      apply({ near: true, sort: 'distance' });
    } else {
      setGeo(r.reason === 'denied' ? 'denied' : 'unavailable');
      apply({ near: false, sort: 'relevance' });
    }
  }

  const clearAll = () => {
    setDraftQ('');
    setApplied(emptySearch);
    onChange?.('');
  };
  const nowDate = now();

  return (
    <main className="mx-auto max-w-2xl space-y-4 p-4 pb-16">
      <h1 className="text-2xl font-bold">{t('find.title')}</h1>

      <form
        role="search"
        action="/find"
        method="get"
        className="space-y-3"
        onSubmit={(e) => {
          e.preventDefault();
          apply({});
        }}
      >
        <div className="flex gap-2">
          <label className="sr-only" htmlFor="find-q">{t('find.searchLabel')}</label>
          <input
            id="find-q" name="q" type="search" value={draftQ} maxLength={80} autoComplete="off"
            onChange={(e) => setDraftQ(e.target.value)} placeholder={t('find.searchPlaceholder')}
            className="min-h-12 min-w-0 flex-1 rounded-lg border border-gray-300 bg-white px-3 text-base"
          />
          <button type="submit" className="min-h-12 rounded-lg bg-teal-600 px-5 font-semibold text-white">{t('find.search')}</button>
        </div>

        <details className="rounded-lg border border-gray-200 bg-white p-3" open={applied.district !== '' || applied.categories.length > 0 || applied.minTier !== 'none'}>
          <summary className="min-h-8 cursor-pointer font-medium">{t('find.filters')}</summary>
          <div className="mt-3 grid gap-3 sm:grid-cols-2">
            <label className="block space-y-1 text-sm font-medium">
              {t('find.district')}
              <select name="district" value={applied.district} onChange={(e) => apply({ district: e.target.value })} className="min-h-12 w-full rounded-lg border border-gray-300 bg-white px-2 text-base font-normal">
                <option value="">{t('find.anyDistrict')}</option>
                {(districts.data ?? []).map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
              </select>
            </label>
            <label className="block space-y-1 text-sm font-medium">
              {t('find.category')}
              <select name="category" value={applied.categories[0] ?? ''} onChange={(e) => apply({ categories: e.target.value ? [e.target.value] : [] })} className="min-h-12 w-full rounded-lg border border-gray-300 bg-white px-2 text-base font-normal">
                <option value="">{t('find.anyCategory')}</option>
                {catOptions.map((c) => <option key={c.id} value={c.id}>{`${'– '.repeat(c.depth)}${c.name}`}</option>)}
              </select>
            </label>
            <label className="block space-y-1 text-sm font-medium">
              {t('find.minTier')}
              <select name="tier" value={applied.minTier} onChange={(e) => apply({ minTier: e.target.value as SearchState['minTier'] })} className="min-h-12 w-full rounded-lg border border-gray-300 bg-white px-2 text-base font-normal">
                {TIERS.map((x) => <option key={x} value={x}>{t(`find.tiers.${x}`)}</option>)}
              </select>
            </label>
            <label className="block space-y-1 text-sm font-medium">
              {t('find.sort')}
              <select name="sort" value={applied.sort} onChange={(e) => apply({ sort: e.target.value as SearchState['sort'] })} className="min-h-12 w-full rounded-lg border border-gray-300 bg-white px-2 text-base font-normal">
                <option value="relevance">{t('find.sorts.relevance')}</option>
                <option value="distance" disabled={!coords}>{t('find.sorts.distance')}</option>
              </select>
            </label>
          </div>
        </details>
      </form>

      <section aria-labelledby="near-h" className="space-y-2 rounded-lg bg-teal-50 p-3">
        <h2 id="near-h" className="font-semibold">{t('find.near.title')}</h2>
        <p className="text-sm text-gray-800">{t('find.near.explain')}</p>
        {applied.near && coords ? (
          <div className="flex items-center justify-between gap-2">
            <p className="text-sm font-medium text-leaf-900">{t('find.near.on')}</p>
            <button type="button" className="min-h-12 px-2 text-sm underline" onClick={() => { setCoords(null); setGeo('idle'); apply({ near: false, sort: 'relevance' }); }}>{t('find.near.off')}</button>
          </div>
        ) : (
          <Button variant="secondary" type="button" loading={geo === 'asking'} onClick={() => void locateMe()}>{geo === 'asking' ? t('find.near.asking') : t('find.near.button')}</Button>
        )}
        {geo === 'denied' ? <Alert kind="info">{t('find.near.denied')}</Alert> : null}
        {geo === 'unavailable' ? <Alert kind="info">{t('find.near.unavailable')}</Alert> : null}
      </section>

      <div className="flex items-center justify-between">
        <p className="text-sm text-gray-600" role="status">{results.isSuccess ? t('find.count', { count: shops.length }) : ''}</p>
        <button type="button" aria-pressed={mapOpen} onClick={() => setMapOpen((v) => !v)} className="min-h-12 rounded-lg border border-gray-300 bg-white px-4 text-sm font-semibold">
          {mapOpen ? t('find.map.hide') : t('find.map.show')}
        </button>
      </div>

      {mapOpen ? (
        <Suspense fallback={<div role="status" className="grid h-72 place-items-center rounded-lg bg-gray-50 text-gray-600">{t('find.map.loading')}</div>}>
          <MapView shops={mappable} me={applied.near ? coords : null} label={t('find.map.label')} />
        </Suspense>
      ) : null}

      {results.isPending && results.fetchStatus !== 'idle' ? <div role="status" aria-busy="true" className="space-y-2">{[0, 1, 2].map((i) => <div key={i} className="h-28 animate-pulse rounded-lg bg-gray-100" />)}<span className="sr-only">{t('find.loading')}</span></div> : null}

      {results.isError ? (
        <div className="space-y-2">
          <Alert kind="error">{t('find.error')}</Alert>
          <Button variant="secondary" onClick={() => void results.refetch()}>{t('common.retry')}</Button>
        </div>
      ) : null}

      {results.isSuccess && shops.length === 0 ? (
        <div className="space-y-3 rounded-lg border border-dashed border-gray-300 p-6 text-center">
          <p className="font-semibold">{t('find.empty.title')}</p>
          <p className="text-gray-700">{t('find.empty.body')}</p>
          <Button variant="secondary" onClick={clearAll}>{t('find.empty.clear')}</Button>
        </div>
      ) : null}

      <ul className="space-y-3">
        {shops.map((s) => <ResultCard key={s.id} shop={s} t={t} locale={locale} now={nowDate} />)}
      </ul>

      {results.hasNextPage ? (
        <Button variant="secondary" loading={results.isFetchingNextPage} onClick={() => void results.fetchNextPage()}>{t('find.loadMore')}</Button>
      ) : null}
    </main>
  );
}
