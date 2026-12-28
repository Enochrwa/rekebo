'use client';

import { unwrap, type components } from '@rekebo/api-client';
import { useMutation, useQuery } from '@tanstack/react-query';
import { useLocale, useTranslations } from 'next-intl';
import { useState } from 'react';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { field, fieldLabel, type T } from '@/features/market/common';
import { Problem } from '@/features/parts/common';
import { money } from '@/features/quotes/lib';
import { card, deviceName, download, type Organisation } from './common';

type Group = components['schemas']['GroupOut'];

export function ReportTable({ heading, groups, none }: { heading: string; groups: Group[]; none: string }) {
  const t = useTranslations() as unknown as T;
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <caption className="py-2 text-left font-semibold">{heading}</caption>
        <thead>
          <tr className="border-b text-left text-gray-600">
            <th scope="col" className="py-1 pr-2 font-medium"><span className="sr-only">{heading}</span></th>
            {(['devices', 'disposed', 'inRequest', 'repairs', 'spend'] as const).map((k) => <th key={k} scope="col" className="px-2 py-1 text-right font-medium">{t(`fleet.report.${k}`)}</th>)}
          </tr>
        </thead>
        <tbody>
          {groups.map((g) => (
            <tr key={g.id ?? 'none'} className="border-b border-gray-100">
              <th scope="row" className="py-1 pr-2 text-left font-normal">{g.name ?? none}</th>
              <td className="px-2 text-right">{g.devices}</td>
              <td className="px-2 text-right">{g.disposed}</td>
              <td className="px-2 text-right">{g.in_request}</td>
              <td className="px-2 text-right">{g.repairs}</td>
              <td className="px-2 text-right">{money(g.spend, 'RWF')}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function Reports({ org }: { org: Organisation }) {
  const t = useTranslations() as unknown as T;
  const lang = useLocale() as 'en';
  const auth = useAuthManager();
  const [since, setSince] = useState('');
  const [until, setUntil] = useState('');
  const query = { lang, ...(since ? { since } : {}), ...(until ? { until } : {}) };
  const path = { organization_id: org.id };
  const report = useQuery({ queryKey: ['fleet', org.id, 'report', since, until, lang], queryFn: async () => unwrap(await auth.client.GET('/v1/organizations/{organization_id}/report', { params: { path, query } })) });
  const save = useMutation({
    mutationFn: async (kind: 'devices' | 'departments') => unwrap(await auth.client.GET('/v1/organizations/{organization_id}/export', { params: { path, query: { ...query, kind } } })),
    onSuccess: (file) => download(file.filename, file.csv),
  });
  const data = report.data;
  return (
    <section className="space-y-3">
      <div className="grid gap-2 sm:grid-cols-2">
        <label className={fieldLabel}>{t('fleet.report.from')}<input type="date" className={field} value={since || data?.since || ''} onChange={(e) => setSince(e.target.value)} /></label>
        <label className={fieldLabel}>{t('fleet.report.to')}<input type="date" className={field} value={until || data?.until || ''} onChange={(e) => setUntil(e.target.value)} /></label>
      </div>
      <Problem error={report.error ?? save.error} />
      {data ? (
        <>
          <dl className="grid grid-cols-3 gap-2 text-center">
            {([['devices', String(data.total.devices)], ['repairs', String(data.total.repairs)], ['spend', money(data.total.spend, data.currency)]] as const).map(([k, v]) => (
              <div key={k} className={card}><dt className="text-xs text-gray-600">{t(`fleet.report.${k}`)}</dt><dd className="text-lg font-bold">{v}</dd></div>
            ))}
          </dl>
          <p className="text-xs text-gray-600">{t('fleet.report.spendHint')}</p>
          <ReportTable heading={t('fleet.report.byDepartment')} groups={data.departments} none={t('fleet.devices.noDepartment')} />
          <ReportTable heading={t('fleet.report.byCategory')} groups={data.categories} none="—" />
          {data.watch.length ? (
            <div className={card}>
              <h2 className="font-semibold">{t('fleet.report.watch')}</h2>
              <p className="text-xs text-gray-600">{t('fleet.report.watchHint')}</p>
              <ul className="text-sm">{data.watch.map((d) => <li key={d.id}>{d.asset_tag ? `${d.asset_tag} · ` : ''}{deviceName(d)} · {t('fleet.devices.repairs', { count: d.repairs })}</li>)}</ul>
            </div>
          ) : null}
        </>
      ) : null}
      <Button variant="secondary" onClick={() => save.mutate('devices')}>{t('fleet.report.exportDevices')}</Button>
      <Button variant="secondary" onClick={() => save.mutate('departments')}>{t('fleet.report.exportDepartments')}</Button>
    </section>
  );
}
