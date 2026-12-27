'use client';

import { unwrap, type components } from '@rekebo/api-client';
import type { DeviceChecks } from '@rekebo/validators';
import { useInfiniteQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import Link from 'next/link';
import { useLocale, useTranslations } from 'next-intl';
import { useState, type FormEvent } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { useShop } from '@/features/dashboard/shop-shell';
import { CHECK_NAMES, checkText, field, fieldLabel, type T } from '@/features/market/common';
import { Problem } from '@/features/parts/common';
import { money } from '@/features/quotes/lib';
import { ValueSummary, type DeviceValue } from './value';

export type ShopTradeIn = components['schemas']['ShopTradeInOut'];
const digits = (v: string) => v.replace(/\D/g, '');

export function ShopTradeIns({ businessId }: { businessId: string }) {
  const t = useTranslations() as unknown as T;
  const lang = useLocale() as 'en';
  const auth = useAuthManager();
  const qc = useQueryClient();
  const role = useShop(businessId).data?.my_role;
  const [view, setView] = useState<'open' | 'answered'>('open');
  const key = ['biz', businessId, 'trade-ins'];
  const list = useInfiniteQuery({
    queryKey: [...key, view, lang],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) => unwrap(await auth.client.GET('/v1/businesses/{business_id}/trade-ins', { params: { path: { business_id: businessId }, query: { view, lang, ...(pageParam ? { before: pageParam } : {}) } } })),
    getNextPageParam: (last) => last.next_cursor ?? null,
  });
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  const changed = () => void qc.invalidateQueries({ queryKey: key });
  return (
    <main className="mx-auto max-w-md space-y-4 p-6 pb-16">
      <h1 className="text-2xl font-bold">{t('tradeIn.shop.title')}</h1>
      <div className="flex gap-2">
        {(['open', 'answered'] as const).map((v) => (
          <button key={v} type="button" aria-pressed={view === v} onClick={() => setView(v)} className={`min-h-12 flex-1 rounded-lg px-3 text-sm font-medium ${view === v ? 'bg-teal-600 text-white' : 'bg-gray-100'}`}>{t(v === 'open' ? 'tradeIn.shop.toAnswer' : 'tradeIn.shop.answered')}</button>
        ))}
      </div>
      {list.data?.pages[0]?.can_offer === false ? <Alert kind="info">{t('tradeIn.shop.verify')}</Alert> : null}
      <Problem error={list.error} />
      {list.isSuccess && items.length === 0 ? <p className="text-sm text-gray-600">{t('tradeIn.shop.empty')}</p> : null}
      <ul className="space-y-3">
        {items.map((x) => <ShopCard key={x.id} businessId={businessId} trade={x} manage={role === 'owner' || role === 'manager'} onChanged={changed} />)}
      </ul>
      {list.hasNextPage ? <Button variant="secondary" onClick={() => void list.fetchNextPage()}>{t('tradeIn.more')}</Button> : null}
    </main>
  );
}

