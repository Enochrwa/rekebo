'use client';

import { unwrap } from '@rekebo/api-client';
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { problemRef } from '@/lib/api-errors';
import { apiLang } from '@/lib/public-client';
import { duration, money } from './lib';

export function ShopQuotes({ businessId }: { businessId: string }) {
  const tq = useTranslations('quotes');
  const auth = useAuthManager();
  const list = useInfiniteQuery({
    queryKey: ['biz', businessId, 'quotes'],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) => unwrap(await auth.client.GET('/v1/businesses/{business_id}/quotes', { params: { path: { business_id: businessId }, query: { lang: apiLang(), ...(pageParam ? { cursor: pageParam } : {}) } } })),
    getNextPageParam: (last) => last.next_cursor ?? null,
    refetchInterval: 30_000,
  });
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  return (
    <main className="space-y-4 p-6 pb-16">
      <h2 className="text-lg font-semibold">{tq('mine')}</h2>
      {list.isSuccess && items.length === 0 ? <p className="text-gray-600">{tq('empty')}</p> : null}
      <ul className="space-y-2">
        {items.map((q) => (
          <li key={q.id}>
            <Link href={`/shop/${businessId}/quotes/${q.id}`} className="block space-y-1 rounded-lg border border-gray-200 p-3">
              <span className="block font-semibold">{q.item} · {q.district_name}</span>
              <span className="block text-sm">{money(q.total_amount, q.currency)}{q.walk_in ? ` · ${tq('walkIn.title')}` : ''}</span>
              <span className={`block text-sm ${q.status === 'approved' ? 'font-semibold text-teal-800' : 'text-gray-600'}`}>{tq(`status.${q.status}`)}</span>
            </Link>
          </li>
        ))}
      </ul>
      {list.hasNextPage ? <Button variant="secondary" onClick={() => void list.fetchNextPage()}>{tq('mine')} +</Button> : null}
    </main>
  );
}

export function ShopQuoteDetail({ businessId, quoteId }: { businessId: string; quoteId: string }) {
  const tq = useTranslations('quotes');
  const tr = useTranslations();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const router = useRouter();
  const [confirming, setConfirming] = useState(false);
  const lang = apiLang();
  const key = ['biz', businessId, 'quote', quoteId];
  const quote = useQuery({
    queryKey: key,
    queryFn: async () => {
      const res = await auth.client.GET('/v1/businesses/{business_id}/quotes/{quote_id}', { params: { path: { business_id: businessId, quote_id: quoteId }, query: { lang } } });
      return { q: unwrap(res), tag: res.response.headers.get('ETag') ?? '' };
    },
  });
  const after = () => qc.invalidateQueries({ queryKey: ['biz', businessId] });
  const withdraw = useMutation({
    mutationFn: async () => unwrap(await auth.client.POST('/v1/businesses/{business_id}/quotes/{quote_id}/withdraw', { params: { path: { business_id: businessId, quote_id: quoteId }, header: { 'Idempotency-Key': crypto.randomUUID(), 'If-Match': quote.data?.tag ?? '' }, query: { lang } } })),
    onSuccess: after,
  });
  const revise = useMutation({
    mutationFn: async () => unwrap(await auth.client.POST('/v1/businesses/{business_id}/quotes/{quote_id}/revise', { params: { path: { business_id: businessId, quote_id: quoteId }, header: { 'Idempotency-Key': crypto.randomUUID() }, query: { lang } } })),
    onSuccess: (q) => router.push(`/shop/${businessId}/requests/${q.request_id}/quote`),
  });
  if (quote.isError) return <main className="p-6"><Alert kind="error">{tr('problems.quote.not_found')}</Alert></main>;
  const q = quote.data?.q;
  if (!q) return <div role="status" aria-busy="true" className="p-6 text-gray-600">…</div>;
  const d = duration(q.turnaround_hours);
  const failed = withdraw.error ?? revise.error;
  return (
    <main className="space-y-4 p-6 pb-16">
      <h2 className="text-xl font-semibold">{q.item} · {q.district_name}</h2>
      <p className="text-2xl font-bold">{money(q.total_amount, q.currency)}</p>
      <p className={`font-medium ${q.status === 'approved' ? 'text-teal-800' : ''}`}>{tq(`status.${q.status}`)}</p>
      <ul className="space-y-1 text-sm">
        {q.lines.map((l) => (
          <li key={l.id} className="flex justify-between gap-2">
            <span>{l.quantity > 1 ? `${l.quantity} × ` : ''}{l.description}{l.part_grade ? ` (${tq(`grades.${l.part_grade}`)})` : ''}</span>
            <span>{money(l.amount, q.currency)}</span>
          </li>
        ))}
      </ul>
      <p className="text-sm text-gray-600">
        {q.warranty_days === 0 ? tq('noWarranty') : `${tq('warranty')}: ${tq('warrantyDays', { days: q.warranty_days })}`} · {tq('ready')} {d.unit === 'hours' ? tq('hours', { hours: d.n }) : tq('days', { days: d.n })}
        {q.valid_until ? ` · ${tq('validUntil', { date: new Date(q.valid_until).toLocaleDateString() })}` : ''}
      </p>
      {q.note ? <p className="whitespace-pre-wrap text-sm">{q.note}</p> : null}
      <Link href={`/shop/${businessId}/requests/${q.request_id}`} className="block min-h-12 content-center underline">{tq('detail.viewRequest')}</Link>
      {q.status === 'draft' ? <Link href={`/shop/${businessId}/requests/${q.request_id}/quote`} className="flex min-h-12 items-center justify-center rounded-lg bg-teal-600 font-semibold text-white">{tq('editQuote')}</Link> : null}
      {q.status === 'sent' || q.status === 'draft' ? (
        confirming ? (
          <div className="space-y-2">
            <p>{tq('detail.withdrawConfirm')}</p>
            <Button variant="danger" loading={withdraw.isPending} onClick={() => withdraw.mutate()}>{tq('detail.withdraw')}</Button>
            <Button variant="ghost" onClick={() => setConfirming(false)}>{tr('common.cancel')}</Button>
          </div>
        ) : <Button variant="ghost" onClick={() => setConfirming(true)}>{tq('detail.withdraw')}</Button>
      ) : null}
      {['sent', 'declined', 'expired', 'not_chosen', 'withdrawn'].includes(q.status) ? <Button variant="secondary" loading={revise.isPending} onClick={() => revise.mutate()}>{tq('detail.revise')}</Button> : null}
      {failed ? <Alert kind="error">{tr(problemRef(failed).key)}</Alert> : null}
    </main>
  );
}
