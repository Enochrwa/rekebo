'use client';

import { unwrap } from '@rekebo/api-client';
import { useInfiniteQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import Link from 'next/link';
import { useState } from 'react';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { apiLang } from '@/lib/public-client';
import { CaseView, unwrapDispute } from './case-view';
import { dayLabel, loose, type CaseApi, type DisputeSummary } from './lib';
import { OpenForm } from './open-form';

export function useShopCaseApi(businessId: string, id: string): CaseApi {
  const auth = useAuthManager();
  const base = '/v1/businesses/{business_id}/disputes/{dispute_id}';
  const params = { path: { business_id: businessId, dispute_id: id } };
  return {
    load: async () => unwrapDispute(await loose(auth.client).GET(base, { params }) as never),
    act: async (action, body) => unwrapDispute(await loose(auth.client).POST(`${base}/${action}`, { params, ...(body ? { body } : {}) }) as never),
  };
}

/** The shop's cases, newest first. A dot marks the ones waiting for the shop. */
export function ShopDisputes({ businessId }: { businessId: string }) {
  const tt = useTranslations('disputes');
  const auth = useAuthManager();
  const q = useInfiniteQuery({
    queryKey: ['biz', businessId, 'disputes'],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) => unwrap(await loose(auth.client).GET('/v1/businesses/{business_id}/disputes', { params: { path: { business_id: businessId }, query: pageParam ? { cursor: pageParam } : {} } })) as { items: DisputeSummary[]; next_cursor: string | null },
    getNextPageParam: (l) => l.next_cursor ?? null,
  });
  const items = q.data?.pages.flatMap((p) => p.items) ?? [];
  return (
    <main className="mx-auto max-w-md space-y-4 p-6 pb-16">
      <h1 className="text-2xl font-bold">{tt('shop.title')}</h1>
      <p className="text-sm text-gray-600">{tt('shop.hint')}</p>
      {q.isSuccess && items.length === 0 ? <p>{tt('none')}</p> : null}
      <ul className="space-y-2">
        {items.map((d) => (
          <li key={d.id}>
            <Link href={`/shop/${businessId}/disputes/${d.id}`} className="block space-y-1 rounded-lg border border-gray-200 p-3">
              <span className="flex justify-between font-semibold"><span>#{d.public_code} · {d.item}</span>{d.needs_my_answer ? <span aria-label={tt('needsAnswer')}>●</span> : null}</span>
              <span className="block text-sm text-gray-600">{tt(`reasons.${d.reason}`)} · {tt(`status.${d.status}`)} · {dayLabel(d.created_at)}</span>
            </Link>
          </li>
        ))}
      </ul>
      {q.hasNextPage ? <Button variant="secondary" onClick={() => void q.fetchNextPage()}>{tt('more')}</Button> : null}
    </main>
  );
}

export function ShopDisputeDetail({ businessId, disputeId }: { businessId: string; disputeId: string }) {
  const tt = useTranslations('disputes');
  const api = useShopCaseApi(businessId, disputeId);
  return (
    <main className="mx-auto max-w-md space-y-4 p-6 pb-16">
      <Link href={`/shop/${businessId}/disputes`} className="inline-flex min-h-12 items-center text-teal-700">← {tt('back')}</Link>
      <CaseView queryKey={['biz', businessId, 'dispute', disputeId]} api={api} />
    </main>
  );
}

/** On one repair in the shop's list: "Open a case" when the customer has not come to collect it. */
export function ShopOpenDispute({ businessId, ticketId }: { businessId: string; ticketId: string }) {
  const tt = useTranslations('disputes');
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [show, setShow] = useState(false);
  const [openedId, setOpenedId] = useState<string | null>(null);
  if (openedId) return <Link className="inline-flex min-h-12 items-center text-teal-700" href={`/shop/${businessId}/disputes/${openedId}`}>{tt('openCase')}</Link>;
  if (!show) return <Button variant="ghost" onClick={() => setShow(true)}>{tt('shop.open')}</Button>;
  return (
    <OpenForm
      side="shop"
      open={async (body) => unwrapDispute(await loose(auth.client).POST('/v1/businesses/{business_id}/tickets/{ticket_id}/dispute', { params: { path: { business_id: businessId, ticket_id: ticketId }, query: { lang: apiLang() } }, body }) as never)}
      onOpened={(d) => { setOpenedId(d.id); void qc.invalidateQueries({ queryKey: ['biz', businessId, 'disputes'] }); }}
    />
  );
}
