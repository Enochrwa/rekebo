'use client';

import { unwrap } from '@rekebo/api-client';
import { normalisePhone } from '@rekebo/validators';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import { useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Field } from '@/components/ui/field';
import { useAuthManager } from '@/features/auth/auth-provider';
import { problemRef } from '@/lib/api-errors';

const ROLES = ['admin', 'moderator', 'agent'] as const;

export function RolesManager() {
  const t = useTranslations();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const [phone, setPhone] = useState('');
  const [role, setRole] = useState<(typeof ROLES)[number]>('agent');
  const [show, setShow] = useState(false);
  const holders = useQuery({ queryKey: ['admin', 'roles'], queryFn: async () => unwrap(await auth.client.GET('/v1/admin/users/roles', { params: { query: {} } })) });
  const refresh = () => qc.invalidateQueries({ queryKey: ['admin', 'roles'] });
  const e164 = normalisePhone(phone);
  const grant = useMutation({ mutationFn: async () => unwrap(await auth.client.POST('/v1/admin/users/roles', { body: { phone: e164!, role } })), onSuccess: async () => { setPhone(''); setShow(false); await refresh(); } });
  const revoke = useMutation({
    mutationFn: async (v: { user_id: string; role: (typeof ROLES)[number] }) => {
      const r = await auth.client.DELETE('/v1/admin/users/roles', { body: v });
      if (!r.response.ok) unwrap(r);
    },
    onSuccess: refresh,
  });
  const resetMfa = useMutation({
    mutationFn: async (v: { user_id: string; reason: string }) => {
      const r = await auth.client.POST('/v1/admin/users/{user_id}/mfa/reset', { params: { path: { user_id: v.user_id } }, body: { reason: v.reason } });
      if (!r.response.ok) unwrap(r);
    },
  });
  const err = grant.error ?? revoke.error ?? resetMfa.error;
  const ref = err ? problemRef(err) : null;
  return (
    <div className="space-y-6">
      <form noValidate className="space-y-3 rounded-lg border border-gray-200 bg-white p-4" onSubmit={(e) => { e.preventDefault(); setShow(true); if (e164) grant.mutate(); }}>
        <h2 className="text-lg font-semibold">{t('admin.roles.grant')}</h2>
        <Field label={t('admin.roles.phone')} inputMode="tel" value={phone} error={show && !e164 ? t('auth.errors.phoneInvalid') : null} onChange={(e) => setPhone(e.target.value)} />
        <label className="block space-y-1 text-sm font-medium">{t('admin.roles.role')}
          <select value={role} onChange={(e) => setRole(e.target.value as typeof role)} className="min-h-12 w-full rounded-lg border border-gray-300 bg-white px-2 text-base font-normal">{ROLES.map((r) => <option key={r} value={r}>{t(`admin.roles.names.${r}`)}</option>)}</select>
        </label>
        <p className="text-sm text-gray-600">{t('admin.roles.hint')}</p>
        <Button type="submit" loading={grant.isPending}>{t('admin.roles.grantBtn')}</Button>
      </form>
      {ref ? <Alert kind="error">{t(ref.key, ref.values)}</Alert> : null}
      {resetMfa.isSuccess ? <Alert kind="success">{t('admin.roles.resetMfaDone')}</Alert> : null}
      {grant.isSuccess ? <Alert kind="success">{t(grant.data.changed ? 'admin.roles.granted' : 'admin.roles.alreadyHad')}</Alert> : null}
      <section aria-labelledby="holders-h" className="space-y-2">
        <h2 id="holders-h" className="text-lg font-semibold">{t('admin.roles.holders')}</h2>
        {holders.isError ? <Alert kind="error">{t('errors.generic')}</Alert> : null}
        <ul className="space-y-2">
          {(holders.data ?? []).map((h) => (
            <li key={`${h.user_id}-${h.role}`} className="flex items-center justify-between gap-2 rounded-lg border border-gray-200 bg-white p-3">
              <span><span className="font-semibold">{t(`admin.roles.names.${h.role}`)}</span> · <span className="font-mono text-sm">{h.phone_masked ?? h.user_id.slice(0, 8)}</span></span>
              <button type="button" className="min-h-12 px-2 text-teal-700 underline" onClick={() => { const reason = window.prompt(t('admin.roles.resetMfaReason')); if (reason && reason.trim().length >= 3) resetMfa.mutate({ user_id: h.user_id, reason: reason.trim() }); }}>{t('admin.roles.resetMfa')}</button>
              <button type="button" className="min-h-12 px-2 text-danger underline" onClick={() => { if (window.confirm(t('admin.roles.revokeConfirm'))) revoke.mutate({ user_id: h.user_id, role: h.role as 'admin' }); }}>{t('admin.roles.revoke')}</button>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
