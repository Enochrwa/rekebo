'use client';

import { unwrap, type components } from '@rekebo/api-client';
import { FRESH_CHECKS, ownerStep, type DeviceChecks } from '@rekebo/validators';
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import Link from 'next/link';
import { useLocale, useTranslations } from 'next-intl';
import { useRef, useState, type FormEvent } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { ChecksFields, field, fieldLabel, type T } from '@/features/market/common';
import { Problem } from '@/features/parts/common';
import { money } from '@/features/quotes/lib';
import { publicClient } from '@/lib/public-client';

export type TradeIn = components['schemas']['TradeInOut'];
const day = (iso: string) => iso.slice(0, 10);

export function StartTradeIn({ deviceId, listingId, onSent }: { deviceId?: string; listingId?: string; onSent: (id: string) => void }) {
  const t = useTranslations() as unknown as T;
  const lang = useLocale() as 'en';
  const auth = useAuthManager();
  const [device, setDevice] = useState(deviceId ?? '');
  const [district, setDistrict] = useState('');
  const [note, setNote] = useState('');
  const [checks, setChecks] = useState<DeviceChecks>({ ...FRESH_CHECKS });
  const intent = useRef({ for: '', key: '' });
  const devices = useQuery({ queryKey: ['me', 'devices'], queryFn: async () => unwrap(await auth.client.GET('/v1/me/devices', { params: { query: {} } })) });
  const districts = useQuery({ queryKey: ['districts', lang], queryFn: async () => unwrap(await publicClient().GET('/v1/admin-areas', { params: { query: { level: 'district', lang } } })) });
  const target = useQuery({
    queryKey: ['market', 'listing', listingId, lang], enabled: !!listingId, retry: false,
    queryFn: async () => unwrap(await publicClient().GET('/v1/public/listings/{listing_id}', { params: { path: { listing_id: listingId! }, query: { lang } } })),
  });
  const send = useMutation({
    mutationFn: async () => {
      const body = { device_id: device, district_id: district, checks, note, target_listing_id: listingId ?? null };
      const what = JSON.stringify(body);
      if (intent.current.for !== what) intent.current = { for: what, key: crypto.randomUUID() };
      return unwrap(await auth.client.POST('/v1/me/trade-ins', { params: { header: { 'Idempotency-Key': intent.current.key }, query: { lang } }, body }));
    },
    onSuccess: (made) => onSent(made.id),
  });
  const active = devices.data?.items.filter((d) => d.status === 'active') ?? [];
  return (
    <form className="space-y-3" onSubmit={(e: FormEvent) => { e.preventDefault(); send.mutate(); }}>
      {target.data ? <Alert kind="info">{t('tradeIn.upgradeFor', { title: target.data.title })} ({money(target.data.price, target.data.currency)})</Alert> : null}
      <Problem error={target.error} />
      {devices.isSuccess && active.length === 0 ? <p className="text-sm">{t('tradeIn.noDevices')} <Link className="underline" href="/me/devices">{t('nav.devices')}</Link></p> : null}
      <label className={fieldLabel}>{t('tradeIn.device')}
        <select className={field} required value={device} onChange={(e) => setDevice(e.target.value)}>
          <option value="">{t('tradeIn.chooseDevice')}</option>
          {active.map((d) => <option key={d.id} value={d.id}>{[d.brand, d.model_name].filter(Boolean).join(' ') || d.category} ({d.public_code})</option>)}
        </select>
      </label>
      <label className={fieldLabel}>{t('tradeIn.district')}
        <select className={field} required value={district} onChange={(e) => setDistrict(e.target.value)}>
          <option value="">—</option>
          {districts.data?.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
        </select>
      </label>
      <ChecksFields value={checks} onChange={setChecks} />
      <label className={fieldLabel}>{t('tradeIn.note')}<textarea className={`${field} py-2`} rows={2} maxLength={300} value={note} onChange={(e) => setNote(e.target.value)} /></label>
      <p className="text-sm text-gray-600">{t('tradeIn.privacy')}</p>
      <Problem error={send.error} />
      <Button type="submit" loading={send.isPending} disabled={!device || !district}>{t('tradeIn.send')}</Button>
    </form>
  );
}

export function MyTradeIns() {
  const t = useTranslations() as unknown as T;
  const lang = useLocale() as 'en';
  const auth = useAuthManager();
  const list = useInfiniteQuery({
    queryKey: ['me', 'trade-ins', lang],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) => unwrap(await auth.client.GET('/v1/me/trade-ins', { params: { query: { lang, ...(pageParam ? { before: pageParam } : {}) } } })),
    getNextPageParam: (last) => last.next_cursor ?? null,
  });
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  return (
    <main className="mx-auto max-w-md space-y-4 p-6 pb-16">
      <h1 className="text-2xl font-bold">{t('tradeIn.title')}</h1>
      <p className="text-sm text-gray-600">{t('tradeIn.intro')}</p>
      <Link href="/me/trade-ins/new" className="inline-flex min-h-12 w-full items-center justify-center rounded-lg bg-teal-600 px-4 font-semibold text-white">{t('tradeIn.send')}</Link>
      <Problem error={list.error} />
      {list.isSuccess && items.length === 0 ? <p className="text-sm text-gray-600">{t('tradeIn.none')}</p> : null}
      <ul className="space-y-2">
        {items.map((x) => (
          <li key={x.id}>
            <Link href={`/me/trade-ins/${x.id}`} className="block rounded-lg border border-gray-200 p-3">
              <span className="block font-semibold">{x.device.model_name ?? x.device.category_name}</span>
              <span className="block text-sm">{t(`tradeIn.status.${x.status}`)}, {t('tradeIn.offerCount', { count: x.offers.length })}</span>
              <span className="block text-xs text-gray-600">{day(x.created_at)}</span>
            </Link>
          </li>
        ))}
      </ul>
      {list.hasNextPage ? <Button variant="secondary" onClick={() => void list.fetchNextPage()}>{t('tradeIn.more')}</Button> : null}
    </main>
  );
}

