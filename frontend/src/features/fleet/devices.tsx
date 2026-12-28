'use client';

import { unwrap } from '@rekebo/api-client';
import { useInfiniteQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import Link from 'next/link';
import { useLocale, useTranslations } from 'next-intl';
import { useState, type FormEvent } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { field, fieldLabel, type T } from '@/features/market/common';
import { Problem } from '@/features/parts/common';
import { money } from '@/features/quotes/lib';
import { canWrite, card, day, deviceName, useDepartments, useDeviceKinds, useIntentKey, type Department, type FleetDevice, type Organisation } from './common';

export function Devices({ org }: { org: Organisation }) {
  const t = useTranslations() as unknown as T;
  const lang = useLocale() as 'en';
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [q, setQ] = useState('');
  const [department, setDepartment] = useState('');
  const departments = useDepartments(org.id);
  const list = useInfiniteQuery({
    queryKey: ['fleet', org.id, 'devices', q, department, lang],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) => unwrap(await auth.client.GET('/v1/organizations/{organization_id}/devices', { params: { path: { organization_id: org.id }, query: { lang, ...(q.trim() ? { q: q.trim() } : {}), ...(department ? { department_id: department } : {}), ...(pageParam ? { before: pageParam } : {}) } } })),
    getNextPageParam: (last) => last.next_cursor ?? null,
  });
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  const changed = () => void qc.invalidateQueries({ queryKey: ['fleet', org.id] });
  const write = canWrite(org);
  return (
    <section className="space-y-3">
      <div className="grid gap-2 sm:grid-cols-2">
        <label className={fieldLabel}>{t('fleet.devices.search')}<input className={field} type="search" maxLength={60} value={q} onChange={(e) => setQ(e.target.value)} /></label>
        <label className={fieldLabel}>{t('fleet.devices.department')}
          <select className={field} value={department} onChange={(e) => setDepartment(e.target.value)}>
            <option value="">{t('fleet.devices.allDepartments')}</option>
            {departments.data?.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
          </select>
        </label>
      </div>
      <Problem error={list.error} />
      {list.data ? <p className="text-sm text-gray-600">{t('fleet.devices.count', { count: list.data.pages[0]?.total ?? 0 })}</p> : null}
      {list.isSuccess && items.length === 0 && !q && !department ? <p className="text-sm">{t('fleet.devices.none')}</p> : null}
      <ul className="space-y-2">
        {items.map((d) => <DeviceRow key={d.id} org={org} device={d} departments={departments.data ?? []} write={write} onChanged={changed} />)}
      </ul>
      {list.hasNextPage ? <Button variant="secondary" onClick={() => void list.fetchNextPage()}>{t('fleet.devices.more')}</Button> : null}
      {write ? <><AddDevice org={org} departments={departments.data ?? []} onChanged={changed} /><Receive org={org} onChanged={changed} /></> : null}
    </section>
  );
}

export function DeviceRow({ org, device: d, departments, write, onChanged }: { org: Organisation; device: FleetDevice; departments: Department[]; write: boolean; onChanged: () => void }) {
  const t = useTranslations() as unknown as T;
  const auth = useAuthManager();
  const [tag, setTag] = useState(d.asset_tag ?? '');
  const [custodian, setCustodian] = useState(d.custodian ?? '');
  const [department, setDepartment] = useState(d.department_id ?? '');
  const [reason, setReason] = useState<'recycled' | 'discarded' | 'lost' | 'other'>('recycled');
  const [code, setCode] = useState('');
  const path = { organization_id: org.id, device_id: d.id };
  const act = useMutation({ mutationFn: async (run: () => Promise<unknown>) => run(), onSuccess: onChanged });
  const departmentName = departments.find((x) => x.id === d.department_id)?.name;
  return (
    <li className={card}>
      <p className="font-semibold">{d.asset_tag ? `${d.asset_tag} · ` : ''}{deviceName(d)}</p>
      <p className="text-sm text-gray-600">{[d.category_name, departmentName, d.custodian].filter(Boolean).join(' · ')}</p>
      <p className="text-sm">
        {d.status === 'disposed' ? t('fleet.devices.disposed') : d.in_request ? t('fleet.devices.inRequest') : null}
        {d.repairs ? ` ${t('fleet.devices.repairs', { count: d.repairs })}` : ''}
        {d.price_amount !== null ? ` · ${money(d.price_amount, 'RWF')}` : ''}
        {d.acquired_on ? ` · ${day(d.acquired_on)}` : ''}
      </p>
      <details>
        <summary className="min-h-12 py-3 text-sm underline">{t('fleet.devices.manage')}</summary>
        <div className="space-y-2">
          <Link className="block py-2 text-sm underline" href={`/p/${d.passport_code}`}>{t('fleet.devices.passport')}</Link>
          <Problem error={act.error} />
          {write ? (
            <form className="space-y-2" onSubmit={(e: FormEvent) => { e.preventDefault(); act.mutate(async () => unwrap(await auth.client.PATCH('/v1/organizations/{organization_id}/devices/{device_id}', { params: { path }, body: { asset_tag: tag.trim() || null, custodian: custodian.trim() || null, department_id: department || null } }))); }}>
              <label className={fieldLabel}>{t('fleet.devices.assetTag')}<input className={field} maxLength={40} value={tag} onChange={(e) => setTag(e.target.value)} /></label>
              <label className={fieldLabel}>{t('fleet.devices.custodian')}<input className={field} maxLength={60} value={custodian} onChange={(e) => setCustodian(e.target.value)} /></label>
              <label className={fieldLabel}>{t('fleet.devices.department')}
                <select className={field} value={department} onChange={(e) => setDepartment(e.target.value)}>
                  <option value="">{t('fleet.devices.noDepartment')}</option>
                  {departments.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
                </select>
              </label>
              <Button type="submit" variant="secondary" loading={act.isPending}>{t('fleet.save')}</Button>
            </form>
          ) : null}
          {write && d.status === 'active' && !d.in_request ? (
            <>
              <Button variant="ghost" onClick={() => act.mutate(async () => { setCode(unwrap(await auth.client.POST('/v1/organizations/{organization_id}/devices/{device_id}/transfer', { params: { path } })).code); })}>{t('fleet.devices.release')}</Button>
              {code ? <Alert kind="info">{t('fleet.devices.releaseHint')} <strong className="select-all font-mono">{code}</strong></Alert> : null}
              <label className={fieldLabel}>{t('fleet.devices.reason')}
                <select className={field} value={reason} onChange={(e) => setReason(e.target.value as typeof reason)}>
                  {(['recycled', 'discarded', 'lost', 'other'] as const).map((r) => <option key={r} value={r}>{t(`fleet.devices.reasons.${r}`)}</option>)}
                </select>
              </label>
              <Button variant="danger" onClick={() => act.mutate(async () => unwrap(await auth.client.POST('/v1/organizations/{organization_id}/devices/{device_id}/dispose', { params: { path }, body: { reason } })))}>{t('fleet.devices.dispose')}</Button>
            </>
          ) : null}
        </div>
      </details>
    </li>
  );
}

function AddDevice({ org, departments, onChanged }: { org: Organisation; departments: Department[]; onChanged: () => void }) {
  const t = useTranslations() as unknown as T;
  const auth = useAuthManager();
  const kinds = useDeviceKinds();
  const keyFor = useIntentKey();
  const empty = { category_id: '', brand: '', model_name: '', serial: '', imei: '', asset_tag: '', department_id: '', custodian: '', acquired_on: '', price: '' };
  const [v, setV] = useState(empty);
  const add = useMutation({
    mutationFn: async () => {
      const { price, ...rest } = v;
      const body = { ...Object.fromEntries(Object.entries(rest).filter(([, x]) => x !== '')), category_id: v.category_id, ...(price ? { price_amount: Number(price) } : {}) };
      return unwrap(await auth.client.POST('/v1/organizations/{organization_id}/devices', { params: { path: { organization_id: org.id }, header: { 'Idempotency-Key': keyFor(body) } }, body }));
    },
    onSuccess: () => { keyFor.done(); setV(empty); onChanged(); },
  });
  const text = (name: keyof typeof empty, label: string, extra: Record<string, unknown> = {}) => (
    <label className={fieldLabel}>{t(label)}<input className={field} value={v[name]} onChange={(e) => setV({ ...v, [name]: e.target.value })} {...extra} /></label>
  );
  return (
    <details>
      <summary className="min-h-12 py-3 font-semibold text-teal-700">{t('fleet.devices.add')}</summary>
      <form className="space-y-2" onSubmit={(e: FormEvent) => { e.preventDefault(); add.mutate(); }}>
        <label className={fieldLabel}>{t('fleet.devices.category')}
          <select className={field} required value={v.category_id} onChange={(e) => setV({ ...v, category_id: e.target.value })}>
            <option value="">—</option>
            {kinds.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
        </label>
        {text('brand', 'fleet.devices.brand', { maxLength: 40 })}
        {text('model_name', 'fleet.devices.model', { maxLength: 60 })}
        {text('serial', 'fleet.devices.serial', { maxLength: 40 })}
        {text('imei', 'fleet.devices.imei', { maxLength: 24, inputMode: 'numeric' })}
        {text('asset_tag', 'fleet.devices.assetTag', { maxLength: 40 })}
        <label className={fieldLabel}>{t('fleet.devices.department')}
          <select className={field} value={v.department_id} onChange={(e) => setV({ ...v, department_id: e.target.value })}>
            <option value="">{t('fleet.devices.noDepartment')}</option>
            {departments.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
          </select>
        </label>
        {text('custodian', 'fleet.devices.custodian', { maxLength: 60 })}
        {text('acquired_on', 'fleet.devices.acquiredOn', { type: 'date' })}
        {text('price', 'fleet.devices.price', { inputMode: 'numeric', pattern: '[0-9]*', maxLength: 10 })}
        <Problem error={add.error} />
        <Button type="submit" loading={add.isPending} disabled={!v.category_id}>{t('fleet.devices.add')}</Button>
      </form>
    </details>
  );
}

function Receive({ org, onChanged }: { org: Organisation; onChanged: () => void }) {
  const t = useTranslations() as unknown as T;
  const auth = useAuthManager();
  const [code, setCode] = useState('');
  const take = useMutation({
    mutationFn: async () => unwrap(await auth.client.POST('/v1/organizations/{organization_id}/devices/receive', { params: { path: { organization_id: org.id } }, body: { code: code.trim() } })),
    onSuccess: () => { setCode(''); onChanged(); },
  });
  return (
    <details>
      <summary className="min-h-12 py-3 font-semibold text-teal-700">{t('fleet.devices.receive')}</summary>
      <form className="space-y-2" onSubmit={(e: FormEvent) => { e.preventDefault(); take.mutate(); }}>
        <label className={fieldLabel}>{t('fleet.devices.receiveCode')}<input className={field} required autoComplete="off" autoCapitalize="characters" value={code} onChange={(e) => setCode(e.target.value)} /></label>
        <Problem error={take.error} />
        <Button type="submit" loading={take.isPending} disabled={code.trim().length < 6}>{t('fleet.devices.receive')}</Button>
      </form>
    </details>
  );
}
