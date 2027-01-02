'use client';

import { unwrap, type ApiClient } from '@rekebo/api-client';
import { useInfiniteQuery, useQuery } from '@tanstack/react-query';
import { useLocale, useTranslations } from 'next-intl';
import { lazy, Suspense, useMemo, useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Select } from '@/components/ui/field';
import { Icon } from '@/components/ui/icon';
import { Page, PageHeader } from '@/components/ui/page';
import { EmptyState, ErrorState, LoadingState } from '@/components/ui/states';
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

  const filtersOn = applied.district !== '' || applied.categories.length > 0 || applied.minTier !== 'none';

  return (
    <Page className="!gap-4">
      <PageHeader title={t('find.title')} />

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
            className="rk-input min-w-0 flex-1"
          />
          <button type="submit" className="rk-btn rk-btn-primary !px-4">
            <Icon name="find" />
            <span className="sr-only sm:not-sr-only">{t('find.search')}</span>
          </button>
        </div>

        <div className="flex flex-wrap gap-2">
          <button type="button" className="rk-choice flex-1 gap-2" aria-pressed={applied.near && coords !== null} disabled={geo === 'asking'} onClick={() => { if (applied.near && coords) { setCoords(null); setGeo('idle'); apply({ near: false, sort: 'relevance' }); } else void locateMe(); }}>
            <Icon name="pin" size={18} />
            {geo === 'asking' ? t('find.near.asking') : applied.near && coords ? t('find.near.on') : t('find.near.button')}
          </button>
          <button type="button" className="rk-choice" aria-pressed={mapOpen} onClick={() => setMapOpen((v) => !v)}>
            {mapOpen ? t('find.map.hide') : t('find.map.show')}
          </button>
        </div>
        <p className="rk-help !mt-0">{t('find.near.explain')}</p>
        {geo === 'denied' ? <Alert kind="info">{t('find.near.denied')}</Alert> : null}
        {geo === 'unavailable' ? <Alert kind="info">{t('find.near.unavailable')}</Alert> : null}

        <details className="rk-card !py-2" open={filtersOn}>
          <summary className="min-h-10 cursor-pointer content-center font-semibold">{t('find.filters')}</summary>
          <div className="mt-3 grid gap-3 pb-2 sm:grid-cols-2">
            <Select label={t('find.district')} name="district" value={applied.district} onChange={(e) => apply({ district: e.target.value })}>
              <option value="">{t('find.anyDistrict')}</option>
              {(districts.data ?? []).map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
            </Select>
            <Select label={t('find.category')} name="category" value={applied.categories[0] ?? ''} onChange={(e) => apply({ categories: e.target.value ? [e.target.value] : [] })}>
              <option value="">{t('find.anyCategory')}</option>
              {catOptions.map((c) => <option key={c.id} value={c.id}>{`${'– '.repeat(c.depth)}${c.name}`}</option>)}
            </Select>
            <Select label={t('find.minTier')} name="tier" value={applied.minTier} onChange={(e) => apply({ minTier: e.target.value as SearchState['minTier'] })}>
              {TIERS.map((x) => <option key={x} value={x}>{t(`find.tiers.${x}`)}</option>)}
            </Select>
            <Select label={t('find.sort')} name="sort" value={applied.sort} onChange={(e) => apply({ sort: e.target.value as SearchState['sort'] })}>
              <option value="relevance">{t('find.sorts.relevance')}</option>
              <option value="distance" disabled={!coords}>{t('find.sorts.distance')}</option>
            </Select>
          </div>
        </details>
      </form>

      <p className="text-sm text-gray-600" role="status">{results.isSuccess ? t('find.count', { count: shops.length }) : ''}</p>

      {mapOpen ? (
        <Suspense fallback={<div role="status" className="rk-skeleton grid !h-72 place-items-center text-gray-600">{t('find.map.loading')}</div>}>
          <MapView shops={mappable} me={applied.near ? coords : null} label={t('find.map.label')} />
        </Suspense>
      ) : null}

      {results.isPending && results.fetchStatus !== 'idle' ? <LoadingState label={t('find.loading')} /> : null}

      {results.isError ? <ErrorState message={t('find.error')} retryLabel={t('common.retry')} onRetry={() => void results.refetch()} /> : null}

      {results.isSuccess && shops.length === 0 ? (
        <EmptyState title={t('find.empty.title')} body={t('find.empty.body')}>
          <Button variant="secondary" onClick={clearAll}>{t('find.empty.clear')}</Button>
        </EmptyState>
      ) : null}

      <ul className="space-y-3">
        {shops.map((s) => <ResultCard key={s.id} shop={s} t={t} locale={locale} now={nowDate} />)}
      </ul>

      {results.hasNextPage ? (
        <Button variant="secondary" loading={results.isFetchingNextPage} onClick={() => void results.fetchNextPage()}>{t('find.loadMore')}</Button>
      ) : null}
    </Page>
  );
}
