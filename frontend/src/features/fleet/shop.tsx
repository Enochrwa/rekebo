'use client';

import { unwrap, type components } from '@rekebo/api-client';
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import Link from 'next/link';
import { useLocale, useTranslations } from 'next-intl';
import { useState, type FormEvent } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { useShop } from '@/features/dashboard/shop-shell';
import { field, fieldLabel, type T } from '@/features/market/common';
import { Problem } from '@/features/parts/common';
import { money } from '@/features/quotes/lib';
import { card, chip, day, deviceName } from './common';

export type ShopRequest = components['schemas']['ShopFleetRequestOut'];
const VIEWS = ['open', 'answered', 'won'] as const;
const digits = (v: string) => v.replace(/\D/g, '');
const main = 'mx-auto max-w-md space-y-4 p-6 pb-16';

export function ShopFleetList({ businessId }: { businessId: string }) {
  const t = useTranslations() as unknown as T;
  const lang = useLocale() as 'en';
  const auth = useAuthManager();
  const [view, setView] = useState<(typeof VIEWS)[number]>('open');
  const list = useInfiniteQuery({
    queryKey: ['biz', businessId, 'fleet', view, lang],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) => unwrap(await auth.client.GET('/v1/businesses/{business_id}/fleet-requests', { params: { path: { business_id: businessId }, query: { view, lang, ...(pageParam ? { before: pageParam } : {}) } } })),
    getNextPageParam: (last) => last.next_cursor ?? null,
  });
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  return (
    <main className={main}>
      <h1 className="text-2xl font-bold">{t('fleet.shop.title')}</h1>
      <div className="flex gap-2">
        {VIEWS.map((v) => <button key={v} type="button" aria-pressed={view === v} onClick={() => setView(v)} className={`${chip} flex-1 ${view === v ? 'bg-teal-600 text-white' : 'bg-gray-100'}`}>{t(`fleet.shop.${v}`)}</button>)}
      </div>
      {list.data?.pages[0]?.can_quote === false ? <Alert kind="info">{t('fleet.shop.verify')}</Alert> : null}
      <Problem error={list.error} />
      {list.isSuccess && items.length === 0 ? <p className="text-sm text-gray-600">{t('fleet.shop.empty')}</p> : null}
      <ul className="space-y-2">
        {items.map((r) => (
          <li key={r.id}>
            <Link href={`/shop/${businessId}/fleet/${r.id}`} className="block rounded-lg border border-gray-200 p-3">
              <span className="font-semibold">{r.title}</span>
              <span className="block text-sm text-gray-600">{t('fleet.shop.from', { kind: t(`fleet.kinds.${r.organisation_kind}`), district: r.district_name ?? '' })} · {t('fleet.requests.devices', { count: r.lines.length })}</span>
              {r.my_quote ? <span className="block text-sm">{t('fleet.shop.yours', { amount: money(r.my_quote.total, r.my_quote.currency) })}</span> : null}
            </Link>
          </li>
        ))}
      </ul>
      {list.hasNextPage ? <Button variant="secondary" onClick={() => void list.fetchNextPage()}>{t('fleet.devices.more')}</Button> : null}
    </main>
  );
}

export function ShopFleetDetail({ businessId, requestId }: { businessId: string; requestId: string }) {
  const t = useTranslations() as unknown as T;
  const lang = useLocale() as 'en';
  const auth = useAuthManager();
  const role = useShop(businessId).data?.my_role;
  const q = useQuery({ queryKey: ['biz', businessId, 'fleet', 'one', requestId, lang], queryFn: async () => unwrap(await auth.client.GET('/v1/businesses/{business_id}/fleet-requests/{request_id}', { params: { path: { business_id: businessId, request_id: requestId }, query: { lang } } })) });
  return (
    <main className={main}>
      <Link href={`/shop/${businessId}/fleet`} className="text-sm text-teal-700 underline">{t('fleet.shop.title')}</Link>
      <Problem error={q.error} />
      {q.data ? <ShopRequestBody key={q.data.my_quote?.id ?? 'new'} businessId={businessId} request={q.data} manage={role === 'owner' || role === 'manager'} /> : null}
    </main>
  );
}

