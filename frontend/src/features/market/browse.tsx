'use client';

import { unwrap } from '@rekebo/api-client';
import { LISTING_GRADES, type ListingGrade } from '@rekebo/validators';
import { useInfiniteQuery, useQuery } from '@tanstack/react-query';
import Link from 'next/link';
import { useLocale, useTranslations } from 'next-intl';
import { useState, type FormEvent } from 'react';
import { Button } from '@/components/ui/button';
import { Checkbox } from '@/components/ui/checkbox';
import { Problem } from '@/features/parts/common';
import { money } from '@/features/quotes/lib';
import { pickVariant } from '@/lib/format';
import { publicClient } from '@/lib/public-client';
import { field, fieldLabel, type T } from './common';

interface Filters { q: string; category: string; grade: ListingGrade | ''; maxPrice: string; inspected: boolean }
const NONE: Filters = { q: '', category: '', grade: '', maxPrice: '', inspected: false };

export function useDeviceCategories() {
  const lang = useLocale();
  const all = useQuery({
    queryKey: ['categories', lang],
    staleTime: 3_600_000,
    queryFn: async () => unwrap(await publicClient().GET('/v1/categories', { params: { query: { lang: lang as 'en' } } })),
  });
  type Node = NonNullable<typeof all.data>[number];
  const flat = (nodes: Node[]): Node[] => nodes.flatMap((n) => [n, ...flat(n.children ?? [])]);
  return flat(all.data ?? []).filter((c) => c.kind === 'device' && !c.children?.length);
}

export function Browse() {
  const t = useTranslations() as unknown as T;
  const lang = useLocale() as 'en';
  const categories = useDeviceCategories();
  const [draft, setDraft] = useState(NONE);
  const [filters, setFilters] = useState(NONE);
  const set = (part: Partial<Filters>) => setDraft((d) => ({ ...d, ...part }));
  const list = useInfiniteQuery({
    queryKey: ['market', filters, lang],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) =>
      unwrap(await publicClient().GET('/v1/public/listings', {
        params: {
          query: {
            lang,
            inspected_only: filters.inspected,
            ...(filters.q.trim() ? { q: filters.q.trim() } : {}),
            ...(filters.category ? { category_id: filters.category } : {}),
            ...(filters.grade ? { grade: [filters.grade] } : {}),
            ...(filters.maxPrice ? { max_price: Number(filters.maxPrice) } : {}),
            ...(pageParam ? { before: pageParam } : {}),
          },
        },
      })),
    getNextPageParam: (last) => last.next_cursor ?? null,
  });
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  return (
    <main className="mx-auto max-w-2xl space-y-4 p-6 pb-16">
      <h1 className="text-2xl font-bold">{t('market.title')}</h1>
      <p className="text-sm text-gray-600">{t('market.intro')}</p>
      <form className="grid gap-2 sm:grid-cols-2" onSubmit={(e: FormEvent) => { e.preventDefault(); setFilters(draft); }}>
        <label className={fieldLabel}>{t('market.search')}<input className={field} type="search" maxLength={60} value={draft.q} onChange={(e) => set({ q: e.target.value })} /></label>
        <label className={fieldLabel}>{t('market.category')}
          <select className={field} value={draft.category} onChange={(e) => set({ category: e.target.value })}>
            <option value="">{t('market.anyCategory')}</option>
            {categories.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
        </label>
        <label className={fieldLabel}>{t('market.yourGrade')}
          <select className={field} value={draft.grade} onChange={(e) => set({ grade: e.target.value as ListingGrade | '' })}>
            <option value="">{t('market.anyGrade')}</option>
            {LISTING_GRADES.map((g) => <option key={g} value={g}>{g.toUpperCase()}: {t(`market.grade.${g}`)}</option>)}
          </select>
        </label>
        <label className={fieldLabel}>{t('market.maxPrice')}<input className={field} inputMode="numeric" value={draft.maxPrice} onChange={(e) => set({ maxPrice: e.target.value.replace(/\D/g, '') })} /></label>
        <Checkbox label={t('market.inspectedOnly')} checked={draft.inspected} onChange={(e) => set({ inspected: e.target.checked })} />
        <Button type="submit">{t('market.search')}</Button>
      </form>
      <Problem error={list.error} />
      {list.isSuccess && items.length === 0 ? <p className="text-sm text-gray-600">{t('market.empty')}</p> : null}
      <ul className="divide-y divide-gray-200">
        {items.map((l) => {
          const photo = pickVariant(l.photos[0]?.variants, ['w480']);
          return (
            <li key={l.id}>
              <Link href={`/marketplace/${l.id}`} className="flex gap-3 py-3">
                {photo ? <img src={photo.url} alt="" loading="lazy" className="size-24 shrink-0 rounded-lg object-cover" /> : <div className="size-24 shrink-0 rounded-lg bg-gray-100" />}
                <div className="min-w-0 space-y-1">
                  <p className="font-semibold">{l.title}</p>
                  <p className="text-lg font-bold">{money(l.price, l.currency)}</p>
                  <p className="text-sm">
                    {t('market.sellerSays')} {l.declared.grade.toUpperCase()}
                    {', '}
                    {l.inspected ? `${t('market.inspection')} ${l.inspected.grade.toUpperCase()}` : t('market.notInspected')}
                  </p>
                  <p className="truncate text-sm text-gray-600">{l.shop?.name}{l.shop?.area_name ? `, ${l.shop.area_name}` : ''}</p>
                </div>
              </Link>
            </li>
          );
        })}
      </ul>
      {list.hasNextPage ? <Button variant="secondary" onClick={() => void list.fetchNextPage()}>{t('market.more')}</Button> : null}
    </main>
  );
}
