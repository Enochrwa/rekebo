'use client';

import { unwrap, type components } from '@rekebo/api-client';
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useLocale, useTranslations } from 'next-intl';
import { useState, type FormEvent } from 'react';
import { Button } from '@/components/ui/button';
import { Checkbox } from '@/components/ui/checkbox';
import { useAuthManager } from '@/features/auth/auth-provider';
import { field, fieldLabel, type T } from '@/features/market/common';
import { Problem } from '@/features/parts/common';
import { card } from './common';

type Row = components['schemas']['StaffOrganisationOut'];

export function AdminFleet() {
  const t = useTranslations() as unknown as T;
  const lang = useLocale() as 'en';
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [unverified, setUnverified] = useState(true);
  const numbers = useQuery({ queryKey: ['admin', 'fleet', 'numbers'], retry: false, queryFn: async () => unwrap(await auth.client.GET('/v1/admin/fleet/numbers')) });
  const list = useInfiniteQuery({
    queryKey: ['admin', 'fleet', unverified, lang],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) => unwrap(await auth.client.GET('/v1/admin/organizations', { params: { query: { unverified, lang, ...(pageParam ? { before: pageParam } : {}) } } })),
    getNextPageParam: (last) => last.next_cursor ?? null,
  });
  const changed = () => void qc.invalidateQueries({ queryKey: ['admin', 'fleet'] });
  return (
    <section className="space-y-3">
      {numbers.data ? (
        <dl className="grid grid-cols-2 gap-2 sm:grid-cols-5">
          {([['organisations', numbers.data.organisations], ['verified', numbers.data.verified], ['withDevices', numbers.data.with_devices], ['devices', numbers.data.devices], ['withWork', numbers.data.with_completed_work]] as const).map(([k, v]) => (
            <div key={k} className={card}><dt className="text-xs text-gray-600">{t(`fleet.admin.${k}`)}</dt><dd className="text-xl font-bold">{v}</dd></div>
          ))}
        </dl>
      ) : null}
      <Checkbox label={t('fleet.admin.unverifiedOnly')} checked={unverified} onChange={(e) => setUnverified(e.target.checked)} />
      <Problem error={list.error} />
      <ul className="space-y-2">
        {list.data?.pages.flatMap((p) => p.items).map((o) => <AdminRow key={o.id} org={o} onChanged={changed} />)}
      </ul>
      {list.hasNextPage ? <Button variant="secondary" onClick={() => void list.fetchNextPage()}>{t('fleet.devices.more')}</Button> : null}
    </section>
  );
}

export function AdminRow({ org: o, onChanged }: { org: Row; onChanged: () => void }) {
  const t = useTranslations() as unknown as T;
  const auth = useAuthManager();
  const [limit, setLimit] = useState(String(o.device_limit));
  const path = { organization_id: o.id };
  const act = useMutation({ mutationFn: async (run: () => Promise<unknown>) => run(), onSuccess: onChanged });
  return (
    <li className={card}>
      <p className="font-semibold">{o.name}</p>
      <p className="text-sm text-gray-600">{t(`fleet.kinds.${o.kind}`)} · {o.district_name} · {o.contact_phone} · {t('fleet.devices.count', { count: o.devices })}</p>
      <Problem error={act.error} />
      <Button variant={o.verified ? 'secondary' : 'primary'} onClick={() => act.mutate(async () => unwrap(await auth.client.POST('/v1/admin/organizations/{organization_id}/verification', { params: { path }, body: { verified: !o.verified } })))}>{t(o.verified ? 'fleet.admin.unverify' : 'fleet.admin.verify')}</Button>
      <form className="flex items-end gap-2" onSubmit={(e: FormEvent) => { e.preventDefault(); act.mutate(async () => unwrap(await auth.client.PUT('/v1/admin/organizations/{organization_id}/device-limit', { params: { path }, body: { limit: Number(limit) } }))); }}>
        <label className={`${fieldLabel} flex-1`}>{t('fleet.admin.limit')}<input className={field} inputMode="numeric" value={limit} onChange={(e) => setLimit(e.target.value.replace(/\D/g, ''))} /></label>
        <button type="submit" className="min-h-12 px-3 font-semibold text-teal-700" disabled={!Number(limit)}>{t('fleet.save')}</button>
      </form>
    </li>
  );
}
