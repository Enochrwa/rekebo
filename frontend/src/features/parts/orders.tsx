'use client';

import { unwrap, type components } from '@rekebo/api-client';
import { useInfiniteQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { useLocale, useTranslations } from 'next-intl';
import Link from 'next/link';
import { useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { money } from '@/features/quotes/lib';
import { Problem } from './common';

type Order = components['schemas']['PartOrderOut'];
type Line = Order['lines'][number];
const when = (iso: string) => new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(iso));

export function StateTabs({ value, onChange }: { value: 'active' | 'closed'; onChange: (v: 'active' | 'closed') => void }) {
  const t = useTranslations('partOrders');
  return (
    <div className="flex gap-2" role="group">
      {(['active', 'closed'] as const).map((s) => (
        <button key={s} type="button" aria-pressed={value === s} onClick={() => onChange(s)} className={`min-h-12 rounded-full px-4 text-sm font-medium ${value === s ? 'bg-teal-600 text-white' : 'bg-gray-100 text-gray-800'}`}>{t(s)}</button>
      ))}
    </div>
  );
}

/** The asking shop: offers side by side, pick one, mark it collected. */
export function PartOrders({ businessId }: { businessId: string }) {
  const t = useTranslations('partOrders');
  const tr = useTranslations();
  const lang = useLocale() as 'en';
  const auth = useAuthManager();
  const [state, setState] = useState<'active' | 'closed'>('active');
  const list = useInfiniteQuery({
    queryKey: ['biz', businessId, 'part-orders', state, lang],
    refetchInterval: 30_000,
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) =>
      unwrap(await auth.client.GET('/v1/businesses/{business_id}/part-orders', { params: { path: { business_id: businessId }, query: { state, lang, ...(pageParam ? { cursor: pageParam } : {}) } } })),
    getNextPageParam: (last) => last.next_cursor ?? null,
  });
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  return (
    <main className="mx-auto max-w-md space-y-4 p-6 pb-16">
      <h1 className="text-2xl font-bold">{t('title')}</h1>
      <p className="text-sm text-gray-600">{t('intro')}</p>
      <Link href={`/shop/${businessId}/parts`} className="flex min-h-12 items-center justify-center rounded-lg bg-teal-600 px-4 font-semibold text-white">{t('new')}</Link>
      <StateTabs value={state} onChange={setState} />
      <Problem error={list.error} />
      {list.isSuccess && items.length === 0 ? <Alert>{t('empty')}</Alert> : null}
      <ul className="space-y-3">{items.map((o) => <OrderCard key={o.id} order={o} businessId={businessId} />)}</ul>
      {list.hasNextPage ? <Button variant="secondary" onClick={() => void list.fetchNextPage()}>{tr('requests.loadMore')}</Button> : null}
    </main>
  );
}

