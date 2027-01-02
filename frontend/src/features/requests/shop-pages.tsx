'use client';

import { unwrap } from '@rekebo/api-client';
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import Link from 'next/link';
import { useState } from 'react';
import { LoadingState } from '@/components/ui/states';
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
    <main className="rk-page">
      <h2 className="rk-section-title">{t('requests.inbox')}</h2>
      <p className="text-sm text-[var(--text-muted)]">
        {t('requests.alertsHint')} <Link href="/me/notifications" className="underline">{t('requests.alertsLink')}</Link>
      </p>
      {inbox.isSuccess ? (
        <div className="rk-panel flex items-center justify-between gap-3">
          <span>{accepting ? t('requests.accepting') : t('requests.paused')}</span>
          {canManageCatalogue(shop.data?.my_role) ? (
            <Button variant="secondary" className="!w-auto" loading={toggle.isPending} onClick={() => toggle.mutate()}>
              {accepting ? t('requests.pause') : t('requests.resume')}
            </Button>
          ) : null}
        </div>
      ) : null}
      {inbox.isError ? <Alert kind="error">{t('errors.generic')}</Alert> : null}
      {inbox.isSuccess && items.length === 0 ? <p className="text-[var(--text-muted)]">{t('requests.inboxEmpty')}</p> : null}
      <ul className="rk-tickets">
        {items.map((r) => (
          <li key={r.id}>
            <Link href={`/shop/${businessId}/requests/${r.id}`} className={`rk-card rk-card-link flex h-full flex-col gap-2 ${r.my_status === 'notified' ? 'rk-card-strong' : ''}`}>
              <span className="block text-lg font-semibold">{r.category_name} · {r.district_name}</span>
              <span className="line-clamp-2 text-sm">{r.description}</span>
              <span className="mt-auto flex flex-wrap gap-2">
                <span className="rk-pill" data-tone={!isClosed(r.request_status) && r.my_status === 'notified' ? 'ready' : 'open'}>{isClosed(r.request_status) ? t(`requests.status.${r.request_status}`) : t(`requests.shopStatus.${r.my_status}`)}</span>
                <span className="rk-pill">{t(`requests.urgencyOptions.${r.urgency}`)}</span>
                {r.photo_count ? <span className="rk-pill">{t('requests.photoCount', { count: r.photo_count })}</span> : null}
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
  if (request.isError) return <main className="rk-page"><Alert kind="error">{t('requests.notFound')}</Alert></main>;
  if (!r) return <div className="rk-page"><LoadingState label="…" /></div>;
  const failed = respond.isError ? problemRef(respond.error) : null;
  return (
    <main className="rk-page">
      <h2 className="rk-section-title">{r.category_name} · {r.district_name}</h2>
      <p className="text-sm text-[var(--text-muted)]">
        {t(`requests.urgencyOptions.${r.urgency}`)}
        {r.fault_code ? ` · ${t(`requests.faults.${r.fault_code}`)}` : ''}
        {r.distance_m != null ? ` · ${t('requests.distance', { km: km(r.distance_m) })}` : ''}
      </p>
      <p className="rk-panel whitespace-pre-wrap text-lg">{r.description}</p>
      <Photos photos={r.photos} />
      {r.my_status === 'declined' ? null : <MessageCustomer businessId={businessId} requestId={requestId} />}
      {isClosed(r.request_status) ? <Alert>{t(`requests.status.${r.request_status}`)}</Alert> : (
        <>
          <Link href={`/shop/${businessId}/requests/${requestId}/quote`} className="rk-btn rk-btn-primary">{t('quotes.sendQuote')}</Link>
          <p className="font-medium">{t(`requests.shopStatus.${r.my_status}`)}</p>
          {r.customer_phone ? (
            <div className="rk-card rk-card-strong space-y-1">
              <p className="text-sm">{t('requests.customerPhone')}</p>
              <p className="text-2xl font-bold tabular-nums">{r.customer_phone}</p>
              <div className="flex gap-4 font-semibold">
                <a href={`tel:${r.customer_phone}`} className="min-h-12 content-center underline">{t('requests.call')}</a>
                <a href={waLink(r.customer_phone)} rel="noopener" className="min-h-12 content-center underline">{t('requests.whatsapp')}</a>
              </div>
            </div>
          ) : <p className="text-sm text-[var(--text-muted)]">{t('requests.phoneHidden')}</p>}
          {r.my_status !== 'interested' ? <Button loading={respond.isPending} onClick={() => respond.mutate('interested')}>{t('requests.interested')}</Button> : null}
          {r.my_status !== 'declined' ? (
            <div className="space-y-2">
              <label className="block space-y-1 text-sm">
                {t('requests.declineReason')}
                <select className="rk-input" value={reason} onChange={(e) => setReason(e.target.value as Reason | '')}>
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
