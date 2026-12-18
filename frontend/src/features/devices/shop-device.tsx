'use client';

import { unwrap } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import Link from 'next/link';
import { useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { problemRef } from '@/lib/api-errors';
import { apiLang } from '@/lib/public-client';
import { COMPONENTS, CORRECTION_REASONS, GRADES, OUTCOMES, SHOP_EVENT_TYPES, dayLabel, deviceName, identifierLines, type T } from './lib';
import { ChainBadge, Timeline } from './timeline';

const select = 'min-h-12 w-full rounded-lg border border-gray-300 bg-white px-3 text-base';

/** The Passport as a shop sees it: only what the owner or the job lets it see, plus the form to add to it. */
export function ShopDeviceView({ businessId, deviceId }: { businessId: string; deviceId: string }) {
  const t = useTranslations() as unknown as T;
  const auth = useAuthManager();
  const qc = useQueryClient();
  const key = ['biz', businessId, 'device', deviceId];
  const q = useQuery({ queryKey: key, queryFn: async () => unwrap(await auth.client.GET('/v1/businesses/{business_id}/devices/{device_id}', { params: { path: { business_id: businessId, device_id: deviceId }, query: { lang: apiLang() } } })) });
  const [type, setType] = useState<(typeof SHOP_EVENT_TYPES)[number]>('inspected');
  const [component, setComponent] = useState<(typeof COMPONENTS)[number]>('screen');
  const [grade, setGrade] = useState<(typeof GRADES)[number] | ''>('');
  const [outcome, setOutcome] = useState<(typeof OUTCOMES)[number] | ''>('');
  const [idem, setIdem] = useState(() => crypto.randomUUID());
  const add = useMutation({
    mutationFn: async () => unwrap(await auth.client.POST('/v1/businesses/{business_id}/devices/{device_id}/events', {
      params: { path: { business_id: businessId, device_id: deviceId }, header: { 'Idempotency-Key': idem } },
      body: { type, component, part_grade: type === 'part_replaced' ? (grade || null) : null, outcome: type === 'inspected' ? (outcome || null) : null },
    })),
    onSuccess: (d) => { qc.setQueryData(key, d); setIdem(crypto.randomUUID()); },
  });
  const correct = useMutation({
    mutationFn: async (v: { id: string; reason: (typeof CORRECTION_REASONS)[number] }) => unwrap(await auth.client.POST('/v1/businesses/{business_id}/devices/{device_id}/events/{event_id}/correction', { params: { path: { business_id: businessId, device_id: deviceId, event_id: v.id } }, body: { reason: v.reason } })),
    onSuccess: (d) => qc.setQueryData(key, d),
  });
  const d = q.data;
  const err = q.error ?? add.error ?? correct.error;
  if (!d) return <section>{err ? <Alert kind="error">{t(problemRef(err).key)}</Alert> : <p role="status" aria-busy="true">…</p>}</section>;
  return (
    <section className="space-y-4" data-testid="shop-device">
      <header className="space-y-1">
        <h3 className="text-lg font-semibold">{deviceName({ nickname: null, brand: d.brand, model_name: d.model_name, category: d.category })}</h3>
        <p className="text-sm text-gray-600">{[d.category, ...identifierLines(d, t)].join(' · ')}</p>
      </header>
      <ChainBadge chain={d.chain} t={t} />
      <Timeline events={d.events} t={t} />
      {d.events.some((e) => e.own && !e.corrected && (e.type === 'inspected' || e.type === 'part_replaced' || e.type === 'upgraded')) ? (
        <ul className="space-y-1">
          {d.events.filter((e) => e.own && !e.corrected && ['inspected', 'part_replaced', 'upgraded'].includes(e.type)).map((e) => (
            <li key={e.id}>
              <label className="block text-sm font-medium">{t('passport.shop.correct')} · {t(`passport.event.${e.type}`)} {dayLabel(e.occurred_at)}
                <select className={select} defaultValue="" onChange={(ev) => { if (ev.target.value) correct.mutate({ id: e.id, reason: ev.target.value as (typeof CORRECTION_REASONS)[number] }); }}>
                  <option value="" />{CORRECTION_REASONS.map((r) => <option key={r} value={r}>{t(`passport.reason.${r}`)}</option>)}
                </select>
              </label>
            </li>
          ))}
        </ul>
      ) : null}
      {d.can_record ? (
        <form className="space-y-3 rounded-lg border border-gray-200 p-3" onSubmit={(e) => { e.preventDefault(); add.mutate(); }}>
          <h4 className="font-semibold">{t('passport.shop.add')}</h4>
          <label className="block space-y-1 text-sm font-medium">{t('passport.shop.type')}
            <select className={select} value={type} onChange={(e) => setType(e.target.value as typeof type)}>{SHOP_EVENT_TYPES.map((x) => <option key={x} value={x}>{t(`passport.shop.types.${x}`)}</option>)}</select>
          </label>
          <label className="block space-y-1 text-sm font-medium">{t('passport.shop.component')}
            <select className={select} value={component} onChange={(e) => setComponent(e.target.value as typeof component)}>{COMPONENTS.map((x) => <option key={x} value={x}>{t(`passport.component.${x}`)}</option>)}</select>
          </label>
          {type === 'part_replaced' ? (
            <label className="block space-y-1 text-sm font-medium">{t('passport.shop.grade')}
              <select className={select} required value={grade} onChange={(e) => setGrade(e.target.value as typeof grade)}><option value="" />{GRADES.map((x) => <option key={x} value={x}>{t(`passport.grade.${x}`)}</option>)}</select>
            </label>
          ) : null}
          {type === 'inspected' ? (
            <label className="block space-y-1 text-sm font-medium">{t('passport.shop.outcome')}
              <select className={select} required value={outcome} onChange={(e) => setOutcome(e.target.value as typeof outcome)}><option value="" />{OUTCOMES.map((x) => <option key={x} value={x}>{t(`passport.outcome.${x}`)}</option>)}</select>
            </label>
          ) : null}
          <Button type="submit" loading={add.isPending}>{t('passport.shop.submit')}</Button>
        </form>
      ) : <p className="text-sm text-gray-600">{t('passport.shop.cantRecord')}</p>}
      {err ? <Alert kind="error">{t(problemRef(err).key)}</Alert> : null}
    </section>
  );
}

/** On a repair: the Passport of the device being repaired, if the customer linked one (or the job made one). */
export function ShopTicketDevice({ businessId, ticketId }: { businessId: string; ticketId: string }) {
  const t = useTranslations() as unknown as T;
  const auth = useAuthManager();
  const q = useQuery({ queryKey: ['biz', businessId, 'ticket', ticketId, 'device'], queryFn: async () => unwrap(await auth.client.GET('/v1/businesses/{business_id}/tickets/{ticket_id}/device', { params: { path: { business_id: businessId, ticket_id: ticketId } } })) });
  if (!q.data || !('device_id' in q.data)) return null;
  return (
    <section aria-labelledby="dev-h" className="space-y-3 border-t border-gray-200 pt-4">
      <h3 id="dev-h" className="text-lg font-semibold">{t('passport.shop.title')}</h3>
      {q.data.device_id ? <ShopDeviceView businessId={businessId} deviceId={q.data.device_id} /> : <p className="text-sm text-gray-600">{t('passport.shop.none')}</p>}
    </section>
  );
}

/** Devices that customers have shared with this shop (by shop address, for a limited time). */
export function ShopSharedDevices({ businessId }: { businessId: string }) {
  const t = useTranslations() as unknown as T;
  const auth = useAuthManager();
  const q = useQuery({ queryKey: ['biz', businessId, 'shared-devices'], queryFn: async () => unwrap(await auth.client.GET('/v1/businesses/{business_id}/shared-devices', { params: { path: { business_id: businessId } } })) });
  return (
    <main className="space-y-4 p-6">
      <h2 className="text-xl font-semibold">{t('passport.shop.shared')}</h2>
      {q.isSuccess && q.data.length === 0 ? <p className="text-gray-600">{t('passport.shop.sharedEmpty')}</p> : null}
      <ul className="space-y-2">
        {(q.data ?? []).map((s) => (
          <li key={s.device.id}>
            <Link href={`/shop/${businessId}/devices/${s.device.id}`} className="block rounded-lg border border-gray-200 p-3">
              <span className="block font-semibold">{deviceName(s.device)}</span>
              <span className="block text-sm text-gray-600">{[s.device.category, ...identifierLines(s.device, t)].join(' · ')} · {t('passport.shop.until', { date: dayLabel(s.expires_at) })}</span>
            </Link>
          </li>
        ))}
      </ul>
    </main>
  );
}