function OrderCard({ order, businessId }: { order: Order; businessId: string }) {
  const t = useTranslations('partOrders');
  const lang = useLocale() as 'en';
  const auth = useAuthManager();
  const qc = useQueryClient();
  const act = useMutation({
    mutationFn: async (a: { verb: 'accept'; line: string } | { verb: 'cancel' | 'collected' }) => {
      const params = { path: { business_id: businessId, order_id: order.id }, query: { lang } };
      if (a.verb === 'accept') return unwrap(await auth.client.POST('/v1/businesses/{business_id}/part-orders/{order_id}/accept', { params, body: { line_id: a.line } }));
      if (a.verb === 'cancel') return unwrap(await auth.client.POST('/v1/businesses/{business_id}/part-orders/{order_id}/cancel', { params }));
      return unwrap(await auth.client.POST('/v1/businesses/{business_id}/part-orders/{order_id}/collected', { params }));
    },
    onSettled: () => qc.invalidateQueries({ queryKey: ['biz', businessId, 'part-orders'] }),
  });
  const live = order.status === 'open' || order.status === 'reserved';
  return (
    <li className="space-y-2 rounded-lg border border-gray-200 p-3">
      <h2 className="font-semibold">{order.title}</h2>
      <p className="text-sm">{t('summary', { quantity: order.quantity, category: order.category_name })}{order.model_name ? ` · ${order.model_name}` : ''}{order.max_price ? ` · ${t('budget', { price: money(order.max_price) })}` : ''}</p>
      <p className="text-sm font-medium">{t(`status.${order.status}`)}</p>
      {order.status === 'open' ? <p className="text-sm text-gray-600">{t('closesAt', { date: when(order.expires_at) })}</p> : null}
      <ul className="space-y-2">
        {order.lines.map((l) => <Offer key={l.id} line={l} maxPrice={order.max_price ?? null} canAccept={order.status === 'open' && l.status === 'held'} busy={act.isPending} onAccept={() => act.mutate({ verb: 'accept', line: l.id })} />)}
      </ul>
      <Problem error={act.error} />
      {order.status === 'reserved' ? <Button disabled={act.isPending} onClick={() => act.mutate({ verb: 'collected' })}>{t('collected')}</Button> : null}
      {live ? <Button variant="ghost" disabled={act.isPending} onClick={() => act.mutate({ verb: 'cancel' })}>{t('cancel')}</Button> : null}
    </li>
  );
}

function Offer({ line, maxPrice, canAccept, busy, onAccept }: { line: Line; maxPrice: number | null; canAccept: boolean; busy: boolean; onAccept: () => void }) {
  const t = useTranslations('partOrders');
  const tt = useTranslations('parts');
  const tq = useTranslations('quotes');
  const s = line.supplier;
  const whatsapp = s?.whatsapp_phone ?? s?.contact_phone;
  return (
    <li className={`space-y-1 rounded-lg border p-3 text-sm ${line.status === 'chosen' ? 'border-teal-600 bg-teal-50' : 'border-gray-200'}`}>
      <div className="flex justify-between gap-2">
        <p className="font-semibold">{s?.name ?? line.listing_title}</p>
        {line.price ? <p className="shrink-0 font-semibold">{money(line.price)}</p> : line.listing_price ? <p className="shrink-0 text-gray-600">{t('listed', { price: money(line.listing_price) })}</p> : null}
      </div>
      <p>{t(`line.${line.status}`)}{line.decline_reason ? ` · ${t(`reason.${line.decline_reason}`)}` : ''}</p>
      {line.part_grade ? <p>{tq(`grades.${line.part_grade}`)} · {line.warranty_days ? tt('warranty', { days: line.warranty_days }) : tt('noWarranty')}</p> : null}
      {line.price && maxPrice && line.price > maxPrice ? <p className="text-danger">{t('overBudget')}</p> : null}
      {line.hold_until && (line.status === 'held' || line.status === 'chosen') ? <p className="text-gray-600">{t('heldUntil', { date: when(line.hold_until) })}</p> : null}
      {line.note ? <p>“{line.note}”</p> : null}
      {s?.distance_m != null ? <p className="text-gray-600">{tt('away', { km: (s.distance_m / 1000).toFixed(1) })} · {s.delivers ? tt('delivers') : tt('pickup')}</p> : null}
      {line.answer_rate ? <p className="text-gray-600">{t('answers', line.answer_rate)}</p> : null}
      <div className="flex gap-4 font-semibold">
        {s?.contact_phone ? <a className="flex min-h-12 items-center text-teal-700 underline" href={`tel:${s.contact_phone}`}>{tt('call')}</a> : null}
        {whatsapp ? <a className="flex min-h-12 items-center text-teal-700 underline" target="_blank" rel="noreferrer" href={`https://wa.me/${whatsapp.replace(/\D/g, '')}`}>WhatsApp</a> : null}
      </div>
      {canAccept ? <Button disabled={busy} onClick={onAccept}>{t('accept')}</Button> : null}
    </li>
  );
}
