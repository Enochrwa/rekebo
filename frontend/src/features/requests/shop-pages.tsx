'use client';

import { unwrap } from '@rekebo/api-client';
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import Link from 'next/link';
import { useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { canManageCatalogue, useShop } from '@/features/dashboard/shop-shell';
import { MessageCustomer } from '@/features/conversations/message-customer';
import { problemRef } from '@/lib/api-errors';
import { apiLang } from '@/lib/public-client';
import { isClosed, km, Photos, waLink } from './request-view';

const REASONS = ['busy', 'no_parts', 'not_my_service', 'too_far', 'other'] as const;
type Reason = (typeof REASONS)[number];

export function ShopInbox({ businessId }: { businessId: string }) {
  const t = useTranslations();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const shop = useShop(businessId);
  const inbox = useInfiniteQuery({
    queryKey: ['biz', businessId, 'requests'],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) =>
      unwrap(
        await auth.client.GET('/v1/businesses/{business_id}/requests', {
          params: { path: { business_id: businessId }, query: { lang: apiLang(), ...(pageParam ? { cursor: pageParam } : {}) } },
        }),
      ),
    getNextPageParam: (last) => last.next_cursor ?? null,
    refetchInterval: 30_000,
  });
  const accepting = inbox.data?.pages[0]?.accepting ?? true;
  const toggle = useMutation({
    mutationFn: async () =>
      unwrap(await auth.client.PUT('/v1/businesses/{business_id}/request-settings', { params: { path: { business_id: businessId } }, body: { accepting: !accepting } })),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['biz', businessId, 'requests'] }),
  });
  const items = inbox.data?.pages.flatMap((p) => p.items) ?? [];
  return (
    <main className="space-y-4 p-6 pb-16">
      <h2 className="text-lg font-semibold">{t('requests.inbox')}</h2>
      <p className="text-sm text-gray-600">
        {t('requests.alertsHint')} <Link href="/me/notifications" className="underline">{t('requests.alertsLink')}</Link>
      </p>
      {inbox.isSuccess ? (
        <div className="flex items-center justify-between gap-3 rounded-lg bg-gray-50 p-3">
          <span>{accepting ? t('requests.accepting') : t('requests.paused')}</span>
          {canManageCatalogue(shop.data?.my_role) ? (
            <Button variant="secondary" className="!w-auto" loading={toggle.isPending} onClick={() => toggle.mutate()}>
              {accepting ? t('requests.pause') : t('requests.resume')}
            </Button>
          ) : null}
        </div>
      ) : null}
      {inbox.isError ? <Alert kind="error">{t('errors.generic')}</Alert> : null}
      {inbox.isSuccess && items.length === 0 ? <p className="text-gray-600">{t('requests.inboxEmpty')}</p> : null}
      <ul className="space-y-2">
        {items.map((r) => (
          <li key={r.id}>
            <Link href={`/shop/${businessId}/requests/${r.id}`} className={`block space-y-1 rounded-lg border p-3 ${r.my_status === 'notified' ? 'border-teal-600 bg-teal-50' : 'border-gray-200'}`}>
              <span className="block font-semibold">{r.category_name} · {r.district_name}</span>
              <span className="block truncate text-sm">{r.description}</span>
              <span className="block text-sm text-gray-600">
                {t(`requests.urgencyOptions.${r.urgency}`)} · {isClosed(r.request_status) ? t(`requests.status.${r.request_status}`) : t(`requests.shopStatus.${r.my_status}`)}
                {r.photo_count ? ` · ${t('requests.photoCount', { count: r.photo_count })}` : ''}
              </span>
            </Link>
          </li>
        ))}
      </ul>
      {inbox.hasNextPage ? <Button variant="secondary" onClick={() => void inbox.fetchNextPage()}>{t('requests.loadMore')}</Button> : null}
    </main>
  );
}

