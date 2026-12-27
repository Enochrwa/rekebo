'use client';

import { unwrap } from '@rekebo/api-client';
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import { useState } from 'react';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { Problem } from '@/features/parts/common';
import { money } from '@/features/quotes/lib';
import { pickVariant } from '@/lib/format';
import { GradePair, type T } from './common';

export function ListingModeration() {
  const t = useTranslations() as unknown as T;
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [state, setState] = useState<'reported' | 'hidden'>('reported');
  const numbers = useQuery({ queryKey: ['admin', 'listings', 'numbers'], queryFn: async () => unwrap(await auth.client.GET('/v1/admin/listings/numbers')) });
  const queue = useInfiniteQuery({
    queryKey: ['admin', 'listings', state],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) => unwrap(await auth.client.GET('/v1/admin/listings', { params: { query: { state, ...(pageParam ? { before: pageParam } : {}) } } })),
    getNextPageParam: (last) => last.next_cursor ?? null,
  });
  const decide = useMutation({
    mutationFn: async (v: { id: string; decision: 'hide' | 'restore' }) =>
      unwrap(await auth.client.POST('/v1/admin/listings/{listing_id}/{decision}', { params: { path: { listing_id: v.id, decision: v.decision } } })),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['admin', 'listings'] }),
  });
  const items = queue.data?.pages.flatMap((p) => p.items) ?? [];
  const n = numbers.data;
  return (
    <section className="space-y-3">
      <h2 className="text-xl font-bold">{t('market.adminTitle')}</h2>
      {n ? <p className="text-sm">{t('market.numbers', { verified: n.verified_sales, target: n.target, published: n.published, sold: n.sold, trades: n.trade_ins_completed })}</p> : null}
      <div className="flex gap-2">
        {(['reported', 'hidden'] as const).map((s) => <Button key={s} variant={s === state ? 'primary' : 'secondary'} aria-pressed={s === state} onClick={() => setState(s)}>{t(`market.tab.${s}`)}</Button>)}
      </div>
      <Problem error={queue.error ?? decide.error} />
      {queue.isSuccess && items.length === 0 ? <p className="text-sm text-gray-600">{t('market.queueEmpty')}</p> : null}
      <ul className="space-y-3">
        {items.map((l) => (
          <li key={l.id} className="space-y-2 rounded-lg border border-gray-200 p-3">
            <p className="font-semibold">{l.title}, {money(l.price, l.currency)}</p>
            <p className="text-sm text-gray-600">{l.shop?.name}</p>
            <ul className="flex gap-2 overflow-x-auto">{l.photos.map((p) => <li key={p.id}><img src={pickVariant(p.variants, ['w480'])?.url} alt={l.title} className="size-24 rounded-lg object-cover" /></li>)}</ul>
            <GradePair listing={l} />
            {l.description ? <p className="text-sm">{l.description}</p> : null}
            {l.reports.length ? <p className="text-sm text-danger">{l.reports.map((r) => t(`market.reason.${r}`)).join(', ')}</p> : null}
            <Button onClick={() => decide.mutate({ id: l.id, decision: 'hide' })}>{t('market.hide')}</Button>
            <Button variant="secondary" onClick={() => decide.mutate({ id: l.id, decision: 'restore' })}>{t('market.restore')}</Button>
          </li>
        ))}
      </ul>
      {queue.hasNextPage ? <Button variant="secondary" onClick={() => void queue.fetchNextPage()}>{t('market.more')}</Button> : null}
    </section>
  );
}
