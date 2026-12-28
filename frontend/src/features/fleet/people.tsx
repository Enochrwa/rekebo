'use client';

import { unwrap } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useRouter } from 'next/navigation';
import { useLocale, useTranslations } from 'next-intl';
import { useState, type FormEvent } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { field, fieldLabel, type T } from '@/features/market/common';
import { Problem } from '@/features/parts/common';
import { canWrite, card, useDepartments, type Organisation } from './common';
import { OrganisationForm, type OrgBody } from './home';

const ROLES = ['admin', 'manager', 'viewer'] as const;
type Role = (typeof ROLES)[number];

export function People({ org }: { org: Organisation }) {
  const t = useTranslations() as unknown as T;
  const lang = useLocale() as 'en';
  const auth = useAuthManager();
  const qc = useQueryClient();
  const router = useRouter();
  const admin = org.my_role === 'admin';
  const path = { organization_id: org.id };
  const members = useQuery({ queryKey: ['fleet', org.id, 'members'], queryFn: async () => unwrap(await auth.client.GET('/v1/organizations/{organization_id}/members', { params: { path } })) });
  const invites = useQuery({ queryKey: ['fleet', org.id, 'invitations'], enabled: admin, queryFn: async () => unwrap(await auth.client.GET('/v1/organizations/{organization_id}/invitations', { params: { path } })) });
  const departments = useDepartments(org.id);
  const [phone, setPhone] = useState('');
  const [role, setRole] = useState<Role>('viewer');
  const [name, setName] = useState('');
  const refresh = () => void qc.invalidateQueries({ queryKey: ['fleet'] });
  const act = useMutation({ mutationFn: async (run: () => Promise<unknown>) => run(), onSuccess: refresh });
  const invite = useMutation({
    mutationFn: async () => unwrap(await auth.client.POST('/v1/organizations/{organization_id}/invitations', { params: { path }, body: { phone, role } })),
    onSuccess: () => { setPhone(''); refresh(); },
  });
  const leave = (userId: string, me: boolean) => act.mutate(async () => {
    unwrap(await auth.client.DELETE('/v1/organizations/{organization_id}/members/{user_id}', { params: { path: { ...path, user_id: userId } } }));
    if (me) router.push('/fleet');
  });
  return (
    <section className="space-y-4">
      <Problem error={members.error ?? act.error} />
      <h2 className="font-semibold">{t('fleet.people.members')}</h2>
      <ul className="space-y-2">
        {members.data?.map((m) => (
          <li key={m.user_id} className={card}>
            <p className="text-sm font-medium">{m.display_name ?? m.phone_masked} {m.is_me ? t('fleet.people.you') : ''}</p>
            {admin ? (
              <label className={fieldLabel}>{t('fleet.role')}
                <select className={field} value={m.role} onChange={(e) => act.mutate(async () => unwrap(await auth.client.PATCH('/v1/organizations/{organization_id}/members/{user_id}', { params: { path: { ...path, user_id: m.user_id } }, body: { role: e.target.value as Role } })))}>
                  {ROLES.map((r) => <option key={r} value={r}>{t(`fleet.roles.${r}`)}</option>)}
                </select>
              </label>
            ) : <p className="text-sm text-gray-600">{t(`fleet.roles.${m.role}`)}</p>}
            {m.is_me || admin ? <Button variant="ghost" onClick={() => leave(m.user_id, m.is_me)}>{t(m.is_me ? 'fleet.people.leave' : 'fleet.people.remove')}</Button> : null}
          </li>
        ))}
      </ul>
      {admin && org.status === 'active' ? (
        <>
          <form className="space-y-2" onSubmit={(e: FormEvent) => { e.preventDefault(); invite.mutate(); }}>
            <h2 className="font-semibold">{t('fleet.people.invite')}</h2>
            <label className={fieldLabel}>{t('fleet.people.invitePhone')}<input className={field} required inputMode="tel" minLength={6} maxLength={20} value={phone} onChange={(e) => setPhone(e.target.value)} /></label>
            <label className={fieldLabel}>{t('fleet.role')}
              <select className={field} value={role} onChange={(e) => setRole(e.target.value as Role)}>
                {ROLES.map((r) => <option key={r} value={r}>{t(`fleet.roles.${r}`)}</option>)}
              </select>
            </label>
            <Problem error={invite.error} />
            {invite.isSuccess ? <Alert kind="success">{t('fleet.people.invited')}</Alert> : null}
            <Button type="submit" loading={invite.isPending}>{t('fleet.people.send')}</Button>
          </form>
          {invites.data?.length ? (
            <ul className="space-y-2">
              <li className="text-sm text-gray-600">{t('fleet.people.pending')}</li>
              {invites.data.map((i) => (
                <li key={i.id} className={card}>
                  <p className="text-sm">{i.phone_masked} · {t(`fleet.roles.${i.role}`)}</p>
                  <Button variant="ghost" onClick={() => act.mutate(async () => unwrap(await auth.client.DELETE('/v1/organizations/{organization_id}/invitations/{invitation_id}', { params: { path: { ...path, invitation_id: i.id } } })))}>{t('fleet.people.revoke')}</Button>
                </li>
              ))}
            </ul>
          ) : null}
        </>
      ) : null}
      <h2 className="font-semibold">{t('fleet.people.departments')}</h2>
      <ul className="space-y-1">
        {departments.data?.map((d) => (
          <li key={d.id} className="flex items-center justify-between gap-2 text-sm">
            <span>{d.name}</span>
            {canWrite(org) ? <button type="button" className="min-h-12 px-3 text-danger underline" onClick={() => act.mutate(async () => unwrap(await auth.client.DELETE('/v1/organizations/{organization_id}/departments/{department_id}', { params: { path: { ...path, department_id: d.id } } })))}>{t('fleet.people.deleteDepartment')}</button> : null}
          </li>
        ))}
      </ul>
      {canWrite(org) ? (
        <form className="space-y-2" onSubmit={(e: FormEvent) => { e.preventDefault(); act.mutate(async () => { unwrap(await auth.client.POST('/v1/organizations/{organization_id}/departments', { params: { path }, body: { name } })); setName(''); }); }}>
          <label className={fieldLabel}>{t('fleet.people.newDepartment')}<input className={field} required maxLength={60} value={name} onChange={(e) => setName(e.target.value)} /></label>
          <Button type="submit" variant="secondary">{t('fleet.people.addDepartment')}</Button>
        </form>
      ) : null}
      {admin && org.status === 'active' ? (
        <details>
          <summary className="min-h-12 py-3 font-semibold">{t('fleet.people.settings')}</summary>
          <div className="space-y-3">
            <p className="text-sm text-gray-600">{t('fleet.people.renameHint')}</p>
            <OrganisationForm initial={org} pending={act.isPending} submit={t('fleet.save')} onSubmit={(body: OrgBody) => act.mutate(async () => unwrap(await auth.client.PATCH('/v1/organizations/{organization_id}', { params: { path, query: { lang } }, body })))} />
            <Button variant="danger" onClick={() => { if (window.confirm(t('fleet.people.closeConfirm'))) act.mutate(async () => unwrap(await auth.client.POST('/v1/organizations/{organization_id}/close', { params: { path } }))); }}>{t('fleet.people.close')}</Button>
          </div>
        </details>
      ) : null}
    </section>
  );
}