export function ShopRequest({ businessId, requestId }: { businessId: string; requestId: string }) {
  const t = useTranslations();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [reason, setReason] = useState<Reason | ''>('');
  const key = ['biz', businessId, 'request', requestId];
  const params = { path: { business_id: businessId, request_id: requestId }, query: { lang: apiLang() } };
  const request = useQuery({
    queryKey: key,
    queryFn: async () => unwrap(await auth.client.GET('/v1/businesses/{business_id}/requests/{request_id}', { params })),
    retry: false,
  });
  const respond = useMutation({
    mutationFn: async (action: 'interested' | 'declined') =>
      unwrap(
        await auth.client.POST('/v1/businesses/{business_id}/requests/{request_id}/respond', {
          params,
          body: { action, reason: action === 'declined' && reason ? reason : null },
        }),
      ),
    onSuccess: async (data) => {
      qc.setQueryData(key, data);
      await qc.invalidateQueries({ queryKey: ['biz', businessId, 'requests'] });
    },
  });
  const r = request.data;
  if (request.isError) return <main className="p-6"><Alert kind="error">{t('requests.notFound')}</Alert></main>;
  if (!r) return <div role="status" aria-busy="true" className="p-6 text-gray-600">…</div>;
  const failed = respond.isError ? problemRef(respond.error) : null;
  return (
    <main className="space-y-4 p-6 pb-16">
      <h2 className="text-xl font-semibold">{r.category_name} · {r.district_name}</h2>
      <p className="text-sm text-gray-600">
        {t(`requests.urgencyOptions.${r.urgency}`)}
        {r.fault_code ? ` · ${t(`requests.faults.${r.fault_code}`)}` : ''}
        {r.distance_m != null ? ` · ${t('requests.distance', { km: km(r.distance_m) })}` : ''}
      </p>
      <p className="whitespace-pre-wrap">{r.description}</p>
      <Photos photos={r.photos} />
      {r.my_status === 'declined' ? null : <MessageCustomer businessId={businessId} requestId={requestId} />}
      {isClosed(r.request_status) ? <Alert>{t(`requests.status.${r.request_status}`)}</Alert> : (
        <>
          <Link href={`/shop/${businessId}/requests/${requestId}/quote`} className="flex min-h-12 items-center justify-center rounded-lg bg-teal-600 font-semibold text-white">{t('quotes.sendQuote')}</Link>
          <p className="font-medium">{t(`requests.shopStatus.${r.my_status}`)}</p>
          {r.customer_phone ? (
            <div className="space-y-1 rounded-lg border border-teal-600 bg-teal-50 p-3">
              <p className="text-sm">{t('requests.customerPhone')}</p>
              <p className="font-mono text-lg">{r.customer_phone}</p>
              <div className="flex gap-4 font-semibold">
                <a href={`tel:${r.customer_phone}`} className="min-h-12 content-center underline">{t('requests.call')}</a>
                <a href={waLink(r.customer_phone)} rel="noopener" className="min-h-12 content-center underline">{t('requests.whatsapp')}</a>
              </div>
            </div>
          ) : <p className="text-sm text-gray-600">{t('requests.phoneHidden')}</p>}
          {r.my_status !== 'interested' ? <Button loading={respond.isPending} onClick={() => respond.mutate('interested')}>{t('requests.interested')}</Button> : null}
          {r.my_status !== 'declined' ? (
            <div className="space-y-2">
              <label className="block space-y-1 text-sm">
                {t('requests.declineReason')}
                <select className="min-h-12 w-full rounded-lg border border-gray-300 bg-white px-3" value={reason} onChange={(e) => setReason(e.target.value as Reason | '')}>
                  <option value="">{t('requests.choose')}</option>
                  {REASONS.map((x) => <option key={x} value={x}>{t(`requests.reasons.${x}`)}</option>)}
                </select>
              </label>
              <Button variant="secondary" disabled={respond.isPending} onClick={() => respond.mutate('declined')}>{t('requests.decline')}</Button>
            </div>
          ) : null}
        </>
      )}
      {failed ? <Alert kind="error">{t(failed.key, failed.values)}</Alert> : null}
    </main>
  );
}
