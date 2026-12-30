'use client';

import { unwrap, type components } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useLocale, useTranslations } from 'next-intl';
import { useState } from 'react';
import { Button } from '@/components/ui/button';
import { useAuthManager, useAuthState } from '@/features/auth/auth-provider';
import { card, day } from '@/features/fleet/common';
import { field, fieldLabel, type T } from '@/features/market/common';
import { Problem } from '@/features/parts/common';
import { can } from '@/lib/permissions';
import { saveCsv } from './csv';

type City = components['schemas']['CityOut'];
const STAGES = ['planned', 'pilot', 'live'] as const;
const NUMBERS = ['working', 'active', 'verified', 'requests', 'quoted', 'completed', 'disputes', 'inspectors'] as const;

function CityDetail({ city }: { city: City }) {
  const t = useTranslations() as unknown as T;
  const auth = useAuthManager();
  const { user } = useAuthState();
  const qc = useQueryClient();
  const [stage, setStage] = useState<(typeof STAGES)[number]>(city.stage ?? 'planned');
  const [target, setTarget] = useState(String(city.shop_target));
  const path = { district_id: city.district_id };
  const trend = useQuery({ queryKey: ['admin', 'cities', 'trend', city.district_id], queryFn: async () => unwrap(await auth.client.GET('/v1/admin/city-ops/{district_id}/trend', { params: { path } })) });
  const save = useMutation({
    mutationFn: async () => unwrap(await auth.client.PUT('/v1/admin/city-ops/{district_id}/plan', { params: { path }, body: { stage, shop_target: Number(target) } })),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['admin', 'cities'] }),
  });
  return (
    <div className="space-y-2">
      <Problem error={trend.error ?? save.error} />
      {trend.data ? (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead><tr>{(['week', 'requests', 'quoted', 'completed', 'newShops'] as const).map((k) => <th key={k} scope="col" className="p-1 text-left">{t(`cities.${k}`)}</th>)}</tr></thead>
            <tbody>{trend.data.map((w) => <tr key={w.start}><td className="p-1">{day(w.start)}</td><td className="p-1">{w.requests}</td><td className="p-1">{w.quoted}</td><td className="p-1">{w.completed}</td><td className="p-1">{w.new_shops}</td></tr>)}</tbody>
          </table>
        </div>
      ) : null}
      {can(user?.roles, 'ops.manage') ? (
        <>
          <label className={fieldLabel}>{t('cities.stage')}
            <select className={field} value={stage} onChange={(e) => setStage(e.target.value as typeof stage)}>
              {STAGES.map((s) => <option key={s} value={s}>{t(`cities.stage_${s}`)}</option>)}
            </select>
          </label>
          <label className={fieldLabel}>{t('cities.target')}<input className={field} type="number" min={0} max={100000} value={target} onChange={(e) => setTarget(e.target.value)} /></label>
          <Button loading={save.isPending} disabled={target === ''} onClick={() => save.mutate()}>{t('cities.save')}</Button>
        </>
      ) : null}
    </div>
  );
}

export function CityDashboard() {
  const t = useTranslations() as unknown as T;
  const lang = useLocale() as 'en';
  const auth = useAuthManager();
  const [days, setDays] = useState(30);
  const [open, setOpen] = useState<string | null>(null);
  const cities = useQuery({ queryKey: ['admin', 'cities', lang, days], queryFn: async () => unwrap(await auth.client.GET('/v1/admin/city-ops', { params: { query: { lang, days } } })) });
  const download = useMutation({ mutationFn: async () => saveCsv('rekebo-cities.csv', unwrap(await auth.client.GET('/v1/admin/city-ops/export', { params: { query: { lang, days } }, parseAs: 'text' }))) });
  return (
    <div className="space-y-3">
      <label className={fieldLabel}>{t('cities.window')}
        <select className={field} value={days} onChange={(e) => setDays(Number(e.target.value))}>
          {[7, 30, 90].map((d) => <option key={d} value={d}>{t('cities.days', { days: d })}</option>)}
        </select>
      </label>
      <Button variant="ghost" loading={download.isPending} onClick={() => download.mutate()}>{t('cities.export')}</Button>
      <Problem error={cities.error ?? download.error} />
      <ul className="space-y-2">
        {cities.data?.map((c) => (
          <li key={c.district_id} className={card}>
            <p className="font-semibold">{c.name}{c.stage ? ` · ${t(`cities.stage_${c.stage}`)}` : ''}</p>
            {c.flags.length ? <ul className="flex flex-wrap gap-1">{c.flags.map((f) => <li key={f} className="rounded-full bg-amber-100 px-2 py-1 text-xs text-amber-900">{t(`cities.flag_${f}`)}</li>)}</ul> : null}
            <dl className="grid grid-cols-2 gap-1 text-sm sm:grid-cols-4">
              {NUMBERS.map((k) => <div key={k}><dt className="text-xs text-gray-600">{t(`cities.${k}`)}</dt><dd className="font-semibold">{c[k]}{k === 'active' && c.shop_target ? ` / ${c.shop_target}` : ''}</dd></div>)}
              <div><dt className="text-xs text-gray-600">{t('cities.median')}</dt><dd className="font-semibold">{c.median_minutes ?? '—'}</dd></div>
            </dl>
            <Button variant="ghost" onClick={() => setOpen(open === c.district_id ? null : c.district_id)}>{t(open === c.district_id ? 'cities.hide' : 'cities.details')}</Button>
            {open === c.district_id ? <CityDetail city={c} /> : null}
          </li>
        ))}
      </ul>
    </div>
  );
}
