'use client';

import { unwrap } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import Link from 'next/link';
import { useLocale, useTranslations } from 'next-intl';
import { useState, type FormEvent } from 'react';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { field, fieldLabel, type T } from '@/features/market/common';
import { Problem } from '@/features/parts/common';
import { card, page, useDistricts, useIntentKey, type Organisation } from './common';

const KINDS = ['school', 'clinic', 'ngo', 'office'] as const;
export type OrgBody = { name: string; kind: (typeof KINDS)[number]; district_id: string; contact_phone: string };

export function OrganisationForm({ initial, onSubmit, pending, submit }: { initial?: Organisation; onSubmit: (body: OrgBody) => void; pending: boolean; submit: string }) {
  const t = useTranslations() as unknown as T;
  const districts = useDistricts();
  const [body, setBody] = useState<OrgBody>({ name: initial?.name ?? '', kind: initial?.kind ?? 'school', district_id: initial?.district_id ?? '', contact_phone: initial?.contact_phone ?? '' });
  const set = (part: Partial<OrgBody>) => setBody((b) => ({ ...b, ...part }));
  return (
    <form className="space-y-3" onSubmit={(e: FormEvent) => { e.preventDefault(); onSubmit(body); }}>
      <label className={fieldLabel}>{t('fleet.name')}<input className={field} required minLength={2} maxLength={120} value={body.name} onChange={(e) => set({ name: e.target.value })} /></label>
      <label className={fieldLabel}>{t('fleet.kind')}
        <select className={field} value={body.kind} onChange={(e) => set({ kind: e.target.value as OrgBody['kind'] })}>
          {KINDS.map((k) => <option key={k} value={k}>{t(`fleet.kinds.${k}`)}</option>)}
        </select>
      </label>
      <label className={fieldLabel}>{t('fleet.district')}
        <select className={field} required value={body.district_id} onChange={(e) => set({ district_id: e.target.value })}>
          <option value="">—</option>
          {districts.data?.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
        </select>
      </label>
      <label className={fieldLabel}>{t('fleet.phone')}<input className={field} required inputMode="tel" autoComplete="tel" minLength={6} maxLength={20} value={body.contact_phone} onChange={(e) => set({ contact_phone: e.target.value })} /></label>
      <p className="text-sm text-gray-600">{t('fleet.phoneHint')}</p>
      <Button type="submit" loading={pending} disabled={!body.district_id}>{submit}</Button>
    </form>
  );
}

export function FleetHome() {
  const t = useTranslations() as unknown as T;
  const lang = useLocale() as 'en';
  const auth = useAuthManager();
  const qc = useQueryClient();
  const keyFor = useIntentKey();
  const mine = useQuery({ queryKey: ['fleet', 'mine', lang], queryFn: async () => unwrap(await auth.client.GET('/v1/me/organizations', { params: { query: { lang } } })) });
  const invites = useQuery({ queryKey: ['fleet', 'invitations'], queryFn: async () => unwrap(await auth.client.GET('/v1/me/organization-invitations')) });
  const refresh = () => void qc.invalidateQueries({ queryKey: ['fleet'] });
  const answer = useMutation({
    mutationFn: async ({ id, verb }: { id: string; verb: 'accept' | 'decline' }) =>
      unwrap(await auth.client.POST(`/v1/me/organization-invitations/{invitation_id}/${verb}` as '/v1/me/organization-invitations/{invitation_id}/accept', { params: { path: { invitation_id: id } } })),
    onSuccess: refresh,
  });
  const create = useMutation({
    mutationFn: async (body: OrgBody) => unwrap(await auth.client.POST('/v1/organizations', { params: { header: { 'Idempotency-Key': keyFor(body) }, query: { lang } }, body })),
    onSuccess: () => { keyFor.done(); refresh(); },
  });
  return (
    <main className={page}>
      <h1 className="text-2xl font-bold">{t('fleet.title')}</h1>
      <p className="text-sm text-gray-600">{t('fleet.intro')}</p>
      <Problem error={mine.error ?? invites.error ?? answer.error} />
      {invites.data?.length ? (
        <section className="space-y-2">
          <h2 className="font-semibold">{t('fleet.invitations')}</h2>
          {invites.data.map((i) => (
            <div key={i.id} className={card}>
              <p className="text-sm">{t('fleet.invitedAs', { name: i.organisation_name, role: t(`fleet.roles.${i.role}`) })}</p>
              <Button onClick={() => answer.mutate({ id: i.id, verb: 'accept' })}>{t('fleet.accept')}</Button>
              <Button variant="ghost" onClick={() => answer.mutate({ id: i.id, verb: 'decline' })}>{t('fleet.decline')}</Button>
            </div>
          ))}
        </section>
      ) : null}
      {mine.isSuccess && mine.data.length === 0 ? <p className="text-sm">{t('fleet.none')}</p> : null}
      <ul className="space-y-2">
        {mine.data?.map((o) => (
          <li key={o.id}>
            <Link href={`/fleet/${o.id}`} className="block rounded-lg border border-gray-200 p-3">
              <span className="font-semibold">{o.name}</span>
              <span className="block text-sm text-gray-600">{t(`fleet.kinds.${o.kind}`)} · {t(`fleet.roles.${o.my_role}`)}</span>
            </Link>
          </li>
        ))}
      </ul>
      <details open={mine.isSuccess && mine.data.length === 0}>
        <summary className="min-h-12 py-3 font-semibold text-teal-700">{t('fleet.create')}</summary>
        <Problem error={create.error} />
        {create.isSuccess ? <Link className="block py-3 underline" href={`/fleet/${create.data.id}`}>{create.data.name}</Link> : <OrganisationForm onSubmit={(b) => create.mutate(b)} pending={create.isPending} submit={t('fleet.create')} />}
      </details>
    </main>
  );
}
