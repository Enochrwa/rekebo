'use client';

import { ApiError, messageFor, unwrap } from '@rekebo/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import { useState, type FormEvent } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Field } from '@/components/ui/field';
import { useAuthManager } from '@/features/auth/auth-provider';

type Role = 'owner' | 'manager' | 'technician' | 'cashier';

function inviteError(e: unknown): string {
  if (e instanceof ApiError) {
    if (e.code === 'entitlement.limit_reached') return 'shop.team.limit';
    if (e.code === 'business.invitation_exists' || e.code === 'business.already_member') return 'shop.team.exists';
  }
  return messageFor(e).key;
}

export function Team({ businessId, myRole, onLeft }: { businessId: string; myRole: Role; onLeft: () => void }) {
  const t = useTranslations();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const path = { business_id: businessId };
  const keys = { members: ['biz', businessId, 'members'], invites: ['biz', businessId, 'invites'], ent: ['biz', businessId, 'ent'] };
  const canManage = myRole === 'owner' || myRole === 'manager';
  const inviteRoles: Role[] = myRole === 'owner' ? ['manager', 'technician', 'cashier'] : ['technician', 'cashier'];
  const [phone, setPhone] = useState('');
  const [role, setRole] = useState<Role>('technician');
  const [notice, setNotice] = useState<string | null>(null);

  const members = useQuery({ queryKey: keys.members, queryFn: async () => unwrap(await auth.client.GET('/v1/businesses/{business_id}/members', { params: { path } })) });
  const invites = useQuery({ queryKey: keys.invites, enabled: canManage, queryFn: async () => unwrap(await auth.client.GET('/v1/businesses/{business_id}/invitations', { params: { path } })) });
  const ent = useQuery({ queryKey: keys.ent, queryFn: async () => unwrap(await auth.client.GET('/v1/businesses/{business_id}/entitlements', { params: { path } })) });
  const refresh = () => Promise.all(Object.values(keys).map((k) => qc.invalidateQueries({ queryKey: k })));

  const invite = useMutation({
    mutationFn: async () => unwrap(await auth.client.POST('/v1/businesses/{business_id}/invitations', { params: { path }, body: { phone, role: role as 'manager' } })),
    onSuccess: async () => { setPhone(''); setNotice(t('shop.team.sent')); await refresh(); },
    onError: () => setNotice(null),
  });
  const revoke = useMutation({
    mutationFn: async (id: string) => { await auth.client.DELETE('/v1/businesses/{business_id}/invitations/{invitation_id}', { params: { path: { ...path, invitation_id: id } } }); },
    onSuccess: refresh,
  });
  const remove = useMutation({
    mutationFn: async (userId: string) => {
      const r = await auth.client.DELETE('/v1/businesses/{business_id}/members/{user_id}', { params: { path: { ...path, user_id: userId } } });
      if (!r.response.ok) unwrap(r);
      return userId;
    },
    onSuccess: async (userId) => {
      const mine = members.data?.find((m) => m.is_me)?.user_id;
      if (userId === mine) { await qc.invalidateQueries({ queryKey: ['me'] }); onLeft(); } else await refresh();
    },
  });
  const changeRole = useMutation({
    mutationFn: async (v: { userId: string; role: Role }) => {
      const r = await auth.client.PATCH('/v1/businesses/{business_id}/members/{user_id}', { params: { path: { ...path, user_id: v.userId } }, body: { role: v.role } });
      if (!r.response.ok) unwrap(r);
    },
    onSuccess: refresh,
  });

  function submit(e: FormEvent) { e.preventDefault(); setNotice(null); invite.mutate(); }
  const seats = ent.data ? { used: ent.data.usage['staff.members'] ?? 0, max: ent.data.capabilities['staff.members_max'] as number | undefined } : null;
  const mutationError = [remove.error, changeRole.error].find(Boolean);

  return (
    <section aria-labelledby="team-h" className="space-y-4">
      <h2 id="team-h" className="text-lg font-semibold">{t('shop.team.title')}</h2>
      {seats?.max ? <p className="text-sm text-gray-600">{t('shop.team.seats', { used: seats.used, max: seats.max })}</p> : null}
      {mutationError ? <Alert kind="error">{mutationError instanceof ApiError && mutationError.code === 'business.last_owner' ? t('shop.team.lastOwner') : t(messageFor(mutationError).key)}</Alert> : null}

      <ul className="divide-y divide-gray-100 rounded-lg border border-gray-200 bg-white">
        {(members.data ?? []).map((m) => (
          <li key={m.user_id} className="flex flex-wrap items-center justify-between gap-2 p-3">
            <div>
              <p className="font-medium">{m.display_name ?? m.phone_masked ?? '—'}{m.is_me ? ` (${t('shop.team.you')})` : ''}</p>
              <p className="text-sm text-gray-600">{m.display_name ? m.phone_masked : null}</p>
            </div>
            <div className="flex items-center gap-2">
              {myRole === 'owner' && !m.is_me ? (
                <select aria-label={t('shop.team.role')} value={m.role} onChange={(e) => changeRole.mutate({ userId: m.user_id, role: e.target.value as Role })} className="min-h-10 rounded border border-gray-300 bg-white px-2">
                  {(['owner', 'manager', 'technician', 'cashier'] as const).map((r) => <option key={r} value={r}>{t(`shop.roles.${r}`)}</option>)}
                </select>
              ) : (
                <span className="rounded-full bg-teal-50 px-2 py-0.5 text-xs text-teal-800">{t(`shop.roles.${m.role}`)}</span>
              )}
              {m.is_me || myRole === 'owner' || (myRole === 'manager' && (m.role === 'technician' || m.role === 'cashier')) ? (
                <button type="button" className="min-h-10 px-2 text-sm text-danger underline" onClick={() => remove.mutate(m.user_id)}>
                  {m.is_me ? t('shop.team.leave') : t('shop.team.remove')}
                </button>
              ) : null}
            </div>
          </li>
        ))}
      </ul>

      {canManage ? (
        <>
          {(invites.data ?? []).length > 0 ? (
            <div className="space-y-2">
              <h3 className="font-semibold">{t('shop.team.pending')}</h3>
              <ul className="space-y-1">
                {invites.data!.map((i) => (
                  <li key={i.id} className="flex items-center justify-between rounded-lg bg-gray-50 p-2">
                    <span>{i.phone_masked} · {t(`shop.roles.${i.role}`)}</span>
                    <button type="button" className="text-sm text-danger underline" onClick={() => revoke.mutate(i.id)}>{t('shop.team.revoke')}</button>
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
          <form onSubmit={submit} className="space-y-3 rounded-lg border border-gray-200 p-3" noValidate>
            <h3 className="font-semibold">{t('shop.team.invite')}</h3>
            <Field label={t('shop.team.phone')} type="tel" inputMode="tel" value={phone} onChange={(e) => setPhone(e.target.value)} />
            <div className="space-y-1">
              <label htmlFor="invite-role" className="block text-sm font-medium text-gray-800">{t('shop.team.role')}</label>
              <select id="invite-role" value={role} onChange={(e) => setRole(e.target.value as Role)} className="min-h-12 w-full rounded-lg border border-gray-300 bg-white px-3">
                {inviteRoles.map((r) => <option key={r} value={r}>{t(`shop.roles.${r}`)}</option>)}
              </select>
            </div>
            {invite.isError ? <Alert kind="error">{t(inviteError(invite.error))}</Alert> : null}
            {notice ? <Alert kind="success">{notice}</Alert> : null}
            <Button type="submit" loading={invite.isPending} disabled={!phone.trim()}>{t('shop.team.send')}</Button>
          </form>
        </>
      ) : null}
    </section>
  );
}