export function ShopRequestBody({ businessId, request: r, manage }: { businessId: string; request: ShopRequest; manage: boolean }) {
  const t = useTranslations() as unknown as T;
  const lang = useLocale() as 'en';
  const auth = useAuthManager();
  const qc = useQueryClient();
  const mine = r.my_quote;
  const [amounts, setAmounts] = useState<Record<string, string>>(() => Object.fromEntries((mine?.lines ?? []).map((l) => [l.line_id, l.amount ? String(l.amount) : ''])));
  const [days, setDays] = useState(String(mine?.days ?? 7));
  const [warranty, setWarranty] = useState(String(mine?.warranty_days ?? 30));
  const [note, setNote] = useState(mine?.note ?? '');
  const [notes, setNotes] = useState<Record<string, string>>({});
  const path = { business_id: businessId, request_id: r.id };
  const act = useMutation({ mutationFn: async (run: () => Promise<unknown>) => run(), onSuccess: () => void qc.invalidateQueries({ queryKey: ['biz', businessId, 'fleet'] }) });
  const quoting = manage && r.status === 'open';
  const won = r.status === 'awarded' && mine?.status === 'accepted';
  const total = r.lines.reduce((sum, l) => sum + Number(amounts[l.id] ?? 0), 0);
  const send = (e: FormEvent) => {
    e.preventDefault();
    const lines = r.lines.map((l) => ({ line_id: l.id, amount: Number(amounts[l.id] ?? 0) || null }));
    act.mutate(async () => unwrap(await auth.client.PUT('/v1/businesses/{business_id}/fleet-requests/{request_id}/quote', { params: { path, query: { lang } }, body: { lines, days: Number(days), warranty_days: Number(warranty), note } })));
  };
  return (
    <>
      <h1 className="text-2xl font-bold">{r.title}</h1>
      <p className="text-sm text-gray-600">{t('fleet.shop.from', { kind: t(`fleet.kinds.${r.organisation_kind}`), district: r.district_name ?? '' })} · {t(`fleet.requests.status.${r.status}`)}{r.status === 'open' ? ` · ${t('fleet.requests.until', { date: day(r.expires_at) })}` : ''}</p>
      {r.note ? <p className="text-sm">{r.note}</p> : null}
      {r.organisation_name && r.organisation_phone ? <Alert kind="success">{t('fleet.requests.contact', { name: r.organisation_name, phone: r.organisation_phone })}</Alert> : null}
      {mine ? <p className="text-sm font-medium">{t('fleet.shop.yours', { amount: money(mine.total, mine.currency) })}</p> : null}
      {quoting ? <p className="text-sm text-gray-600">{t('fleet.shop.leaveEmpty')}</p> : null}
      <Problem error={act.error} />
      <form className="space-y-3" onSubmit={send}>
        <ul className="space-y-2">
          {r.lines.map((l) => (
            <li key={l.id} className={card}>
              <p className="font-medium">{deviceName(l)}</p>
              <p className="text-sm">{l.problem}</p>
              {mine?.status !== 'accepted' ? null : <p className="text-sm text-gray-600">{t(`fleet.requests.lineStatus.${l.status}`)}</p>}
              {quoting ? <label className={fieldLabel}>{t('fleet.shop.amount')}<input className={field} inputMode="numeric" maxLength={9} value={amounts[l.id] ?? ''} onChange={(e) => setAmounts({ ...amounts, [l.id]: digits(e.target.value) })} /></label> : null}
              {won && l.status === 'pending' ? (
                <>
                  <label className={fieldLabel}>{t('fleet.shop.workNote')}<input className={field} maxLength={300} value={notes[l.id] ?? ''} onChange={(e) => setNotes({ ...notes, [l.id]: e.target.value })} /></label>
                  {(['done', 'unrepairable'] as const).map((outcome) => (
                    <Button key={outcome} variant={outcome === 'done' ? 'primary' : 'ghost'} onClick={() => act.mutate(async () => unwrap(await auth.client.POST('/v1/businesses/{business_id}/fleet-requests/{request_id}/lines/{line_id}', { params: { path: { ...path, line_id: l.id }, query: { lang } }, body: { outcome, note: notes[l.id] ?? '' } })))}>{t(`fleet.shop.${outcome}`)}</Button>
                  ))}
                </>
              ) : null}
            </li>
          ))}
        </ul>
        {quoting ? (
          <>
            <label className={fieldLabel}>{t('fleet.shop.days')}<input className={field} required inputMode="numeric" value={days} onChange={(e) => setDays(digits(e.target.value))} /></label>
            <label className={fieldLabel}>{t('fleet.shop.warranty')}<input className={field} required inputMode="numeric" value={warranty} onChange={(e) => setWarranty(digits(e.target.value))} /></label>
            <label className={fieldLabel}>{t('fleet.shop.note')}<textarea className={`${field} py-2`} rows={2} maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} /></label>
            <p className="font-semibold">{t('fleet.shop.total', { amount: money(total, 'RWF') })}</p>
            <Button type="submit" loading={act.isPending} disabled={!total || !Number(days)}>{t(mine ? 'fleet.shop.change' : 'fleet.shop.send')}</Button>
          </>
        ) : null}
      </form>
      {quoting && mine ? <Button variant="ghost" onClick={() => act.mutate(async () => unwrap(await auth.client.DELETE('/v1/businesses/{business_id}/fleet-requests/{request_id}/quote', { params: { path } })))}>{t('fleet.shop.withdraw')}</Button> : null}
    </>
  );
}