export function ShopCard({ businessId, trade: x, manage, onChanged }: { businessId: string; trade: ShopTradeIn; manage: boolean; onChanged: () => void }) {
  const t = useTranslations() as unknown as T;
  const auth = useAuthManager();
  const [amount, setAmount] = useState(x.my_offer ? String(x.my_offer.amount) : '');
  const [note, setNote] = useState(x.my_offer?.note ?? '');
  const [code, setCode] = useState('');
  const [guide, setGuide] = useState<DeviceValue | null>(null);
  const path = { business_id: businessId, trade_in_id: x.id };
  const act = useMutation({ mutationFn: async (run: () => Promise<unknown>) => run(), onSuccess: onChanged });
  const mine = x.my_offer;
  const won = x.status === 'accepted' && mine?.status === 'accepted';
  const offering = manage && x.status === 'open';
  const body = { amount: Number(amount), note };
  const amountFields = (
    <>
      <label className={fieldLabel}>{t('tradeIn.shop.amount')}<input className={field} required inputMode="numeric" value={amount} onChange={(e) => setAmount(digits(e.target.value))} /></label>
      <label className={fieldLabel}>{t('tradeIn.shop.note')}<input className={field} maxLength={300} value={note} onChange={(e) => setNote(e.target.value)} /></label>
    </>
  );
  return (
    <li className="space-y-2 rounded-lg border border-gray-200 p-3">
      <p className="font-semibold">{x.device.model_name ?? x.device.category_name}</p>
      <p className="text-sm">{t('market.gradeN', { grade: x.device.grade.toUpperCase() })}{x.district_name ? `, ${x.district_name}` : ''} · {t(`tradeIn.status.${x.status}`)}</p>
      <details>
        <summary className="min-h-12 py-3 text-sm underline">{t('tradeIn.shop.sellerSays')}</summary>
        <dl className="text-sm">
          {(['powers_on', ...CHECK_NAMES] as const).map((name) => (
            <div key={name} className="flex justify-between gap-2"><dt className="text-gray-600">{t(`market.checks.${name}`)}</dt><dd>{checkText(t, name, x.device.checks as DeviceChecks)}</dd></div>
          ))}
        </dl>
      </details>
      {x.note ? <p className="text-sm">{x.note}</p> : null}
      {x.target ? <Alert kind="info">{t('tradeIn.upgradeFor', { title: x.target.title })} ({money(x.target.price, x.target.currency)})</Alert> : null}
      {mine ? <p className="text-sm font-medium">{t('tradeIn.shop.yours', { amount: money(mine.amount, mine.currency) })}{mine.status === 'offered' ? '' : ` (${t(`tradeIn.${mine.status}`)})`}</p> : null}
      {mine?.revised_amount ? <Alert kind="info">{t('tradeIn.shop.waiting', { amount: money(mine.revised_amount, mine.currency) })}</Alert> : null}
      {x.device.device_model_id && (offering || won) ? (
        <>
          <Button variant="ghost" onClick={() => act.mutate(async () => { setGuide(unwrap(await auth.client.GET('/v1/businesses/{business_id}/price-guide', { params: { path: { business_id: businessId }, query: { device_model_id: x.device.device_model_id!, grade: x.device.grade } } }))); })}>{t('tradeIn.shop.guide')}</Button>
          {guide ? <ValueSummary value={guide} t={t} /> : null}
        </>
      ) : null}
      <Problem error={act.error} />
      {offering ? (
        <form className="space-y-2" onSubmit={(e: FormEvent) => { e.preventDefault(); act.mutate(async () => unwrap(await auth.client.PUT('/v1/businesses/{business_id}/trade-ins/{trade_in_id}/offer', { params: { path }, body }))); }}>
          {amountFields}
          <Button type="submit" loading={act.isPending} disabled={!Number(amount)}>{t(mine ? 'tradeIn.shop.change' : 'tradeIn.shop.send')}</Button>
          {mine ? <Button variant="ghost" onClick={() => act.mutate(async () => unwrap(await auth.client.DELETE('/v1/businesses/{business_id}/trade-ins/{trade_in_id}/offer', { params: { path } })))}>{t('tradeIn.shop.withdraw')}</Button> : null}
        </form>
      ) : null}
      {manage && won && !mine.revised_amount ? (
        <>
          <form className="space-y-2" onSubmit={(e: FormEvent) => { e.preventDefault(); act.mutate(async () => unwrap(await auth.client.POST('/v1/businesses/{business_id}/trade-ins/{trade_in_id}/complete', { params: { path }, body: { code: code.trim() } }))); }}>
            <label className={fieldLabel}>{t('tradeIn.shop.enterCode')}<input className={field} required autoCapitalize="characters" autoComplete="off" value={code} onChange={(e) => setCode(e.target.value)} /></label>
            <Button type="submit" loading={act.isPending} disabled={code.trim().length < 6}>{t('tradeIn.shop.complete')}</Button>
          </form>
          <details>
            <summary className="min-h-12 py-3 text-sm underline">{t('tradeIn.shop.revise')}</summary>
            <form className="space-y-2" onSubmit={(e: FormEvent) => { e.preventDefault(); act.mutate(async () => unwrap(await auth.client.POST('/v1/businesses/{business_id}/trade-ins/{trade_in_id}/revise', { params: { path }, body }))); }}>
              {amountFields}
              <Button type="submit" variant="secondary" disabled={!Number(amount) || Number(amount) === mine.amount}>{t('tradeIn.shop.revise')}</Button>
            </form>
          </details>
        </>
      ) : null}
      {x.received_device_id ? (
        <>
          <Alert kind="success">{t('tradeIn.shop.received')}</Alert>
          <Link className="block min-h-12 py-3 font-semibold text-teal-700 underline" href={`/shop/${businessId}/sell?device=${x.received_device_id}`}>{t('tradeIn.shop.resell')}</Link>
        </>
      ) : null}
    </li>
  );
}
