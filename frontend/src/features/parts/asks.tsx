'use client';

import { unwrap, type components } from '@rekebo/api-client';
import type { PartGradeCode } from '@rekebo/validators';
import { useInfiniteQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { useLocale, useTranslations } from 'next-intl';
import { useState, type FormEvent } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { money } from '@/features/quotes/lib';
import { GradeSelect, input, label, Problem } from './common';
import { StateTabs } from './orders';

type Ask = components['schemas']['PartAskOut'];
const HOURS = [2, 6, 24, 48, 72] as const;
const REASONS = ['out_of_stock', 'wrong_model', 'cannot_supply', 'other'] as const;
const whole = (v: string) => Number(v.replace(/\D/g, ''));
const when = (iso: string) => new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(iso));

/** The supplier: answer each request by setting the part aside or saying no. */
export function PartAsks({ businessId }: { businessId: string }) {
  const t = useTranslations('partOrders');
  const tr = useTranslations();
  const lang = useLocale() as 'en';
  const auth = useAuthManager();
  const [state, setState] = useState<'active' | 'closed'>('active');
  const list = useInfiniteQuery({
    queryKey: ['biz', businessId, 'part-asks', state, lang],
    refetchInterval: 30_000,
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) =>
      unwrap(await auth.client.GET('/v1/businesses/{business_id}/part-asks', { params: { path: { business_id: businessId }, query: { state, lang, ...(pageParam ? { cursor: pageParam } : {}) } } })),
    getNextPageParam: (last) => last.next_cursor ?? null,
  });
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  return (
    <main className="mx-auto max-w-md space-y-4 p-6 pb-16">
      <h1 className="text-2xl font-bold">{t('asksTitle')}</h1>
      <p className="text-sm text-gray-600">{t('asksIntro')}</p>
      <StateTabs value={state} onChange={setState} />
      <Problem error={list.error} />
      {list.isSuccess && items.length === 0 ? <Alert>{t('empty')}</Alert> : null}
      <ul className="space-y-3">{items.map((a) => <AskCard key={a.id} ask={a} businessId={businessId} />)}</ul>
      {list.hasNextPage ? <Button variant="secondary" onClick={() => void list.fetchNextPage()}>{tr('requests.loadMore')}</Button> : null}
    </main>
  );
}

function AskCard({ ask, businessId }: { ask: Ask; businessId: string }) {
  const t = useTranslations('partOrders');
  const tt = useTranslations('parts');
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [price, setPrice] = useState(ask.listing_price ? String(ask.listing_price) : '');
  const [grade, setGrade] = useState<PartGradeCode | ''>(ask.listing_grade ?? 'oem');
  const [warranty, setWarranty] = useState(String(ask.listing_warranty_days ?? 0));
  const [hours, setHours] = useState<number>(24);
  const [note, setNote] = useState('');
  const act = useMutation({
    mutationFn: async (a: { verb: 'hold' | 'collected' } | { verb: 'decline'; reason: (typeof REASONS)[number] }) => {
      const params = { path: { business_id: businessId, line_id: ask.id } };
      const res =
        a.verb === 'hold'
          ? await auth.client.POST('/v1/businesses/{business_id}/part-asks/{line_id}/hold', { params, body: { price: whole(price), part_grade: grade as PartGradeCode, warranty_days: whole(warranty), hold_hours: hours, note: note.trim() } })
          : a.verb === 'decline'
            ? await auth.client.POST('/v1/businesses/{business_id}/part-asks/{line_id}/decline', { params, body: { reason: a.reason } })
            : await auth.client.POST('/v1/businesses/{business_id}/part-asks/{line_id}/collected', { params });
      if (!res.response.ok) unwrap(res);
    },
    onSettled: () => qc.invalidateQueries({ queryKey: ['biz', businessId, 'part-asks'] }),
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (whole(price) > 0 && grade) act.mutate({ verb: 'hold' });
  };
  const s = ask.shop;
  return (
    <li className="space-y-2 rounded-lg border border-gray-200 p-3 text-sm">
      <h2 className="text-base font-semibold">{ask.title}</h2>
      <p>{t('summary', { quantity: ask.quantity, category: ask.category_name })}{ask.model_name ? ` · ${ask.model_name}` : ''}{ask.max_price ? ` · ${t('budget', { price: money(ask.max_price) })}` : ''}</p>
      <p className="font-medium">{t(`askStatus.${ask.status}`)}</p>
      {ask.note ? <p>“{ask.note}”</p> : null}
      {ask.listing_title ? <p className="text-gray-600">{t('yourListing', { title: ask.listing_title, stock: ask.listing_stock ?? 0 })}</p> : null}
      {s ? (
        <p>
          <a className="font-medium text-teal-700 underline" href={`/${s.slug}`}>{s.name}</a>
          {s.area_name ? ` · ${s.area_name}` : ''}{s.distance_m != null ? ` · ${tt('away', { km: (s.distance_m / 1000).toFixed(1) })}` : ''}
          {s.contact_phone ? <> · <a className="text-teal-700 underline" href={`tel:${s.contact_phone}`}>{tt('call')}</a></> : null}
        </p>
      ) : null}
      {ask.hold_until && (ask.status === 'held' || ask.status === 'chosen') ? <p className="text-gray-600">{t('heldUntil', { date: when(ask.hold_until) })}</p> : null}
      {ask.status === 'asked' && ask.order_status === 'open' ? (
        <form onSubmit={submit} className="space-y-2">
          <label className={label}>{t('price')}<input className={input} inputMode="numeric" value={price} maxLength={11} onChange={(e) => setPrice(e.target.value)} /></label>
          <GradeSelect value={grade} onChange={setGrade} />
          <label className={label}>{t('warranty')}<input className={input} inputMode="numeric" value={warranty} maxLength={3} onChange={(e) => setWarranty(e.target.value)} /></label>
          <label className={label}>{t('holdFor')}
            <select className={input} value={hours} onChange={(e) => setHours(Number(e.target.value))}>{HOURS.map((h) => <option key={h} value={h}>{t('hours', { count: h })}</option>)}</select>
          </label>
          <label className={label}>{t('message')}<input className={input} value={note} maxLength={160} onChange={(e) => setNote(e.target.value)} /></label>
          <Button type="submit" disabled={!(whole(price) > 0)} loading={act.isPending}>{t('hold')}</Button>
        </form>
      ) : null}
      {ask.status === 'chosen' ? <Button disabled={act.isPending} onClick={() => act.mutate({ verb: 'collected' })}>{t('markCollected')}</Button> : null}
      {['asked', 'held', 'chosen'].includes(ask.status) ? (
        <details>
          <summary className="min-h-12 cursor-pointer content-center">{t('decline')}</summary>
          <div className="flex flex-wrap gap-2">
            {REASONS.map((r) => <Button key={r} variant="ghost" className="w-auto" disabled={act.isPending} onClick={() => act.mutate({ verb: 'decline', reason: r })}>{t(`reason.${r}`)}</Button>)}
          </div>
        </details>
      ) : null}
      <Problem error={act.error} />
    </li>
  );
}
