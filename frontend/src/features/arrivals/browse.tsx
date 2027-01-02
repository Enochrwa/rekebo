'use client';

import { EmptyState } from '@/components/ui/states';
import { unwrap } from '@rekebo/api-client';
import { useInfiniteQuery } from '@tanstack/react-query';
import { useLocale, useTranslations } from 'next-intl';
import Link from 'next/link';
import { useState } from 'react';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { useCategories } from '@/features/common/categories';
import { input, label, Problem } from '@/features/parts/common';
import type { T } from '@/features/social/api';
import { CONDITIONS, type Condition } from './api';
import { ArrivalCard } from './card';

export function ArrivalBrowse() {
  const t = useTranslations() as unknown as T;
  const lang = useLocale();
  const auth = useAuthManager();
  const [upcoming, setUpcoming] = useState(false);
  const [category, setCategory] = useState('');
  const [condition, setCondition] = useState<Condition | ''>('');
  const [q, setQ] = useState('');
  const categories = useCategories();
  const term = q.trim().length >= 2 ? q.trim() : '';
  const list = useInfiniteQuery({
    queryKey: ['arrivals', lang, upcoming, category, condition, term],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) =>
      unwrap(await auth.client.GET('/v1/public/arrivals', {
        params: { query: { lang: lang as 'en', upcoming, ...(category ? { category_id: category } : {}), ...(condition ? { condition } : {}), ...(term ? { q: term } : {}), ...(pageParam ? { cursor: pageParam } : {}) } },
      })),
    getNextPageParam: (l) => l.next_cursor ?? null,
  });
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  // Only things a shop can sell as an arrival.
  const choices = (categories.data ?? []).filter((c) => c.kind === 'device' || c.kind === 'product');
  return (
    <section className="space-y-4">
      <header className="space-y-1">
        <h1 className="rk-title">{t('arrivals.title')}</h1>
        <Link href="/me/arrivals" className="text-teal-700 underline">{t('arrivals.mineTitle')}</Link>
      </header>
      <div role="group" className="flex gap-2">
        {[false, true].map((v) => (
          <Button key={String(v)} variant={upcoming === v ? 'primary' : 'secondary'} aria-pressed={upcoming === v} onClick={() => setUpcoming(v)}>{t(v ? 'arrivals.upcoming' : 'arrivals.onSale')}</Button>
        ))}
      </div>
      <label className={label}>{t('arrivals.search')}<input className={input} type="search" value={q} maxLength={60} onChange={(e) => setQ(e.target.value)} /></label>
      <label className={label}>{t('arrivals.category')}
        <select className={input} value={category} onChange={(e) => setCategory(e.target.value)}>
          <option value="">{t('arrivals.allCategories')}</option>
          {choices.map((c) => <option key={c.id} value={c.id}>{`${'— '.repeat(c.depth)}${c.name}`}</option>)}
        </select>
      </label>
      <label className={label}>{t('arrivals.conditionLabel')}
        <select className={input} value={condition} onChange={(e) => setCondition(e.target.value as Condition | '')}>
          <option value="">{t('arrivals.anyCondition')}</option>
          {CONDITIONS.map((c) => <option key={c} value={c}>{t(`arrivals.condition.${c}`)}</option>)}
        </select>
      </label>
      <Problem error={list.error} />
      {list.isSuccess && items.length === 0 ? <EmptyState title={t('arrivals.empty')} /> : null}
      <ul className="space-y-4">{items.map((a) => <li key={a.id}><ArrivalCard item={a} /></li>)}</ul>
      {list.hasNextPage ? <Button variant="secondary" onClick={() => void list.fetchNextPage()}>{t('arrivals.loadMore')}</Button> : null}
    </section>
  );
}