export function TradeInDetail({ id }: { id: string }) {
  const t = useTranslations() as unknown as T;
  const lang = useLocale() as 'en';
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [code, setCode] = useState<string | null>(null);
  const key = ['me', 'trade-in', id, lang];
  const q = useQuery({ queryKey: key, refetchInterval: 30_000, queryFn: async () => unwrap(await auth.client.GET('/v1/me/trade-ins/{trade_in_id}', { params: { path: { trade_in_id: id }, query: { lang } } })) });
  const act = useMutation({
    mutationFn: async (run: () => Promise<unknown>) => run(),
    onSettled: () => { void qc.invalidateQueries({ queryKey: key }); void qc.invalidateQueries({ queryKey: ['me', 'trade-ins'] }); },
  });
  const path = { trade_in_id: id };
  const d = q.data;
  const step = d ? ownerStep(d) : null;
  const accepted = d?.offers.find((o) => o.status === 'accepted');
  return (
    <main className="mx-auto max-w-md space-y-4 p-6 pb-16">
      <Link href="/me/trade-ins" className="text-sm text-teal-700 underline">{t('tradeIn.title')}</Link>
      <Problem error={q.error} />
      {d ? (
        <>
          <h1 className="text-2xl font-bold">{d.device.model_name ?? d.device.category_name}</h1>
          <p className="text-sm">{t(`tradeIn.status.${d.status}`)}{d.status === 'open' || d.status === 'accepted' ? `. ${t('tradeIn.until', { date: day(d.expires_at) })}` : ''}</p>
          <p className="text-sm text-gray-600">{t('market.gradeN', { grade: d.device.grade.toUpperCase() })}, {d.district_name}</p>
          {d.target ? <Alert kind="info">{t('tradeIn.upgradeFor', { title: d.target.title })}{d.target.available ? '' : `. ${t('tradeIn.upgradeGone')}`}</Alert> : null}
          {step === 'revision' && accepted?.revised_amount ? (
            <div className="space-y-2 rounded-lg border border-gray-200 p-3">
              <p className="font-semibold">{t('tradeIn.revised', { amount: money(accepted.revised_amount, accepted.currency) })}</p>
              {accepted.revision_note ? <p className="text-sm">{accepted.revision_note}</p> : null}
              <Button onClick={() => act.mutate(async () => unwrap(await auth.client.POST('/v1/me/trade-ins/{trade_in_id}/revision', { params: { path }, body: { agree: true } })))}>{t('tradeIn.agree')}</Button>
              <Button variant="ghost" onClick={() => act.mutate(async () => unwrap(await auth.client.POST('/v1/me/trade-ins/{trade_in_id}/revision', { params: { path }, body: { agree: false } })))}>{t('tradeIn.refuse')}</Button>
            </div>
          ) : null}
          {step === 'handover' ? (
            <div className="space-y-2">
              <Button loading={act.isPending} onClick={() => act.mutate(async () => { setCode(unwrap(await auth.client.POST('/v1/me/trade-ins/{trade_in_id}/handover', { params: { path } })).code); })}>{t('tradeIn.getCode')}</Button>
              {code ? <Alert kind="success"><strong>{t('tradeIn.code', { code })}</strong> {t('tradeIn.codeHint')}</Alert> : null}
            </div>
          ) : null}
          <Problem error={act.error} />
          <h2 className="text-lg font-semibold">{t('tradeIn.offers')}</h2>
          {d.offers.length === 0 ? <p className="text-sm text-gray-600">{t('tradeIn.status.open')}</p> : <p className="text-sm text-gray-600">{t('tradeIn.offerNote')}</p>}
          <ul className="space-y-3">
            {d.offers.map((o) => (
              <li key={o.id} className="space-y-1 rounded-lg border border-gray-200 p-3">
                <p className="text-2xl font-bold">{money(o.amount, o.currency)}</p>
                {o.shop ? <p className="text-sm"><Link className="font-semibold underline" href={`/${o.shop.slug}`} prefetch={false}>{o.shop.name}</Link> · {t(`duka.tier.${o.shop.verification_tier}`)}{o.shop.area_name ? `, ${o.shop.area_name}` : ''}</p> : null}
                {o.you_pay !== null ? <p className="text-sm font-medium">{t('tradeIn.youPay', { amount: money(o.you_pay, o.currency) })}</p> : null}
                {o.note ? <p className="text-sm">{o.note}</p> : null}
                {o.status === 'accepted' || o.status === 'declined' ? <p className="text-sm">{t(`tradeIn.${o.status}`)}</p> : null}
                {d.status === 'open' && o.status === 'offered' ? <Button onClick={() => act.mutate(async () => unwrap(await auth.client.POST('/v1/me/trade-ins/{trade_in_id}/offers/{offer_id}/accept', { params: { path: { trade_in_id: id, offer_id: o.id } } })))}>{t('tradeIn.accept')}</Button> : null}
                {o.status === 'accepted' && o.shop?.contact_phone ? <a className="block min-h-12 py-3 font-semibold text-teal-700 underline" href={`tel:${o.shop.contact_phone}`}>{t('market.call')}</a> : null}
              </li>
            ))}
          </ul>
          {d.status === 'open' || d.status === 'accepted' ? <Button variant="ghost" onClick={() => act.mutate(async () => unwrap(await auth.client.POST('/v1/me/trade-ins/{trade_in_id}/cancel', { params: { path } })))}>{t('tradeIn.cancel')}</Button> : null}
        </>
      ) : null}
    </main>
  );
}
